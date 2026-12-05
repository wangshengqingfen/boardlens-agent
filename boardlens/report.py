"""报告输出：Markdown、HTML、JSON。"""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Any, Iterable

from .model import IMPACT_LABEL, Issue, Project, SEVERITY_LABEL


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.replace("|", "\\|").replace("\n", "<br>")
    return text or "-"


def _md_table(headers: list[str], rows: Iterable[Iterable[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(value) for value in row) + " |")
    return "\n".join(lines)


def _pin_text(pins: list[tuple[str, str]], limit: int = 12) -> str:
    items = [f"{designator}.{pad}" for designator, pad in pins]
    if not items:
        return "-"
    if len(items) > limit:
        return ", ".join(items[:limit]) + f" … 等 {len(items)} 个"
    return ", ".join(items)


def _issue_counts(project: Project) -> dict[str, int]:
    return project.counts


def summary_text(project: Project) -> str:
    counts = _issue_counts(project)
    lines = [
        "BoardLens · 工程体检",
        f"工程: {project.name}",
        f"路径: {project.root}",
        (
            f"图页 {len(project.pages)} | PCB {len(project.pcbs)} | "
            f"元件 {len(project.parts)} | 网络 {len(project.nets)} | BOM {len(project.bom)} 行"
        ),
        f"问题: {counts['errors']} 错误 / {counts['warnings']} 警告 / {counts['infos']} 提示",
        f"结论: {project.verdict}",
    ]
    shown = [issue for issue in project.issues if issue.severity in {"error", "warning"}][:6]
    if shown:
        lines.append("")
        for issue in shown:
            lines.append(f"- [{issue.severity_label}] {issue.rule} {issue.title}: {issue.detail}")
        remaining = len([i for i in project.issues if i.severity in {"error", "warning"}]) - len(shown)
        if remaining > 0:
            lines.append(f"- … 另有 {remaining} 条错误/警告，见完整报告")
    return "\n".join(lines)


def render_markdown(project: Project, generated_at: str | None = None) -> str:
    generated_at = generated_at or _now()
    counts = _issue_counts(project)
    lines: list[str] = [
        "# BoardLens 工程体检报告",
        "",
        f"- **工程**：`{project.name}`",
        f"- **路径**：`{project.root}`",
        f"- **生成时间**：{generated_at}",
        "",
        "## 总览",
        "",
        _md_table(
            ["图页", "PCB", "元件", "BOM 行", "网络", "焊盘网络"],
            [[len(project.pages), len(project.pcbs), len(project.parts), len(project.bom), len(project.nets), project.meta.get("pad_net_count", 0)]],
        ),
        "",
        _md_table(
            ["错误", "警告", "提示"],
            [[counts["errors"], counts["warnings"], counts["infos"]]],
        ),
        "",
        f"> **结论**：{project.verdict}",
        "",
        "## 问题清单",
        "",
    ]
    if project.issues:
        lines.append(
            _md_table(
                ["级别", "规则", "对象", "说明", "建议"],
                (
                    [issue.severity_label, issue.rule, issue.ref_text, issue.detail, issue.suggestion]
                    for issue in project.issues
                ),
            )
        )
    else:
        lines.append("未发现问题。")
    lines.extend(["", "## BOM", ""])
    if project.bom:
        lines.append(
            _md_table(
                ["位号", "数量", "器件", "封装", "值", "面"],
                (
                    [line.designator_text, line.qty, line.device, line.footprint, line.value, line.side]
                    for line in project.bom
                ),
            )
        )
    else:
        lines.append("没有可识别的元件。")
    lines.extend(["", "## 网络", ""])
    if project.nets:
        lines.append(
            _md_table(
                ["网络", "引脚数", "连接"],
                ([net, len(pins), _pin_text(pins)] for net, pins in sorted(project.nets.items())),
            )
        )
    else:
        lines.append("没有解析到 PCB 网络。")
    lines.extend(["", "## 图页", ""])
    if project.pages:
        lines.append(
            _md_table(
                ["图页", "原理图", "元件数", "网络标签"],
                (
                    [page.title, page.schematic, len(page.parts), ", ".join(page.net_labels) or "-"]
                    for page in project.pages
                ),
            )
        )
    else:
        lines.append("没有图页。")
    lines.extend(["", "## 元件明细", ""])
    if project.parts:
        lines.append(
            _md_table(
                ["位号", "器件", "封装", "值", "图页", "面", "焊盘/期望"],
                (
                    [
                        comp.designator,
                        comp.device,
                        comp.footprint,
                        comp.value,
                        comp.page,
                        comp.side,
                        f"{len(comp.pins)}/{len(comp.expected_pads)}" if comp.expected_pads else f"{len(comp.pins)}/-",
                    ]
                    for comp in project.parts
                ),
            )
        )
    else:
        lines.append("没有带位号的元件。")
    if project.warnings:
        lines.extend(["", "## 解析告警", ""])
        for warning in project.warnings:
            lines.append(f"- {warning}")
    lines.extend(["", "---", "", "由 BoardLens（板鉴）生成；规则编号与建议仅辅助评审，最终以工程师判断为准。"])
    return "\n".join(lines)


def project_to_dict(project: Project) -> dict[str, Any]:
    counts = _issue_counts(project)
    return {
        "name": project.name,
        "root": str(project.root),
        "verdict": project.verdict,
        "counts": {
            "pages": len(project.pages),
            "pcbs": len(project.pcbs),
            "parts": len(project.parts),
            "bom_lines": len(project.bom),
            "nets": len(project.nets),
            "pad_nets": project.meta.get("pad_net_count", 0),
            "errors": counts["errors"],
            "warnings": counts["warnings"],
            "infos": counts["infos"],
        },
        "pages": [
            {
                "title": page.title,
                "schematic": page.schematic,
                "file": page.file,
                "parts": [comp.designator for comp in page.parts],
                "net_labels": page.net_labels,
            }
            for page in project.pages
        ],
        "pcbs": [
            {
                "title": pcb.title,
                "file": pcb.file,
                "parts": [comp.designator for comp in pcb.parts],
                "nets": pcb.net_names,
            }
            for pcb in project.pcbs
        ],
        "components": [
            {
                "designator": comp.designator,
                "device": comp.device,
                "footprint": comp.footprint,
                "value": comp.value,
                "name": comp.name,
                "page": comp.page,
                "side": comp.side,
                "source": comp.source,
                "kind": comp.kind,
                "pins": comp.pins,
                "expected_pads": comp.expected_pads,
                "unconnected_pads": comp.unconnected_pads,
            }
            for comp in project.components
        ],
        "bom": [
            {
                "designators": line.designators,
                "device": line.device,
                "footprint": line.footprint,
                "value": line.value,
                "qty": line.qty,
                "side": line.side,
            }
            for line in project.bom
        ],
        "nets": [
            {
                "name": net,
                "count": len(pins),
                "pins": [{"designator": designator, "pad": pad} for designator, pad in pins],
            }
            for net, pins in sorted(project.nets.items())
        ],
        "issues": [
            {
                "rule": issue.rule,
                "severity": issue.severity,
                "title": issue.title,
                "detail": issue.detail,
                "refs": issue.refs,
                "suggestion": issue.suggestion,
            }
            for issue in project.issues
        ],
        "warnings": project.warnings,
        "meta": project.meta,
    }


def render_json(project: Project) -> str:
    return json.dumps(project_to_dict(project), ensure_ascii=False, indent=2)


def _badge(issue: Issue) -> str:
    return f'<span class="badge {issue.severity}">{html.escape(issue.severity_label)}</span>'


def _html_table(headers: list[str], rows: Iterable[Iterable[Any]]) -> str:
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = []
    for row in rows:
        cells = "".join(f"<td>{html.escape('' if v is None else str(v)) or '-'}</td>" for v in row)
        body.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def render_html(project: Project, generated_at: str | None = None) -> str:
    generated_at = generated_at or _now()
    counts = _issue_counts(project)
    issue_rows = []
    for issue in project.issues:
        issue_rows.append(
            f"<tr><td>{_badge(issue)}</td><td>{html.escape(issue.rule)}</td>"
            f"<td>{html.escape(issue.ref_text)}</td><td>{html.escape(issue.detail)}</td>"
            f"<td>{html.escape(issue.suggestion)}</td></tr>"
        )
    issue_table = (
        "<table><thead><tr><th>级别</th><th>规则</th><th>对象</th><th>说明</th><th>建议</th></tr></thead>"
        f"<tbody>{''.join(issue_rows)}</tbody></table>"
        if issue_rows
        else "<p class='ok'>未发现问题。</p>"
    )
    bom_rows = "".join(
        f"<tr><td>{html.escape(line.designator_text)}</td><td>{line.qty}</td>"
        f"<td>{html.escape(line.device)}</td><td>{html.escape(line.footprint)}</td>"
        f"<td>{html.escape(line.value)}</td><td>{html.escape(line.side)}</td></tr>"
        for line in project.bom
    )
    net_rows = "".join(
        f"<tr><td>{html.escape(net)}</td><td>{len(pins)}</td><td>{html.escape(_pin_text(pins))}</td></tr>"
        for net, pins in sorted(project.nets.items())
    )
    component_rows = "".join(
        f"<tr><td>{html.escape(comp.designator)}</td><td>{html.escape(comp.device)}</td>"
        f"<td>{html.escape(comp.footprint)}</td><td>{html.escape(comp.value)}</td>"
        f"<td>{html.escape(comp.page)}</td><td>{html.escape(comp.side)}</td></tr>"
        for comp in project.parts
    )
    page_rows = "".join(
        f"<tr><td>{html.escape(page.title)}</td><td>{html.escape(page.schematic)}</td>"
        f"<td>{len(page.parts)}</td><td>{html.escape(', '.join(page.net_labels) or '-')}</td></tr>"
        for page in project.pages
    )
    warnings_html = ""
    if project.warnings:
        warnings_html = "<h2>解析告警</h2><ul>" + "".join(
            f"<li>{html.escape(w)}</li>" for w in project.warnings
        ) + "</ul>"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BoardLens 工程体检报告 · {html.escape(project.name)}</title>
<style>
:root {{ color-scheme: light; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif;
       margin: 0; padding: 32px; color: #17202a; background: #f6f8fb; }}
main {{ max-width: 1100px; margin: 0 auto; background: #fff; padding: 32px 36px;
        border-radius: 14px; box-shadow: 0 8px 30px rgba(20, 40, 80, .08); }}
h1 {{ margin: 0 0 6px; font-size: 28px; }}
.sub {{ color: #5b6b7c; margin-bottom: 24px; }}
.cards {{ display: flex; flex-wrap: wrap; gap: 12px; margin: 20px 0; }}
.card {{ flex: 1 1 120px; background: #f2f6ff; border: 1px solid #dce6f8; border-radius: 10px; padding: 14px 16px; }}
.card .num {{ font-size: 26px; font-weight: 700; color: #1d4ed8; }}
.card .label {{ color: #5b6b7c; font-size: 13px; }}
.verdict {{ padding: 14px 16px; border-radius: 10px; background: #eefbf3; border: 1px solid #c9efd9; margin: 18px 0; }}
.verdict.bad {{ background: #fff1f0; border-color: #ffd2cc; }}
h2 {{ margin-top: 30px; font-size: 20px; border-left: 4px solid #1d4ed8; padding-left: 10px; }}
table {{ width: 100%; border-collapse: collapse; margin: 10px 0 18px; font-size: 14px; }}
th {{ text-align: left; background: #f2f6ff; color: #334155; padding: 9px 10px; border-bottom: 1px solid #dce6f8; }}
td {{ padding: 9px 10px; border-bottom: 1px solid #edf1f7; vertical-align: top; }}
tr:hover td {{ background: #fafcff; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
.badge.error {{ background: #ffe4e0; color: #b42318; }}
.badge.warning {{ background: #fff4d6; color: #93610a; }}
.badge.info {{ background: #e5f0ff; color: #1d4ed8; }}
.ok {{ color: #157347; font-weight: 600; }}
.meta {{ color: #6b7c8e; font-size: 13px; margin-top: 22px; }}
code {{ background: #f2f4f7; padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
<main>
<h1>BoardLens 工程体检报告</h1>
<div class="sub">工程 <code>{html.escape(project.name)}</code> · 生成于 {html.escape(generated_at)}</div>
<div class="cards">
  <div class="card"><div class="num">{len(project.pages)}</div><div class="label">图页</div></div>
  <div class="card"><div class="num">{len(project.pcbs)}</div><div class="label">PCB</div></div>
  <div class="card"><div class="num">{len(project.parts)}</div><div class="label">元件</div></div>
  <div class="card"><div class="num">{len(project.bom)}</div><div class="label">BOM 行</div></div>
  <div class="card"><div class="num">{len(project.nets)}</div><div class="label">网络</div></div>
  <div class="card"><div class="num">{counts['errors']}</div><div class="label">错误</div></div>
  <div class="card"><div class="num">{counts['warnings']}</div><div class="label">警告</div></div>
</div>
<div class="verdict {'bad' if counts['errors'] else ''}"><strong>结论：</strong>{html.escape(project.verdict)}</div>
<h2>问题清单</h2>
{issue_table}
<h2>BOM</h2>
<table><thead><tr><th>位号</th><th>数量</th><th>器件</th><th>封装</th><th>值</th><th>面</th></tr></thead>
<tbody>{bom_rows or '<tr><td colspan="6">没有可识别的元件。</td></tr>'}</tbody></table>
<h2>网络</h2>
<table><thead><tr><th>网络</th><th>引脚数</th><th>连接</th></tr></thead>
<tbody>{net_rows or '<tr><td colspan="3">没有解析到 PCB 网络。</td></tr>'}</tbody></table>
<h2>元件明细</h2>
<table><thead><tr><th>位号</th><th>器件</th><th>封装</th><th>值</th><th>图页</th><th>面</th></tr></thead>
<tbody>{component_rows or '<tr><td colspan="6">没有带位号的元件。</td></tr>'}</tbody></table>
<h2>图页</h2>
<table><thead><tr><th>图页</th><th>原理图</th><th>元件数</th><th>网络标签</th></tr></thead>
<tbody>{page_rows or '<tr><td colspan="4">没有图页。</td></tr>'}</tbody></table>
{warnings_html}
<p class="meta">由 BoardLens（板鉴）生成；规则编号与建议仅辅助评审，最终以工程师判断为准。</p>
</main>
</body>
</html>
"""


def impact_label(impact: str) -> str:
    return IMPACT_LABEL.get(impact, impact)


def severity_label(severity: str) -> str:
    return SEVERITY_LABEL.get(severity, severity)
