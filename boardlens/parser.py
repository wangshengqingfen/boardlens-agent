"""解析嘉立创EDA .eprj3 文件夹工程。

.eprj3 的源文件是“逐行 JSON 记录”格式：
    outer||inner|
其中 outer 至少含 type/id，inner 是数据；inner 为空时写作 outer|||。
一个 .esch2/.epcb2 文件可以包含多个文档，每个 DOCHEAD 开始一个文档。
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .model import (
    BomLine,
    Component,
    Page,
    Pcb,
    Project,
    natural_key,
)


class ParseError(ValueError):
    """工程文件无法解析。"""


POWER_NAMES = {
    "VCC",
    "VDD",
    "VSS",
    "GND",
    "GNDA",
    "GNDD",
    "AGND",
    "DGND",
    "VBAT",
    "VIN",
    "+5V",
    "+3V3",
    "+3.3V",
    "+1V8",
    "-5V",
}


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


@dataclass
class Record:
    outer: dict[str, Any]
    inner: dict[str, Any]
    lineno: int


@dataclass
class Doc:
    head: dict[str, Any]
    records: list[Record] = field(default_factory=list)
    lineno: int = 0
    title: str = ""
    doc_type: str = ""
    uuid: str = ""

    def finish(self) -> None:
        self.uuid = _as_text(self.head.get("uuid"))
        self.doc_type = _as_text(self.head.get("docType"))
        for record in self.records:
            if record.outer.get("type") == "META":
                self.title = _as_text(record.inner.get("title"))
                break

    def of_type(self, type_name: str) -> list[Record]:
        return [r for r in self.records if r.outer.get("type") == type_name]


def split_record(line: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """把一行 outer||inner| 切成两个 JSON 对象。"""
    text = line.strip()
    if not text:
        raise ValueError("空行")
    if "||" in text:
        outer_text, rest = text.split("||", 1)
        rest = rest.rstrip()
        if rest.endswith("|"):
            rest = rest[:-1]
        outer = json.loads(outer_text)
        inner = json.loads(rest) if rest.strip() else {}
    else:
        outer = json.loads(text)
        inner = {}
    if not isinstance(outer, dict) or not isinstance(inner, dict):
        raise ValueError("记录必须是 JSON 对象")
    return outer, inner


def read_documents(path: Path) -> list[Doc]:
    docs: list[Doc] = []
    current: Doc | None = None
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
            for lineno, raw in enumerate(handle, 1):
                if not raw.strip():
                    continue
                try:
                    outer, inner = split_record(raw)
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ParseError(f"{path}:{lineno}: 无法解析记录（{exc}）") from exc
                if outer.get("type") == "DOCHEAD":
                    current = Doc(head=inner, lineno=lineno)
                    docs.append(current)
                elif current is not None:
                    current.records.append(Record(outer=outer, inner=inner, lineno=lineno))
    except OSError as exc:
        raise ParseError(f"无法读取 {path}: {exc}") from exc
    for doc in docs:
        doc.finish()
    return docs


@dataclass
class Definitions:
    devices: dict[str, str] = field(default_factory=dict)
    footprints: dict[str, str] = field(default_factory=dict)
    symbols: dict[str, str] = field(default_factory=dict)
    footprint_pads: dict[str, list[str]] = field(default_factory=dict)
    footprint_pads_by_title: dict[str, list[str]] = field(default_factory=dict)

    def add_documents(self, docs: Iterable[Doc]) -> None:
        for doc in docs:
            if doc.doc_type == "DEVICE":
                self.devices[doc.uuid] = doc.title
            elif doc.doc_type == "SYMBOL":
                self.symbols[doc.uuid] = doc.title
            elif doc.doc_type == "FOOTPRINT":
                self.footprints[doc.uuid] = doc.title
                pads: list[str] = []
                for record in doc.records:
                    if record.outer.get("type") != "PAD":
                        continue
                    num = record.inner.get("num")
                    if num is None:
                        continue
                    text = str(num)
                    if text not in pads:
                        pads.append(text)
                self.footprint_pads[doc.uuid] = pads
                self.footprint_pads_by_title.setdefault(doc.title, pads)


def _json_id(raw: Any) -> list[Any]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
            return value if isinstance(value, list) else []
        except json.JSONDecodeError:
            return []
    return []


def classify_sch_component(
    designator: str,
    device_name: str,
    name: str,
    attrs: dict[str, Any],
) -> str:
    if designator:
        return "part"
    dev = (device_name or "").lower()
    label = (name or "").upper()
    if (
        dev.startswith("drawing-symbol")
        or "title block" in dev
        or dev.startswith("sheet-symbol")
        or "sheet-symbol" in dev
        or dev.startswith("frame")
        or "图框" in (name or "")
    ):
        return "title"
    if (
        dev.startswith("power-")
        or dev.startswith("ground-")
        or dev.startswith("power_")
        or dev.startswith("ground_")
        or label in POWER_NAMES
        or label.startswith("VCC")
        or label.startswith("VDD")
        or label.startswith("GND")
        or label.startswith("VSS")
        or attrs.get("Global Net Name")
    ):
        return "power"
    return "unknown"


def parse_page(doc: Doc, schematic: str, file_label: str, defs: Definitions) -> Page:
    comps: dict[str, Component] = {}
    attrs_by_parent: dict[str, dict[str, Any]] = defaultdict(dict)
    net_labels: list[str] = []
    for record in doc.records:
        typ = record.outer.get("type")
        if typ == "COMPONENT":
            cid = _as_text(record.outer.get("id"))
            inner = record.inner
            comp = Component(
                x=inner.get("x"),
                y=inner.get("y"),
                source="sch",
                uuid_sch=cid,
                attrs=dict(inner.get("attrs") or {}),
            )
            comps[cid] = comp
        elif typ == "ATTR":
            parent = _as_text(record.inner.get("parentId"))
            key = _as_text(record.inner.get("key"))
            value = record.inner.get("value")
            if parent and key:
                attrs_by_parent[parent][key] = value
            if key in {"NET", "Global Net Name"} and value:
                text = _as_text(value)
                if text and text not in net_labels:
                    net_labels.append(text)
    for cid, comp in comps.items():
        attrs = attrs_by_parent.get(cid, {})
        designator = _as_text(attrs.get("Designator"))
        device_uuid = _as_text(attrs.get("Device"))
        devname = comp.attrs.get("DeviceName")
        if isinstance(devname, str) and devname.strip().startswith("{"):
            try:
                devname = json.loads(devname)
            except json.JSONDecodeError:
                devname = {}
        if not isinstance(devname, dict):
            devname = {}
        if not device_uuid:
            device_uuid = _as_text(devname.get("uuid"))
        footprint_uuid = _as_text(attrs.get("Footprint"))
        device_name = defs.devices.get(device_uuid) or _as_text(devname.get("name"))
        footprint_name = defs.footprints.get(footprint_uuid) or _as_text(attrs.get("FootprintName"))
        name = _as_text(attrs.get("Name"))
        comp.designator = designator
        comp.device = device_name
        comp.footprint = footprint_name
        comp.value = _as_text(attrs.get("Value"))
        comp.name = name
        comp.page = doc.title or Path(file_label).stem
        comp.attrs = {
            **attrs,
            "_device_uuid": device_uuid,
            "_footprint_uuid": footprint_uuid,
            "_symbol_uuid": _as_text(attrs.get("Symbol")),
        }
        comp.kind = classify_sch_component(designator, device_name, name, attrs)
    return Page(
        title=doc.title or Path(file_label).stem,
        schematic=schematic,
        file=file_label,
        components=list(comps.values()),
        net_labels=net_labels,
    )


def parse_pcb(doc: Doc, file_label: str, defs: Definitions) -> Pcb:
    comps: dict[str, Component] = {}
    attrs_by_parent: dict[str, dict[str, Any]] = defaultdict(dict)
    pad_nets: list[tuple[list[Any], dict[str, Any]]] = []
    net_names: list[str] = []
    for record in doc.records:
        typ = record.outer.get("type")
        if typ == "COMPONENT":
            cid = _as_text(record.outer.get("id"))
            inner = record.inner
            layer_id = inner.get("layerId")
            side = {1: "top", 2: "bottom"}.get(layer_id, f"layer{layer_id}" if layer_id is not None else "")
            comps[cid] = Component(
                x=inner.get("x"),
                y=inner.get("y"),
                side=side,
                source="pcb",
                uuid_pcb=cid,
                attrs=dict(inner.get("attrs") or {}),
            )
        elif typ == "ATTR":
            parent = _as_text(record.inner.get("parentId"))
            key = _as_text(record.inner.get("key"))
            if parent and key:
                attrs_by_parent[parent][key] = record.inner.get("value")
        elif typ == "PAD_NET":
            pad_nets.append((_json_id(record.outer.get("id")), record.inner))
        elif typ == "NET":
            parts = _json_id(record.outer.get("id"))
            if len(parts) >= 2 and _as_text(parts[1]):
                name = _as_text(parts[1])
                if name not in net_names:
                    net_names.append(name)
    nets: dict[str, list[tuple[str, str]]] = {}
    for parts, inner in pad_nets:
        if len(parts) < 3:
            continue
        cid = _as_text(parts[1])
        pad = _as_text(parts[2])
        net = _as_text(inner.get("padNet"))
        if not net:
            continue
        comp = comps.get(cid)
        if comp is not None:
            comp.pins[pad] = net
        label = comp.designator if comp is not None and comp.designator else (comp.name if comp is not None else cid)
        nets.setdefault(net, []).append((label or cid, pad))
    for cid, comp in comps.items():
        attrs = attrs_by_parent.get(cid, {})
        designator = _as_text(attrs.get("Designator"))
        device_uuid = _as_text(attrs.get("Device"))
        devname = comp.attrs.get("DeviceName")
        if isinstance(devname, str) and devname.strip().startswith("{"):
            try:
                devname = json.loads(devname)
            except json.JSONDecodeError:
                devname = {}
        if not isinstance(devname, dict):
            devname = {}
        if not device_uuid:
            device_uuid = _as_text(devname.get("uuid"))
        footprint_uuid = _as_text(attrs.get("Footprint"))
        device_name = defs.devices.get(device_uuid) or _as_text(devname.get("name"))
        footprint_name = defs.footprints.get(footprint_uuid) or _as_text(attrs.get("FootprintName"))
        expected = defs.footprint_pads.get(footprint_uuid) or defs.footprint_pads_by_title.get(footprint_name) or []
        comp.designator = designator
        comp.device = device_name
        comp.footprint = footprint_name
        comp.value = _as_text(attrs.get("Value"))
        comp.name = _as_text(attrs.get("Name"))
        comp.expected_pads = list(expected)
        comp.attrs = {
            **attrs,
            "_device_uuid": device_uuid,
            "_footprint_uuid": footprint_uuid,
        }
        if designator:
            comp.kind = "part"
        elif not device_name or "mount" in footprint_name.lower() or "hole" in footprint_name.lower():
            comp.kind = "mechanical"
        else:
            comp.kind = "unknown"
    return Pcb(
        title=doc.title or Path(file_label).stem,
        file=file_label,
        components=list(comps.values()),
        nets=nets,
        net_names=net_names,
        pad_net_count=len(pad_nets),
    )


def _merge_pcb_into(page_comp: Component, pcb_comp: Component) -> None:
    page_comp.device = pcb_comp.device or page_comp.device
    page_comp.footprint = pcb_comp.footprint or page_comp.footprint
    page_comp.value = pcb_comp.value or page_comp.value
    page_comp.name = pcb_comp.name or page_comp.name
    page_comp.side = pcb_comp.side or page_comp.side
    page_comp.pins = dict(pcb_comp.pins or page_comp.pins)
    page_comp.expected_pads = list(pcb_comp.expected_pads or page_comp.expected_pads)
    page_comp.uuid_pcb = pcb_comp.uuid_pcb
    page_comp.source = "both"


def merge_components(
    pages: list[Page], pcbs: list[Pcb]
) -> tuple[list[Component], list[str], dict[str, list[str]]]:
    page_parts = [c for page in pages for c in page.components if c.is_part]
    counts = Counter(c.designator for c in page_parts)
    duplicates = sorted((d for d, n in counts.items() if n > 1), key=natural_key)
    duplicate_pages = {
        designator: sorted(
            {comp.page for comp in page_parts if comp.designator == designator and comp.page}
        )
        for designator in duplicates
    }
    by_designator: dict[str, Component] = {}
    others: list[Component] = []
    for comp in page_parts:
        if comp.designator not in by_designator:
            by_designator[comp.designator] = comp
    for page in pages:
        others.extend(c for c in page.components if not c.is_part)
    for pcb in pcbs:
        for comp in pcb.components:
            if comp.is_part:
                target = by_designator.get(comp.designator)
                if target is None:
                    by_designator[comp.designator] = comp
                else:
                    _merge_pcb_into(target, comp)
            else:
                others.append(comp)
    parts = sorted(by_designator.values(), key=lambda c: natural_key(c.designator))
    others.sort(key=lambda c: (c.kind, c.designator, c.name, c.uuid_sch, c.uuid_pcb))
    return parts + others, duplicates, duplicate_pages


def build_bom(components: Iterable[Component]) -> list[BomLine]:
    groups: dict[tuple[str, str, str], list[Component]] = {}
    for comp in components:
        if not comp.is_part:
            continue
        key = (comp.device, comp.footprint, comp.value)
        groups.setdefault(key, []).append(comp)
    lines: list[BomLine] = []
    for (device, footprint, value), comps in groups.items():
        designators = sorted((c.designator for c in comps), key=natural_key)
        sides = {c.side for c in comps if c.side}
        side = sides.pop() if len(sides) == 1 else ""
        lines.append(
            BomLine(
                designators=designators,
                device=device,
                footprint=footprint,
                value=value,
                qty=len(designators),
                side=side,
            )
        )
    lines.sort(key=lambda line: natural_key(line.designators[0] if line.designators else ""))
    return lines


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _find_sheet_file(root: Path, schematic_name: str, title: str) -> Path | None:
    direct = root / "sch" / schematic_name / f"{title}.esch2"
    if direct.exists():
        return direct
    matches = [p for p in (root / "sch").glob(f"**/{title}.esch2") if "Simulation" not in p.parts]
    return matches[0] if matches else None


def _find_pcb_file(root: Path, title: str) -> Path | None:
    direct = root / "pcb" / f"{title}.epcb2"
    if direct.exists():
        return direct
    matches = list((root / "pcb").glob(f"**/{title}.epcb2"))
    return matches[0] if matches else None


def load_project(path: str | Path) -> Project:
    """加载 .eprj3 文件夹，或直接指向索引文件。"""
    given = Path(path).expanduser()
    warnings: list[str] = []
    if given.is_file():
        if given.suffix.lower() != ".eprj3":
            raise ParseError(f"只支持 .eprj3 文件夹工程，收到：{given.name}")
        index_path = given
        root = given.parent
    elif given.is_dir():
        candidates = sorted(given.glob("*.eprj3"))
        if not candidates:
            raise ParseError(f"目录中没有 .eprj3 索引文件：{given}")
        index_path = candidates[0]
        root = given
    else:
        raise ParseError(f"路径不存在：{given}")
    try:
        index = json.loads(index_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ParseError(f"无法读取工程索引 {index_path}: {exc}") from exc
    if not isinstance(index, dict):
        raise ParseError(f"工程索引不是 JSON 对象：{index_path}")
    profile = index.get("profile") or {}
    if not isinstance(profile, dict):
        profile = {}
    schematics = profile.get("schematics") or {}
    sheets = profile.get("sheets") or {}
    pcb_profile = profile.get("pcbs") or {}
    board_count = len(profile.get("boards") or {})

    sheet_specs: list[tuple[str, str, Path]] = []
    if sheets:
        for sheet in sorted(sheets.values(), key=lambda item: (item.get("zIndex") or 0, item.get("title") or "")):
            if not isinstance(sheet, dict):
                continue
            title = _as_text(sheet.get("title")) or "Sheet"
            sch_uuid = _as_text(sheet.get("schematic_uuid"))
            sch_meta = schematics.get(sch_uuid) or {}
            sch_name = _as_text(sch_meta.get("name")) if isinstance(sch_meta, dict) else ""
            sch_name = sch_name or "Schematic1"
            file = _find_sheet_file(root, sch_name, title)
            if file is None:
                warnings.append(f"索引中的图页 {title} 找不到 .esch2 文件")
                continue
            sheet_specs.append((title, sch_name, file))
    if not sheet_specs:
        for file in sorted((root / "sch").glob("**/*.esch2")):
            if any(part.startswith("Simulation") for part in file.parts):
                continue
            sheet_specs.append((file.stem, file.parent.name, file))

    pcb_specs: list[tuple[str, Path]] = []
    if pcb_profile:
        for item in sorted(pcb_profile.values(), key=lambda item: item.get("title") or ""):
            if not isinstance(item, dict):
                continue
            title = _as_text(item.get("title")) or "PCB"
            file = _find_pcb_file(root, title)
            if file is None:
                warnings.append(f"索引中的 PCB {title} 找不到 .epcb2 文件")
                continue
            pcb_specs.append((title, file))
    if not pcb_specs:
        for file in sorted((root / "pcb").glob("**/*.epcb2")):
            pcb_specs.append((file.stem, file))

    all_files: list[Path] = []
    for _, _, file in sheet_specs:
        if file not in all_files:
            all_files.append(file)
    for _, file in pcb_specs:
        if file not in all_files:
            all_files.append(file)

    docs_by_file: dict[Path, list[Doc]] = {}
    defs = Definitions()
    for file in all_files:
        docs = read_documents(file)
        docs_by_file[file] = docs
        defs.add_documents(docs)

    pages: list[Page] = []
    seen_pages: set[tuple[str, int]] = set()
    for title, sch_name, file in sheet_specs:
        docs = docs_by_file.get(file, [])
        page_docs = [doc for doc in docs if doc.doc_type == "SCH_PAGE"]
        if not page_docs:
            warnings.append(f"图页文件 {_relative(file, root)} 中没有 SCH_PAGE 文档")
            continue
        for doc in page_docs:
            marker = (str(file), doc.lineno)
            if marker in seen_pages:
                continue
            seen_pages.add(marker)
            pages.append(parse_page(doc, sch_name, _relative(file, root), defs))

    pcbs: list[Pcb] = []
    for title, file in pcb_specs:
        docs = docs_by_file.get(file, [])
        pcb_docs = [doc for doc in docs if doc.doc_type == "PCB"]
        if not pcb_docs:
            warnings.append(f"PCB 文件 {_relative(file, root)} 中没有 PCB 文档")
            continue
        for doc in pcb_docs:
            pcbs.append(parse_pcb(doc, _relative(file, root), defs))

    components, duplicates, duplicate_pages = merge_components(pages, pcbs)
    nets: dict[str, list[tuple[str, str]]] = {}
    for pcb in pcbs:
        for net, pins in pcb.nets.items():
            nets.setdefault(net, []).extend(pins)
    net_labels: list[str] = []
    for page in pages:
        for label in page.net_labels:
            if label not in net_labels:
                net_labels.append(label)
    pad_net_count = sum(pcb.pad_net_count for pcb in pcbs)
    project = Project(
        name=_as_text(index.get("name")) or root.name,
        root=root,
        pages=pages,
        pcbs=pcbs,
        components=components,
        nets=nets,
        net_labels=net_labels,
        bom=build_bom(components),
        warnings=warnings,
        meta={
            "index": str(index_path),
            "board_count": board_count,
            "page_count": len(pages),
            "pcb_count": len(pcbs),
            "pad_net_count": pad_net_count,
            "duplicates": duplicates,
            "duplicate_pages": duplicate_pages,
            "format": index.get("format") or "",
        },
    )
    return project
