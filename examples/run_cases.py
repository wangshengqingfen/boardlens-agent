#!/usr/bin/env python3
"""BoardLens 五个可运行案例。

用法（在仓库根目录）：
    python examples/run_cases.py

每个案例都从 tests/fixtures/example 复制一份临时工程，做最小变异，
然后检查 BoardLens 是否给出预期规则。不会修改仓库里的样例。
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "example"

sys.path.insert(0, str(ROOT))

try:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

from boardlens.checks import review_project  # noqa: E402
from boardlens.diff import diff_projects  # noqa: E402
from boardlens.parser import load_project, split_record  # noqa: E402


def read_records(path: Path) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return [split_record(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_records(path: Path, records: list[tuple[dict[str, Any], dict[str, Any]]]) -> None:
    lines = []
    for outer, inner in records:
        head = json.dumps(outer, ensure_ascii=False, separators=(",", ":"))
        body = json.dumps(inner, ensure_ascii=False, separators=(",", ":")) if inner else ""
        lines.append(f"{head}||{body}|")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def mutate(path: Path, callback: Callable) -> None:
    records = []
    for outer, inner in read_records(path):
        result = callback(outer, inner)
        if result is not None:
            records.append(result)
    write_records(path, records)


def clone(tmp: Path) -> Path:
    target = tmp / "project"
    shutil.copytree(FIXTURE, target)
    return target


def component_ids(project_dir: Path, designator: str) -> tuple[str, str]:
    project = load_project(project_dir)
    page_comp = next(c for page in project.pages for c in page.parts if c.designator == designator)
    pcb_comp = next(c for pcb in project.pcbs for c in pcb.parts if c.designator == designator)
    return page_comp.uuid_sch, pcb_comp.uuid_pcb


def set_attr(path: Path, parent_id: str, key: str, value: Any) -> None:
    found = False

    def change(outer, inner):
        nonlocal found
        if outer.get("type") == "ATTR" and inner.get("parentId") == parent_id and inner.get("key") == key:
            found = True
            return outer, dict(inner, value=value)
        return outer, inner

    mutate(path, change)
    if not found:
        records = read_records(path)
        records.append(
            (
                {"type": "ATTR", "ticket": 9001, "id": f"case-{key}-{parent_id}"},
                {"parentId": parent_id, "key": key, "value": value},
            )
        )
        write_records(path, records)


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


def issue_rules(project_dir: Path) -> tuple[set[str], Any]:
    project = load_project(project_dir)
    review_project(project)
    return {issue.rule for issue in project.issues}, project


def case_clean(tmp: Path) -> tuple[bool, str]:
    project = load_project(FIXTURE)
    review_project(project)
    ok = not project.issues and len(project.parts) == 12 and len(project.bom) == 3
    return ok, f"{len(project.parts)} 个元件、{len(project.bom)} 行 BOM、{len(project.issues)} 个问题"


def case_missing_footprint(tmp: Path) -> tuple[bool, str]:
    project_dir = clone(tmp)
    _, pcb_id = component_ids(project_dir, "R1")
    set_attr(project_dir / "pcb" / "PCB1.epcb2", pcb_id, "Footprint", None)
    found, project = issue_rules(project_dir)
    item = next((i for i in project.issues if i.rule == "BOM004" and "R1" in i.refs), None)
    return item is not None, (item.detail if item else f"未发现 BOM004，实际规则：{sorted(found)}")


def case_unconnected_pad(tmp: Path) -> tuple[bool, str]:
    project_dir = clone(tmp)
    _, pcb_id = component_ids(project_dir, "R1")

    def is_r1_pad1(outer, inner):
        if outer.get("type") != "PAD_NET":
            return False
        parts = id_list(outer.get("id"))
        return len(parts) >= 3 and parts[1] == pcb_id and parts[2] == "1"

    mutate(
        project_dir / "pcb" / "PCB1.epcb2",
        lambda outer, inner: None if is_r1_pad1(outer, inner) else (outer, inner),
    )
    found, project = issue_rules(project_dir)
    r1 = next(comp for comp in project.parts if comp.designator == "R1")
    return "NET001" in found, f"R1 未连接焊盘：{r1.unconnected_pads}"


def case_single_pad_net(tmp: Path) -> tuple[bool, str]:
    project_dir = clone(tmp)
    changed = False

    def rename_one(outer, inner):
        nonlocal changed
        if not changed and outer.get("type") == "PAD_NET" and inner.get("padNet") == "VCC":
            changed = True
            return outer, dict(inner, padNet="SIG_SINGLE")
        return outer, inner

    mutate(project_dir / "pcb" / "PCB1.epcb2", rename_one)
    found, project = issue_rules(project_dir)
    pins = project.nets.get("SIG_SINGLE", [])
    return "NET002" in found and len(pins) == 1, f"SIG_SINGLE 引脚数：{len(pins)}"


def case_revision_diff(tmp: Path) -> tuple[bool, str]:
    old_dir = clone(tmp)
    new_dir = tmp / "project-new"
    shutil.copytree(old_dir, new_dir)
    sch_id, _ = component_ids(new_dir, "R1")
    set_attr(new_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Value", "10k")
    result = diff_projects(load_project(old_dir), load_project(new_dir))
    item = next((c for c in result.changes if c.kind == "value_changed" and c.target == "R1"), None)
    return item is not None and item.impact == "electrical", (
        item.detail if item else "未发现 R1 的值变更"
    )


CASES = [
    ("01-干净工程", "官方样例应 0 错误 / 0 警告", case_clean),
    ("02-缺封装", "把 R1 的 Footprint 清空，应报 BOM004", case_missing_footprint),
    ("03-焊盘未连接", "删掉 R1.1 的 PAD_NET，应报 NET001", case_unconnected_pad),
    ("04-单焊盘网络", "把一个 VCC 焊盘改成 SIG_SINGLE，应报 NET002", case_single_pad_net),
    ("05-改版影响", "把 R1 的值改为 10k，diff 应报电气变更", case_revision_diff),
]


def main() -> int:
    if not FIXTURE.is_dir():
        print(f"找不到样例工程：{FIXTURE}", file=sys.stderr)
        return 1
    print("BoardLens 可运行案例")
    print(f"样例工程：{FIXTURE}")
    print(f"Python：{sys.version.split()[0]}")
    print("")
    passed = 0
    for index, (name, expectation, func) in enumerate(CASES, 1):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                ok, detail = func(Path(tmp))
            except Exception as exc:  # 案例脚本要给出可读失败原因
                ok, detail = False, f"{type(exc).__name__}: {exc}"
        print(f"[{index}/{len(CASES)}] {name} ... {'通过' if ok else '失败'}")
        print(f"       预期：{expectation}")
        print(f"       实际：{detail}")
        if ok:
            passed += 1
    print("")
    print(f"结果：{passed}/{len(CASES)} 通过")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
