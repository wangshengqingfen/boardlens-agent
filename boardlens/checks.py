"""工程体检规则。

规则编号会在报告、测试和 MCP 返回中复用，保持稳定：
  BOM001 缺位号      BOM002 位号重复     BOM003 缺器件
  BOM004 缺封装      BOM005 原理图/PCB 不一致
  NET001 未连接焊盘  NET002 单焊盘网络   NET003 网络名重复
  NET004 自动网络名  PRJ001 缺图页/PCB   PRJ002 空图页
  PRJ003 无元件      PRJ004 PCB 无元件   PRJ005 多板提示
  PRJ006 解析告警
"""

from __future__ import annotations

import re

from .model import Component, Issue, Project, SEVERITY_ORDER


def _issue(
    rule: str,
    severity: str,
    title: str,
    detail: str,
    refs: list[str] | None = None,
    suggestion: str = "",
) -> Issue:
    return Issue(
        rule=rule,
        severity=severity,
        title=title,
        detail=detail,
        refs=refs or [],
        suggestion=suggestion,
    )


def _normalize_net(name: str) -> str:
    return re.sub(r"\s+", "", name or "").lower()


def _auto_net(name: str) -> bool:
    return bool(re.match(r"^(N\$|NetPad|Net-|Net_|Net\d+)", name or "", re.IGNORECASE))


def _looks_like_connector(comp: Component) -> bool:
    text = f"{comp.designator} {comp.device} {comp.footprint}".lower()
    return any(
        key in text
        for key in ("connector", "type-c", "type c", "usb", "header", "socket", "terminal", "排针", "连接器")
    )


