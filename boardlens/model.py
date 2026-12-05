"""BoardLens 数据模型。

只依赖 Python 标准库，方便在没有任何第三方包的环境中运行。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
SEVERITY_LABEL = {"error": "错误", "warning": "警告", "info": "提示"}
IMPACT_LABEL = {
    "electrical": "电气",
    "manufacturing": "制造",
    "assembly": "装配",
    "documentation": "文档",
}


def natural_key(value: str) -> list[Any]:
    """让 R2 排在 R10 前面。"""
    import re

    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value or "")]


@dataclass
class Component:
    designator: str = ""
    device: str = ""
    footprint: str = ""
    value: str = ""
    name: str = ""
    page: str = ""
    side: str = ""
    x: float | None = None
    y: float | None = None
    pins: dict[str, str] = field(default_factory=dict)
    expected_pads: list[str] = field(default_factory=list)
    attrs: dict[str, Any] = field(default_factory=dict)
    source: str = ""
    kind: str = "part"
    uuid_sch: str = ""
    uuid_pcb: str = ""

    @property
    def key(self) -> str:
        return self.designator or self.uuid_sch or self.uuid_pcb

    @property
    def is_part(self) -> bool:
        return self.kind == "part" and bool(self.designator)

    @property
    def unconnected_pads(self) -> list[str]:
        if not self.expected_pads:
            return []
        return [pad for pad in self.expected_pads if pad not in self.pins]


@dataclass
class Page:
    title: str
    schematic: str
    file: str
    components: list[Component] = field(default_factory=list)
    net_labels: list[str] = field(default_factory=list)

    @property
    def parts(self) -> list[Component]:
        return [c for c in self.components if c.is_part]


@dataclass
class Pcb:
    title: str
    file: str
    components: list[Component] = field(default_factory=list)
    nets: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    net_names: list[str] = field(default_factory=list)
    pad_net_count: int = 0

    @property
    def parts(self) -> list[Component]:
        return [c for c in self.components if c.is_part]


@dataclass
class BomLine:
    designators: list[str]
    device: str
    footprint: str
    value: str
    qty: int
    side: str = ""

    @property
    def designator_text(self) -> str:
        return ", ".join(self.designators)


@dataclass
class Issue:
    rule: str
    severity: str
    title: str
    detail: str
    refs: list[str] = field(default_factory=list)
    suggestion: str = ""

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABEL.get(self.severity, self.severity)

    @property
    def ref_text(self) -> str:
        return ", ".join(self.refs) if self.refs else "-"


@dataclass
class Project:
    name: str
    root: Path
    pages: list[Page] = field(default_factory=list)
    pcbs: list[Pcb] = field(default_factory=list)
    components: list[Component] = field(default_factory=list)
    nets: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    net_labels: list[str] = field(default_factory=list)
    bom: list[BomLine] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def pcb(self) -> Pcb | None:
        return self.pcbs[0] if self.pcbs else None

    @property
    def parts(self) -> list[Component]:
        return [c for c in self.components if c.is_part]

    @property
    def counts(self) -> dict[str, int]:
        return {
            "errors": sum(1 for i in self.issues if i.severity == "error"),
            "warnings": sum(1 for i in self.issues if i.severity == "warning"),
            "infos": sum(1 for i in self.issues if i.severity == "info"),
        }

    @property
    def verdict(self) -> str:
        if any(i.severity == "error" for i in self.issues):
            return "存在阻断性问题，建议修复后再出板"
        if any(i.severity == "warning" for i in self.issues):
            return "存在需要确认的风险项"
        return "未发现阻断性问题"
