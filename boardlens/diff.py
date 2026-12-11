"""两个 .eprj3 工程的改版影响分析。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .model import IMPACT_LABEL, Project, natural_key


CHANGE_LABEL = {
    "component_added": "新增元件",
    "component_removed": "删除元件",
    "device_changed": "器件变更",
    "value_changed": "值变更",
    "footprint_changed": "封装变更",
    "side_changed": "贴片面变更",
    "pin_net_changed": "引脚网络变更",
    "net_added": "新增网络",
    "net_removed": "删除网络",
    "net_renamed": "网络改名",
    "net_pins_changed": "网络引脚变化",
    "page_moved": "图页移动",
}

IMPACT_ORDER = ["electrical", "manufacturing", "assembly", "documentation"]


@dataclass
class Change:
    kind: str
    impact: str
    target: str
    detail: str
    old: str = ""
    new: str = ""

    @property
    def kind_label(self) -> str:
        return CHANGE_LABEL.get(self.kind, self.kind)

    @property
    def impact_label(self) -> str:
        return IMPACT_LABEL.get(self.impact, self.impact)


@dataclass
class DiffResult:
    old_name: str
    new_name: str
    changes: list[Change] = field(default_factory=list)

    @property
    def summary(self) -> dict[str, int]:
        counts = {impact: 0 for impact in IMPACT_ORDER}
        for change in self.changes:
            counts[change.impact] = counts.get(change.impact, 0) + 1
        counts["total"] = len(self.changes)
        return counts

    @property
    def has_changes(self) -> bool:
        return bool(self.changes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "old_name": self.old_name,
            "new_name": self.new_name,
            "summary": self.summary,
            "changes": [
                {
                    "kind": change.kind,
                    "kind_label": change.kind_label,
                    "impact": change.impact,
                    "impact_label": change.impact_label,
                    "target": change.target,
                    "detail": change.detail,
                    "old": change.old,
                    "new": change.new,
                }
                for change in self.changes
            ],
        }


def _text(value: str) -> str:
    return value or "-"


def _diff_fields(designator: str, old, new, changes: list[Change]) -> None:
    fields = [
        ("device", "device_changed", "electrical", "器件"),
        ("value", "value_changed", "electrical", "值"),
        ("footprint", "footprint_changed", "manufacturing", "封装"),
        ("side", "side_changed", "assembly", "贴片面"),
    ]
    for attr, kind, impact, label in fields:
        old_value = getattr(old, attr)
        new_value = getattr(new, attr)
        if old_value != new_value:
            changes.append(
                Change(
                    kind=kind,
                    impact=impact,
                    target=designator,
                    detail=f"{label}: {_text(old_value)} -> {_text(new_value)}",
                    old=old_value,
                    new=new_value,
                )
            )
    if old.page and new.page and old.page != new.page:
        changes.append(
            Change(
                kind="page_moved",
                impact="documentation",
                target=designator,
                detail=f"图页: {old.page} -> {new.page}",
                old=old.page,
                new=new.page,
            )
        )
    for pad in sorted(set(old.pins) | set(new.pins), key=natural_key):
        old_net = old.pins.get(pad, "")
        new_net = new.pins.get(pad, "")
        if old_net != new_net:
            changes.append(
                Change(
                    kind="pin_net_changed",
                    impact="electrical",
                    target=f"{designator}.{pad}",
                    detail=f"网络: {_text(old_net)} -> {_text(new_net)}",
                    old=old_net,
                    new=new_net,
                )
            )


def _net_signature(pins: list[tuple[str, str]]) -> frozenset[tuple[str, str]]:
    return frozenset(pins)


def diff_projects(old: Project, new: Project) -> DiffResult:
    result = DiffResult(old_name=old.name, new_name=new.name)
    old_parts = {comp.designator: comp for comp in old.parts}
    new_parts = {comp.designator: comp for comp in new.parts}

    for designator in sorted(set(new_parts) - set(old_parts), key=natural_key):
        comp = new_parts[designator]
        result.changes.append(
            Change(
                kind="component_added",
                impact="assembly",
                target=designator,
                detail=f"新增 {comp.device or '未知器件'} / {comp.footprint or '无封装'}",
                new=comp.device,
            )
        )
    for designator in sorted(set(old_parts) - set(new_parts), key=natural_key):
        comp = old_parts[designator]
        result.changes.append(
            Change(
                kind="component_removed",
                impact="assembly",
                target=designator,
                detail=f"删除 {comp.device or '未知器件'} / {comp.footprint or '无封装'}",
                old=comp.device,
            )
        )
    for designator in sorted(set(old_parts) & set(new_parts), key=natural_key):
        _diff_fields(designator, old_parts[designator], new_parts[designator], result.changes)

    old_nets = {name: pins for name, pins in old.nets.items()}
    new_nets = {name: pins for name, pins in new.nets.items()}
    removed = set(old_nets) - set(new_nets)
    added = set(new_nets) - set(old_nets)

    # 引脚集合完全相同、只是换了名字，按“网络改名”处理，避免同时报删除+新增。
    old_by_sig: dict[frozenset, list[str]] = {}
    new_by_sig: dict[frozenset, list[str]] = {}
    for name in removed:
        old_by_sig.setdefault(_net_signature(old_nets[name]), []).append(name)
    for name in added:
        new_by_sig.setdefault(_net_signature(new_nets[name]), []).append(name)
    renamed_old: set[str] = set()
    renamed_new: set[str] = set()
    for signature, old_names in old_by_sig.items():
        new_names = new_by_sig.get(signature)
        if not signature or not new_names:
            continue
        for old_name, new_name in zip(sorted(old_names), sorted(new_names)):
            result.changes.append(
                Change(
                    kind="net_renamed",
                    impact="documentation",
                    target=old_name,
                    detail=f"网络改名: {old_name} -> {new_name}（{len(signature)} 个引脚）",
                    old=old_name,
                    new=new_name,
                )
            )
            renamed_old.add(old_name)
            renamed_new.add(new_name)
    for name in sorted(removed - renamed_old):
        result.changes.append(
            Change(
                kind="net_removed",
                impact="electrical",
                target=name,
                detail=f"删除网络 {name}（{len(old_nets[name])} 个引脚）",
                old=name,
            )
        )
    for name in sorted(added - renamed_new):
        result.changes.append(
            Change(
                kind="net_added",
                impact="electrical",
                target=name,
                detail=f"新增网络 {name}（{len(new_nets[name])} 个引脚）",
                new=name,
            )
        )
    for name in sorted(set(old_nets) & set(new_nets)):
        old_pins = _net_signature(old_nets[name])
        new_pins = _net_signature(new_nets[name])
        if old_pins != new_pins:
            result.changes.append(
                Change(
                    kind="net_pins_changed",
                    impact="electrical",
                    target=name,
                    detail=f"网络 {name} 引脚数: {len(old_pins)} -> {len(new_pins)}",
                    old=str(len(old_pins)),
                    new=str(len(new_pins)),
                )
            )

    result.changes.sort(
        key=lambda change: (
            IMPACT_ORDER.index(change.impact) if change.impact in IMPACT_ORDER else 99,
            change.kind,
            natural_key(change.target),
        )
    )
    return result


def summary_text(result: DiffResult) -> str:
    counts = result.summary
    lines = [
        "BoardLens · 改版影响分析",
        f"旧版: {result.old_name}",
        f"新版: {result.new_name}",
        f"变更: {counts['total']} 项",
        (
            f"电气 {counts['electrical']} | 制造 {counts['manufacturing']} | "
            f"装配 {counts['assembly']} | 文档 {counts['documentation']}"
        ),
    ]
    if result.changes:
        lines.append("")
        for change in result.changes[:10]:
            lines.append(f"- [{change.impact_label}] {change.kind_label} {change.target}: {change.detail}")
        if len(result.changes) > 10:
            lines.append(f"- … 另有 {len(result.changes) - 10} 项，见完整报告")
    else:
        lines.append("")
        lines.append("两个工程未发现差异。")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    return ("" if value is None else str(value)).replace("|", "\\|").replace("\n", "<br>") or "-"


def render_markdown(result: DiffResult) -> str:
    counts = result.summary
    lines = [
        "# BoardLens 改版影响分析",
        "",
        f"- **旧版**：`{result.old_name}`",
        f"- **新版**：`{result.new_name}`",
        f"- **变更总数**：{counts['total']}",
        "",
        "## 影响分布",
        "",
        "| 电气 | 制造 | 装配 | 文档 |",
        "| --- | --- | --- | --- |",
        f"| {counts['electrical']} | {counts['manufacturing']} | {counts['assembly']} | {counts['documentation']} |",
        "",
        "## 评审提示",
        "",
    ]
    if counts["electrical"]:
        lines.append("- **电气**：重新检查网络连接、电源/地、去耦和接口定义。")
    if counts["manufacturing"]:
        lines.append("- **制造**：重新检查封装、焊盘、钢网和工艺边，必要时重新出 Gerber。")
    if counts["assembly"]:
        lines.append("- **装配**：更新 BOM、贴片坐标、装配图和物料清单。")
    if counts["documentation"]:
        lines.append("- **文档**：更新原理图版本、网络命名和设计说明。")
    if counts["total"] == 0:
        lines.append("- 两个工程没有差异，可直接沿用原评审结论。")
    lines.extend(["", "## 变更明细", ""])
    if result.changes:
        lines.extend(
            [
                "| 影响 | 类型 | 对象 | 变化 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for change in result.changes:
            lines.append(
                f"| {_cell(change.impact_label)} | {_cell(change.kind_label)} | {_cell(change.target)} | {_cell(change.detail)} |"
            )
    else:
        lines.append("未发现差异。")
    lines.extend(["", "---", "", "由 BoardLens（板鉴）生成；请结合原理图和 PCB 复核关键变更。"])
    return "\n".join(lines)


def render_json(result: DiffResult) -> str:
    return json.dumps(
        {
            "old": result.old_name,
            "new": result.new_name,
            "summary": result.summary,
            "changes": [
                {
                    "kind": change.kind,
                    "kind_label": change.kind_label,
                    "impact": change.impact,
                    "impact_label": change.impact_label,
                    "target": change.target,
                    "detail": change.detail,
                    "old": change.old,
                    "new": change.new,
                }
                for change in result.changes
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
