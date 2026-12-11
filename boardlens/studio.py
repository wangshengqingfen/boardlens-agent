"""BoardLens Studio：本地 Web 界面。

只依赖 Python 标准库，默认绑定 127.0.0.1。后端复用 CLI 已有的
load_project / review_project / diff_projects / BoardLensAgent，
不重新实现解析和规则。
"""

from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import __version__
from .agent import BoardLensAgent, ToolBox
from .checks import review_project
from .diff import diff_projects, render_json as render_diff_json, render_markdown as render_diff_markdown, summary_text as diff_summary
from .jlc import JLCBridge, JLCError, find_executable
from .llm import LLMClient, LLMError, PROVIDERS
from .parser import ParseError, load_project
from .report import project_to_dict, render_html, render_json, render_markdown, summary_text
from .workflows import get_workflow, list_workflows

STATIC_DIR = Path(__file__).resolve().parent / "studio_assets"
MAX_BODY = 1_000_000
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _provider_payload(name: str) -> dict[str, Any]:
    preset = PROVIDERS[name]
    return {
        "name": preset.name,
        "label": preset.label,
        "model": preset.model,
        "base_url": preset.base_url,
        "key_envs": list(preset.key_envs),
        "allow_empty_key": preset.allow_empty_key,
        "homepage": preset.homepage,
    }


def _key_available(name: str) -> bool:
    preset = PROVIDERS[name]
    if preset.allow_empty_key:
        return True
    if os.environ.get("BOARDLENS_API_KEY", "").strip():
        return True
    return any(os.environ.get(env, "").strip() for env in preset.key_envs)


def _detect_provider() -> str:
    explicit = os.environ.get("BOARDLENS_PROVIDER", "").strip().lower()
    if explicit in PROVIDERS:
        return explicit
    for name in ("deepseek", "qwen", "openai"):
        if _key_available(name):
            return name
    return "deepseek"


def _demo_project() -> str:
    candidates = [
        Path.cwd() / "tests" / "fixtures" / "example",
        Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "example",
    ]
    for candidate in candidates:
        if (candidate / "eprj3-example.eprj3").is_file() or candidate.is_dir():
            return str(candidate)
    return ""


def _project_payload(path: str) -> dict[str, Any]:
    project = load_project(path)
    review_project(project)
    data = project_to_dict(project)
    data["summary"] = summary_text(project)
    data["parts"] = [
        {
            "designator": comp.designator,
            "device": comp.device,
            "footprint": comp.footprint,
            "value": comp.value,
            "page": comp.page,
            "side": comp.side,
            "source": comp.source,
            "kind": comp.kind,
            "pins": [{"pad": pad, "net": net} for pad, net in sorted(comp.pins.items())],
            "unconnected_pads": comp.unconnected_pads,
        }
        for comp in project.parts
    ]
    return data


def _diff_payload(old_path: str, new_path: str) -> dict[str, Any]:
    old_project = load_project(old_path)
    new_project = load_project(new_path)
    review_project(old_project)
    review_project(new_project)
    result = diff_projects(old_project, new_project)
    return {
        "old": old_path,
        "new": new_path,
        "summary_text": diff_summary(result),
        "markdown": render_diff_markdown(result),
        "data": json.loads(render_diff_json(result)),
    }


class BoardLensHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], default_project: str | None = None, default_provider: str | None = None) -> None:
        super().__init__(address, BoardLensHandler)
        self.default_project = default_project or ""
        self.default_provider = default_provider or _detect_provider()


