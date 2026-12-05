"""BoardLens 命令行入口。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .checks import review_project
from .diff import diff_projects, render_json as render_diff_json, render_markdown as render_diff_markdown, summary_text as diff_summary
from .mcp import run_server
from .parser import ParseError, load_project
from .report import render_html, render_json, render_markdown, summary_text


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
    try:
        if not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "mcp":
            return run_server(args.project)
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
    except (ParseError, OSError, ValueError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 1
