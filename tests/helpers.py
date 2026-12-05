"""测试辅助：复制官方样例并在临时副本上做最小变异。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Iterable

from boardlens.parser import load_project, split_record

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "example"


def clone_project(tmp_path: Path, name: str = "project") -> Path:
    target = tmp_path / name
    shutil.copytree(FIXTURE, target)
    return target


def read_records(path: Path) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    records: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        records.append(split_record(line))
    return records


def write_records(path: Path, records: Iterable[tuple[dict[str, Any], dict[str, Any]]]) -> None:
    lines = []
    for outer, inner in records:
        outer_text = json.dumps(outer, ensure_ascii=False, separators=(",", ":"))
        if inner:
            inner_text = json.dumps(inner, ensure_ascii=False, separators=(",", ":"))
            lines.append(f"{outer_text}||{inner_text}|")
        else:
            lines.append(f"{outer_text}|||")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def mutate(
    path: Path,
    callback: Callable[[dict[str, Any], dict[str, Any]], tuple[dict[str, Any], dict[str, Any]] | None],
) -> None:
    new_records = []
    for outer, inner in read_records(path):
        result = callback(outer, inner)
        if result is not None:
            new_records.append(result)
    write_records(path, new_records)


def append_records(path: Path, records: Iterable[tuple[dict[str, Any], dict[str, Any]]]) -> None:
    existing = read_records(path)
    existing.extend(records)
    write_records(path, existing)


def component_ids(project_dir: Path, designator: str) -> tuple[str, str]:
    project = load_project(project_dir)
    page_comp = next(c for page in project.pages for c in page.parts if c.designator == designator)
    pcb_comp = next(c for pcb in project.pcbs for c in pcb.parts if c.designator == designator)
    return page_comp.uuid_sch, pcb_comp.uuid_pcb


def set_attr(path: Path, parent_id: str, key: str, value: Any) -> None:
    found = False

    def callback(outer, inner):
        nonlocal found
        if outer.get("type") == "ATTR" and inner.get("parentId") == parent_id and inner.get("key") == key:
            inner = dict(inner)
            inner["value"] = value
            found = True
            return outer, inner
        return outer, inner

    mutate(path, callback)
    if not found:
        append_records(
            path,
            [
                (
                    {"type": "ATTR", "ticket": 9001, "id": f"test-{key}-{parent_id}"},
                    {"parentId": parent_id, "key": key, "value": value},
                )
            ],
        )


def drop_records(path: Path, predicate: Callable[[dict[str, Any], dict[str, Any]], bool]) -> None:
    mutate(path, lambda outer, inner: None if predicate(outer, inner) else (outer, inner))


def clone_component(path: Path, parent_id: str, new_id: str) -> None:
    clones: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for outer, inner in read_records(path):
        if outer.get("type") == "COMPONENT" and outer.get("id") == parent_id:
            clone_outer = dict(outer, id=new_id)
            clones.append((clone_outer, dict(inner)))
        elif outer.get("type") == "ATTR" and inner.get("parentId") == parent_id:
            clone_outer = dict(outer, id=f"{new_id}-{len(clones)}")
            clone_inner = dict(inner, parentId=new_id)
            clones.append((clone_outer, clone_inner))
    append_records(path, clones)


def id_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def rules(project_dir: Path) -> set[str]:
    from boardlens.checks import review_project

    project = load_project(project_dir)
    review_project(project)
    return {issue.rule for issue in project.issues}