class BoardLensHandler(BaseHTTPRequestHandler):
    server: BoardLensHTTPServer

    def log_message(self, fmt: str, *args: Any) -> None:
        # 默认访问日志会刷屏；只保留错误。
        if args and str(args[0]).startswith(("4", "5")):
            print(f"[studio] {fmt % args}", file=sys.stderr)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ValueError("请求体过大。")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"请求体不是合法 JSON：{exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象。")
        return data

    def _static(self, name: str, content_type: str) -> None:
        path = STATIC_DIR / name
        if not path.is_file():
            self._error(404, f"缺少静态文件 {name}")
            return
        self._send(200, path.read_bytes(), content_type)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                self._static("index.html", "text/html; charset=utf-8")
                return
            if path == "/static/app.js":
                self._static("app.js", "application/javascript; charset=utf-8")
                return
            if path == "/static/style.css":
                self._static("style.css", "text/css; charset=utf-8")
                return
            if path == "/api/state":
                self._json(200, self._state())
                return
            if path == "/api/jlc/status":
                self._json(200, self._jlc_status())
                return
            if path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
                return
            self._error(404, "页面不存在。")
        except (OSError, ValueError) as exc:
            self._error(500, str(exc))

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path == "/api/scan":
                data = self._read_json()
                project = str(data.get("project") or self.server.default_project or "").strip()
                if not project:
                    raise ValueError("请填写 .eprj3 工程路径。")
                self._json(200, {"ok": True, "project": _project_payload(project)})
                return
            if path == "/api/review":
                data = self._read_json()
                project = str(data.get("project") or self.server.default_project or "").strip()
                if not project:
                    raise ValueError("请填写 .eprj3 工程路径。")
                fmt = str(data.get("format") or "html").lower()
                parsed = load_project(project)
                review_project(parsed)
                if fmt in ("md", "markdown"):
                    content = render_markdown(parsed)
                    fmt = "markdown"
                elif fmt == "json":
                    content = render_json(parsed)
                else:
                    content = render_html(parsed)
                    fmt = "html"
                self._json(
                    200,
                    {
                        "ok": True,
                        "format": fmt,
                        "content": content,
                        "name": f"boardlens-report.{ 'html' if fmt == 'html' else 'md' if fmt == 'markdown' else 'json' }",
                    },
                )
                return
            if path == "/api/diff":
                data = self._read_json()
                old_path = str(data.get("old") or "").strip()
                new_path = str(data.get("new") or "").strip()
                if not old_path or not new_path:
                    raise ValueError("请填写旧版和新版工程路径。")
                self._json(200, {"ok": True, "diff": _diff_payload(old_path, new_path)})
                return
            if path == "/api/agent":
                self._agent()
                return
            if path == "/api/jlc/drc":
                self._jlc_drc()
                return
            self._error(404, "接口不存在。")
        except (ParseError, OSError, ValueError) as exc:
            self._error(400, str(exc))
        except LLMError as exc:
            self._error(400, str(exc))
        except JLCError as exc:
            self._error(400, str(exc))
        except Exception as exc:  # noqa: BLE001 - 本地工具，返回可读错误即可
            self._error(500, f"服务器错误：{exc}")

    def _state(self) -> dict[str, Any]:
        providers = [_provider_payload(name) for name in PROVIDERS]
        default_provider = self.server.default_provider or _detect_provider()
        if default_provider not in PROVIDERS:
            default_provider = "deepseek"
        return {
            "ok": True,
            "version": __version__,
            "default_project": self.server.default_project or _demo_project(),
            "demo_project": _demo_project(),
            "default_provider": default_provider,
            "providers": providers,
            "key_available": {name: _key_available(name) for name in PROVIDERS},
            "workflows": list_workflows(),
            "jlc": self._jlc_status(),
            "rules": "BOM001-005 / NET001-004 / PRJ001-006",
        }

    def _jlc_status(self) -> dict[str, Any]:
        try:
            exe = find_executable()
        except JLCError as exc:
            return {"ok": False, "available": False, "error": str(exc)}
        return {"ok": True, "available": True, "exe": exe}

    def _jlc_drc(self) -> None:
        data = self._read_json()
        project = str(data.get("project") or self.server.default_project or "").strip()
        if not project:
            raise ValueError("请填写 .eprj3 工程路径。")
        bridge = JLCBridge(exe=str(data.get("exe") or "").strip() or None)
        result = bridge.run_drc(project, pcb=str(data.get("pcb") or "").strip() or None)
        self._json(200, {"ok": True, "drc": result})

    def _agent(self) -> None:
        data = self._read_json()
        project = str(data.get("project") or self.server.default_project or "").strip()
        workflow_id = str(data.get("workflow") or "").strip().lower()
        workflow = get_workflow(workflow_id)
        if workflow_id and workflow is None:
            raise ValueError(f"未知工作流：{workflow_id}")
        question = str(data.get("question") or "").strip()
        if not question and workflow:
            question = workflow.default_question
        if not question:
            question = "请体检这个工程，并按严重程度给出优先修复清单。"
        old_path = str(data.get("old") or "").strip()
        new_path = str(data.get("new") or "").strip()
        if workflow and workflow.needs_diff:
            if not old_path or not new_path:
                raise ValueError("改版评审工作流需要旧版和新版工程路径。")
            question = f"旧版工程路径：{old_path}\n新版工程路径：{new_path}\n\n{question}"
        provider = str(data.get("provider") or "").strip().lower()
        if provider and provider not in PROVIDERS:
            raise ValueError(f"未知服务商：{provider}")
        model = str(data.get("model") or "").strip()
        base_url = str(data.get("base_url") or "").strip()
        api_key = str(data.get("api_key") or "").strip()
        if not provider:
            provider = self.server.default_provider or _detect_provider()
        if provider not in PROVIDERS:
            raise ValueError(f"未知服务商：{provider}")

        preset = PROVIDERS[provider]
        if api_key:
            client = LLMClient(
                api_key=api_key,
                model=model or preset.model,
                base_url=base_url or preset.base_url,
                provider=provider,
                allow_empty_key=preset.allow_empty_key,
            )
        else:
            client = LLMClient.from_env(provider=provider)
            if model:
                client.model = model
            if base_url:
                client.base_url = base_url.rstrip("/")
        allowed_tools = workflow.tools if workflow else None
        toolbox = ToolBox(default_project=project or None, allowed_tools=allowed_tools)
        agent = BoardLensAgent(
            model=client,
            toolbox=toolbox,
            max_steps=6,
            max_tool_calls=12,
            max_total_tokens=200_000,
            system_prompt=workflow.system_prompt if workflow else None,
            tools=workflow.tool_specs if workflow else None,
            agent_name=workflow.agent_name if workflow else "BoardLens Agent",
        )
        result = agent.run(question, project=project or None)
        self._json(
            200,
            {
                "ok": True,
                "answer": result.answer,
                "model": result.model,
                "provider": provider,
                "workflow": workflow.id if workflow else "",
                "agent": result.agent_name,
                "usage": result.usage,
                "tool_calls": result.tool_calls,
                "stopped_reason": result.stopped_reason,
            },
        )


def create_server(
    project: str | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
    provider: str | None = None,
) -> BoardLensHTTPServer:
    """给测试和 run_server 共用的工厂；port=0 时由系统分配。"""
    return BoardLensHTTPServer((host, port), default_project=project, default_provider=provider)


def run_server(
    project: str | None = None,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    provider: str | None = None,
) -> int:
    server = create_server(project=project, host=host, port=port, provider=provider)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    print(f"BoardLens Studio 已启动：{url}", flush=True)
    print("只监听本机；按 Ctrl+C 停止。", flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
    finally:
        server.server_close()
    return 0
