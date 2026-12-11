"""BoardLens 命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .agent import run_cli as run_agent_cli
from .checks import review_project
from .jlc import JLCBridge, JLCError
from .llm import PROVIDERS
from .diff import diff_projects, render_json as render_diff_json, render_markdown as render_diff_markdown, summary_text as diff_summary
from .mcp import run_server
from .parser import ParseError, load_project
from .report import render_html, render_json, render_markdown, summary_text
from .studio import run_server as run_studio_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="boardlens",
        description="BoardLens（板鉴）— 嘉立创EDA .eprj3 工程体检与改版影响分析",
    )
    parser.add_argument("--version", action="version", version=f"boardlens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="快速体检，输出统计与主要问题")
    scan.add_argument("project", help=".eprj3 文件夹或索引文件")
    scan.add_argument("--json", action="store_true", help="输出 JSON")

    review = sub.add_parser("review", help="生成完整体检报告")
    review.add_argument("project", help=".eprj3 文件夹或索引文件")
    review.add_argument("--format", choices=["md", "markdown", "html", "json"], default="md")
    review.add_argument("--out", help="写入文件；不填则输出到 stdout")
    review.add_argument(
        "--fail-on",
        choices=["error", "warning", "none"],
        default="error",
        help="达到该级别时返回退出码 2，便于 CI 阻断（默认 error）",
    )

    diff = sub.add_parser("diff", help="对比两个工程的改版影响")
    diff.add_argument("old", help="旧版 .eprj3 工程")
    diff.add_argument("new", help="新版 .eprj3 工程")
    diff.add_argument("--format", choices=["md", "markdown", "json"], default="md")
    diff.add_argument("--out", help="写入文件；不填则输出到 stdout")
    diff.add_argument("--fail-on-change", action="store_true", help="有任何差异时返回退出码 2")

    mcp = sub.add_parser("mcp", help="启动 MCP stdio server")
    mcp.add_argument("--project", help="默认工程路径，工具调用时可省略 project 参数")

    ui = sub.add_parser("ui", help="启动本地 Web 界面 BoardLens Studio")
    ui.add_argument("--project", help="默认工程路径")
    ui.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本机 127.0.0.1）")
    ui.add_argument("--port", type=int, default=8765, help="监听端口；0 表示自动选择")
    ui.add_argument("--provider", choices=list(PROVIDERS), help="默认模型服务商")
    ui.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")

    agent = sub.add_parser("agent", help="用自然语言驱动工程体检（支持 Qwen/DeepSeek/OpenAI/Ollama）")
    agent.add_argument("question", nargs="?", help="要问 Agent 的问题；不填则做默认体检")
    agent.add_argument("--project", help="默认 .eprj3 工程路径")
    agent.add_argument(
        "--provider",
        choices=list(PROVIDERS),
        help="模型服务商：qwen/deepseek/openai/ollama/custom；默认按环境变量自动识别",
    )
    agent.add_argument("--model", help="覆盖模型，如 deepseek-chat / qwen-plus / gpt-4o-mini")
    agent.add_argument("--base-url", help="覆盖 OpenAI 兼容接口地址")
    agent.add_argument("--max-tokens", type=int, help="单次回复的 max_tokens")
    agent.add_argument("--trace", help="把完整对话写入 JSONL trace")
    agent.add_argument("--max-steps", type=int, default=6, help="最多 Agent 轮数（默认 6）")
    agent.add_argument("--max-tool-calls", type=int, default=12, help="最多工具调用次数（默认 12）")
    agent.add_argument("--max-total-tokens", type=int, default=200_000, help="token 预算（默认 200000）")

    jlc = sub.add_parser("jlc", help="调用嘉立创EDA官方 DRC（只读，需本机安装专业版）")
    jlc.add_argument("--project", help=".eprj3 工程路径；配合 --status 时可省略")
    jlc.add_argument("--pcb", help="PCB 名称或 UUID；不填则取第一块 PCB")
    jlc.add_argument("--exe", help="lceda-pro.exe 路径；默认自动查找")
    jlc.add_argument("--status", action="store_true", help="只检查 CLI 连接状态，不跑 DRC")
    jlc.add_argument("--json", action="store_true", help="输出 JSON")
    jlc.add_argument("--fail-on-error", action="store_true", help="DRC 不通过时返回退出码 2")

    return parser


def _write_or_print(text: str, out: str | None) -> None:
    if not out:
        sys.stdout.write(text)
        if not text.endswith("\n"):
            sys.stdout.write("\n")
        return
    path = Path(out).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"已写入 {path}")


def _exit_code(project, fail_on: str) -> int:
    if fail_on == "none":
        return 0
    counts = project.counts
    if counts["errors"]:
        return 2
    if fail_on == "warning" and counts["warnings"]:
        return 2
    return 0


def _configure_stdout() -> None:
    """管道/重定向时统一 UTF-8；真实控制台保留系统编码，避免 Windows 乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _run_jlc(args) -> int:
    bridge = JLCBridge(args.exe)
    if args.status:
        data = bridge.status()
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(f"嘉立创EDA CLI: {data.get('exe')}")
            if data.get("ok"):
                doctor = data.get("doctor") or {}
                mode = data.get("mode") or {}
                print(f"连接: {doctor.get('connected')}  模式: {mode.get('mode', '?')}")
            else:
                print(f"状态: {data.get('error')}")
        return 0 if data.get("ok") else 1

    if not args.project:
        print("错误: jlc 需要 --project <工程路径>（或使用 --status）。", file=sys.stderr)
        return 1
    result = bridge.run_drc(args.project, pcb=args.pcb)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        pcb = result.get("pcb") or {}
        counts = result.get("counts") or {}
        print("嘉立创官方 DRC（只读）")
        print(f"工程: {result.get('project')}")
        print(f"PCB: {pcb.get('name')} ({pcb.get('uuid')})")
        print(f"状态: {result.get('state')}   问题: {result.get('total')}")
        if counts:
            print("分类: " + "  ".join(f"{k} {v}" for k, v in counts.items()))
        for item in (result.get("violations") or [])[:10]:
            print(f"- [{item.get('type') or item.get('rule')}] {item.get('explanation') or ''}")
        if result.get("total", 0) > 10:
            print(f"... 其余 {result['total'] - 10} 条见 --json")
    if args.fail_on_error and result.get("state") == "failed":
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "mcp":
            return run_server(args.project)
        if args.command == "ui":
            return run_studio_server(
                project=args.project,
                host=args.host,
                port=args.port,
                open_browser=not args.no_browser,
                provider=args.provider,
            )
        if args.command == "agent":
            return run_agent_cli(args)
        if args.command == "jlc":
            return _run_jlc(args)
        if args.command == "scan":
            project = load_project(args.project)
            review_project(project)
            print(render_json(project) if args.json else summary_text(project))
            return 0
        if args.command == "review":
            project = load_project(args.project)
            review_project(project)
            fmt = "markdown" if args.format == "md" else args.format
            if fmt == "html":
                text = render_html(project)
            elif fmt == "json":
                text = render_json(project)
            else:
                text = render_markdown(project)
            _write_or_print(text, args.out)
            if args.out:
                print(summary_text(project))
            return _exit_code(project, args.fail_on)
        if args.command == "diff":
            old_project = load_project(args.old)
            new_project = load_project(args.new)
            review_project(old_project)
            review_project(new_project)
            result = diff_projects(old_project, new_project)
            fmt = "markdown" if args.format == "md" else args.format
            text = render_diff_json(result) if fmt == "json" else render_diff_markdown(result)
            _write_or_print(text, args.out)
            if args.out:
                print(diff_summary(result))
            if args.fail_on_change and result.has_changes:
                return 2
            return 0
    except (ParseError, OSError, ValueError, JLCError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 1
