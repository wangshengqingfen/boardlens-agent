"""极简 MCP stdio server：把 BoardLens 的体检/报告/对比能力暴露给 AI 客户端。

协议：JSON-RPC 2.0，一行一条消息；不依赖任何 MCP SDK。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .checks import review_project
from .diff import diff_projects, render_json as render_diff_json, render_markdown as render_diff_markdown, summary_text as diff_summary
from .parser import ParseError, load_project
from .report import render_html, render_json, render_markdown, summary_text

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "boardlens_scan",
        "description": "体检一个嘉立创EDA .eprj3 工程，返回图页/PCB/元件/网络统计和主要问题。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": ".eprj3 文件夹路径，或其中的 .eprj3 索引文件路径。",
                }
            },
            "required": ["project"],
        },
    },
    {
        "name": "boardlens_review",
        "description": "生成完整的 .eprj3 工程体检报告，支持 Markdown、HTML、JSON。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": ".eprj3 工程路径。"},
                "format": {
                    "type": "string",
                    "enum": ["markdown", "html", "json"],
                    "description": "报告格式，默认 markdown。",
                },
            },
            "required": ["project"],
        },
    },
    {
        "name": "boardlens_diff",
        "description": "对比两个 .eprj3 工程，输出电气/制造/装配/文档四类改版影响。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_project": {"type": "string", "description": "旧版 .eprj3 工程路径。"},
                "new_project": {"type": "string", "description": "新版 .eprj3 工程路径。"},
                "format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "description": "输出格式，默认 markdown。",
                },
            },
            "required": ["old_project", "new_project"],
        },
    },
]


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _tool_text(text: str, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def _load(path: str) -> Any:
    project = load_project(path)
    review_project(project)
    return project


def _call_tool(name: str, arguments: dict[str, Any], default_project: str | None) -> dict[str, Any]:
    if name == "boardlens_scan":
        path = arguments.get("project") or default_project
        if not path:
            return _tool_text("缺少 project 参数。", True)
        project = _load(path)
        return _tool_text(summary_text(project))
    if name == "boardlens_review":
        path = arguments.get("project") or default_project
        if not path:
            return _tool_text("缺少 project 参数。", True)
        project = _load(path)
        fmt = str(arguments.get("format") or "markdown").lower()
        if fmt == "html":
            return _tool_text(render_html(project))
        if fmt == "json":
            return _tool_text(render_json(project))
        return _tool_text(render_markdown(project))
    if name == "boardlens_diff":
        old_path = arguments.get("old_project")
        new_path = arguments.get("new_project")
        if not old_path or not new_path:
            return _tool_text("缺少 old_project 或 new_project 参数。", True)
        old_project = _load(str(old_path))
        new_project = _load(str(new_path))
        result = diff_projects(old_project, new_project)
        fmt = str(arguments.get("format") or "markdown").lower()
        if fmt == "json":
            return _tool_text(render_diff_json(result))
        return _tool_text(render_diff_markdown(result) if result.has_changes else diff_summary(result))
    return _tool_text(f"未知工具：{name}", True)


def handle_request(request: Any, default_project: str | None = None) -> dict[str, Any] | None:
    if not isinstance(request, dict):
        return _error(None, -32600, "请求必须是 JSON 对象")
    request_id = request.get("id")
    method = request.get("method")
    if not isinstance(method, str):
        return _error(request_id, -32600, "缺少 method")
    if method == "initialize":
        return _result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "boardlens", "version": __version__},
            },
        )
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": TOOLS})
    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name") if isinstance(params, dict) else None
        arguments = params.get("arguments") if isinstance(params, dict) else None
        if not isinstance(name, str):
            return _error(request_id, -32602, "tools/call 缺少 name")
        if not isinstance(arguments, dict):
            arguments = {}
        if not any(tool["name"] == name for tool in TOOLS):
            return _error(request_id, -32602, f"未知工具：{name}")
        try:
            return _result(request_id, _call_tool(name, arguments, default_project))
        except (ParseError, OSError, ValueError) as exc:
            return _result(request_id, _tool_text(f"处理失败：{exc}", True))
    # 通知（没有 id）不需要响应；未知请求给出标准错误。
    if "id" not in request:
        return None
    return _error(request_id, -32601, f"不支持的方法：{method}")


def _use_utf8_stdio() -> None:
    """MCP 的 stdio 必须是 UTF-8；Windows 默认可能是 GBK。"""
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def run_server(default_project: str | None = None) -> int:
    _use_utf8_stdio()
    if default_project:
        default_project = str(Path(default_project).expanduser())
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            response = _error(None, -32700, f"JSON 解析失败：{exc}")
        else:
            response = handle_request(request, default_project)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