def review_project(project: Project) -> list[Issue]:
    issues: list[Issue] = []
    parts = project.parts

    # ---- BOM ----
    for comp in project.components:
        if comp.kind == "unknown" and (comp.device or comp.name):
            label = comp.device or comp.name
            issues.append(
                _issue(
                    "BOM001",
                    "error",
                    "元件缺少位号",
                    f"器件 {label} 没有 Designator，无法进入 BOM、贴片和装配。",
                    refs=[comp.page or "PCB"],
                    suggestion="在原理图中给该器件填写位号，并同步到 PCB。",
                )
            )

    duplicates = project.meta.get("duplicates") or []
    duplicate_pages = project.meta.get("duplicate_pages") or {}
    for designator in duplicates:
        pages = duplicate_pages.get(designator) or sorted(
            {c.page for c in project.components if c.designator == designator and c.page}
        )
        where = "、".join(pages) if pages else "原理图"
        issues.append(
            _issue(
                "BOM002",
                "error",
                "位号重复",
                f"位号 {designator} 在 {where} 中出现多次，BOM 会把它当成多个器件。",
                refs=[designator],
                suggestion="检查是否复制粘贴后忘记重新编号；可用 EDA 的位号重排功能。",
            )
        )

    for comp in parts:
        if not comp.device:
            issues.append(
                _issue(
                    "BOM003",
                    "error",
                    "元件缺少器件信息",
                    f"{comp.designator} 没有解析到 Device，BOM 无法确定型号。",
                    refs=[comp.designator],
                    suggestion="确认器件已绑定 Device，或 DEVICE 文档是否随工程保存。",
                )
            )
        if not comp.footprint:
            issues.append(
                _issue(
                    "BOM004",
                    "warning",
                    "元件缺少封装",
                    f"{comp.designator}（{comp.device or '未知器件'}）没有封装，无法生成可制造的 BOM。",
                    refs=[comp.designator],
                    suggestion="在原理图或 PCB 中给器件分配封装。",
                )
            )
        if comp.source == "sch":
            issues.append(
                _issue(
                    "BOM005",
                    "error",
                    "原理图与 PCB 不一致",
                    f"{comp.designator} 只在原理图中出现，PCB 中找不到同位号。",
                    refs=[comp.designator],
                    suggestion="确认是漏放、漏同步，还是 PCB 中被改号。",
                )
            )
        elif comp.source == "pcb":
            issues.append(
                _issue(
                    "BOM005",
                    "error",
                    "原理图与 PCB 不一致",
                    f"{comp.designator} 只在 PCB 中出现，原理图中找不到同位号。",
                    refs=[comp.designator],
                    suggestion="确认是漏画原理图，还是位号在 PCB 中被单独修改。",
                )
            )

    # ---- NET ----
    for comp in parts:
        missing = comp.unconnected_pads
        if missing:
            connector = _looks_like_connector(comp)
            severity = "info" if connector else "warning"
            if connector:
                why = "连接器空脚通常是未使用的可选引脚，需结合连接器定义确认。"
            else:
                why = "确认是故意悬空（如 NC/测试点），否则补上连线或网络标签。"
            issues.append(
                _issue(
                    "NET001",
                    severity,
                    "焊盘未连接",
                    f"{comp.designator} 的焊盘 {', '.join(missing)} 没有分配网络。",
                    refs=[comp.designator],
                    suggestion=why,
                )
            )

    for net, pins in sorted(project.nets.items()):
        if len(pins) == 1:
            designator, pad = pins[0]
            issues.append(
                _issue(
                    "NET002",
                    "warning",
                    "单焊盘网络",
                    f"网络 {net} 只有 1 个焊盘（{designator}.{pad}），可能是悬空、测试点或漏连。",
                    refs=[net],
                    suggestion="确认该网络是否应该连到其他器件；若为测试点可忽略。",
                )
            )

    net_groups: dict[str, list[str]] = {}
    for net in project.nets:
        net_groups.setdefault(_normalize_net(net), []).append(net)
    for normalized, names in sorted(net_groups.items()):
        if len(names) > 1:
            issues.append(
                _issue(
                    "NET003",
                    "warning",
                    "网络名重复",
                    f"以下网络名忽略大小写/空格后相同：{', '.join(sorted(names))}，可能被 EDA 视为不同网络。",
                    refs=sorted(names),
                    suggestion="统一网络命名，避免 VCC 与 vcc、GND 与 GND 空格这类隐性分裂。",
                )
            )

    auto_nets = sorted(net for net in project.nets if _auto_net(net))
    for net in auto_nets[:10]:
        issues.append(
            _issue(
                "NET004",
                "info",
                "自动网络名",
                f"网络 {net} 看起来是 EDA 自动生成的名字，评审时不易理解。",
                refs=[net],
                suggestion="给关键网络起可读的名字（如 UART_TX、3V3、RESET_N）。",
            )
        )

    # ---- 工程级 ----
    if not project.pages:
        issues.append(
            _issue(
                "PRJ001",
                "error",
                "工程没有原理图图页",
                "没有解析到任何 SCH_PAGE，无法进行 BOM 和网络检查。",
                suggestion="确认工程索引 profile.sheets 与 sch/ 目录是否完整。",
            )
        )
    if not project.pcbs:
        issues.append(
            _issue(
                "PRJ001",
                "error",
                "工程没有 PCB",
                "没有解析到任何 PCB 文档，无法检查焊盘连接和制造影响。",
                suggestion="确认工程索引 profile.pcbs 与 pcb/ 目录是否完整。",
            )
        )
    if not parts and (project.pages or project.pcbs):
        issues.append(
            _issue(
                "PRJ003",
                "error",
                "工程没有可识别元件",
                "所有图页和 PCB 中都没有带位号的器件。",
                suggestion="确认器件是否只有图形、没有 Designator，或工程是否为空模板。",
            )
        )
    for page in project.pages:
        if not page.parts:
            issues.append(
                _issue(
                    "PRJ002",
                    "info",
                    "空图页",
                    f"图页 {page.title} 没有带位号的元件（可能只有图框/电源符号）。",
                    refs=[page.title],
                    suggestion="确认该页是否尚未设计完成，或器件是否漏填位号。",
                )
            )
    for pcb in project.pcbs:
        if not pcb.parts:
            issues.append(
                _issue(
                    "PRJ004",
                    "error",
                    "PCB 没有元件",
                    f"PCB {pcb.title} 中没有带位号的器件。",
                    refs=[pcb.title],
                    suggestion="确认 PCB 是否为空板，或器件是否未同步。",
                )
            )
    if project.meta.get("board_count", 0) > 1:
        issues.append(
            _issue(
                "PRJ005",
                "info",
                "多板工程",
                f"工程包含 {project.meta['board_count']} 个 board，本版本按合并后的位号统计，可能误报重复位号。",
                suggestion="多板工程建议按 board 分开检查；当前版本先给出合并视图。",
            )
        )
    for warning in project.warnings:
        issues.append(
            _issue(
                "PRJ006",
                "warning",
                "解析告警",
                warning,
                suggestion="检查工程目录是否被移动、重命名，或索引是否过期。",
            )
        )

    issues.sort(key=lambda item: (SEVERITY_ORDER.get(item.severity, 9), item.rule, item.refs))
    project.issues = issues
    return issues
