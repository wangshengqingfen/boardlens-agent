"""JLC EDA bridge.

This module talks to the locally installed 嘉立创EDA (LCEDA) CLI.  It is a
read-only bridge: it opens a project in a headless session, asks the official
DRC engine to check the PCB, then closes the session again.

It deliberately does **not** pretend to be a JLC AI client.  At the time of
writing 嘉立创 has no public "design AI" API; what is public is the EDA CLI,
the extension API, and the DRC/DFM engine.  The bridge exposes those official
capabilities so BoardLens can combine them with its own static review.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

__all__ = [
    "JLCError",
    "JLCBridge",
    "find_executable",
    "select_pcb",
    "normalize_drc",
]

Runner = Callable[[list[str], float], Any]

_PROJECT_INFO_CODE = """
await eda.dmt_Project.waitForReady();
const info = await eda.dmt_Project.getCurrentProjectInfo();
return info;
"""

_DRC_CODE = """
const pcb = __CLI__.args.pcb;
const tabId = await eda.dmt_EditorControl.openDocument(pcb);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);
const r = await eda.pcb_Drc.checkDetailed({});
return { tabId, r };
"""


class JLCError(RuntimeError):
    """Raised when the LCEDA CLI cannot be found or a call fails."""


def find_executable(explicit: str | None = None) -> str:
    """Locate the LCEDA Pro executable.

    Order: explicit argument, ``BOARDLENS_LCEDA_EXE``, PATH, then the common
    Windows install location.  The last fallback is intentionally explicit so
    a missing executable produces a useful error instead of a random failure.
    """

    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get("BOARDLENS_LCEDA_EXE")
    if env:
        candidates.append(env)
    for name in ("lceda-pro.exe", "lceda-pro", "easyeda-pro.exe", "easyeda-pro"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    candidates.append(r"D:\管理\lceda-pro\lceda-pro.exe")

    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path)
    raise JLCError(
        "未找到嘉立创EDA专业版 CLI（lceda-pro）。请安装专业版，"
        "或设置环境变量 BOARDLENS_LCEDA_EXE 指向 lceda-pro.exe。"
    )


def _payload(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise JLCError("嘉立创EDA CLI 没有返回内容。")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise JLCError(f"无法解析嘉立创EDA CLI 输出：{text[:300]}")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise JLCError(f"无法解析嘉立创EDA CLI 输出：{text[:300]}") from exc
    if not isinstance(data, dict):
        raise JLCError("嘉立创EDA CLI 返回了非对象 JSON。")
    return data


def _error_message(data: dict[str, Any]) -> str:
    err = data.get("error")
    if isinstance(err, dict):
        return str(err.get("message") or err.get("code") or err)
    if err:
        return str(err)
    return "未知错误"


def _project_path(project: str | Path) -> Path:
    path = Path(project).expanduser().resolve()
    if path.is_dir():
        candidates = sorted(path.glob("*.eprj3"))
        if not candidates:
            raise JLCError(f"工程目录中没有 .eprj3 索引：{path}")
        return candidates[0]
    if not path.is_file():
        raise JLCError(f"工程不存在：{path}")
    return path


def _copy_for_review(project_path: Path) -> tuple[tempfile.TemporaryDirectory, Path]:
    """Copy the project so the editor cannot write to the user's original."""

    root = project_path.parent
    temp = tempfile.TemporaryDirectory(prefix="boardlens-jlc-")
    target = Path(temp.name) / "project"
    try:
        shutil.copytree(root, target)
    except OSError:
        temp.cleanup()
        raise
    return temp, target / project_path.name


def select_pcb(info: dict[str, Any], name: str | None = None) -> dict[str, Any]:
    """Pick a PCB from ``getCurrentProjectInfo`` output."""

    boards = info.get("data") or []
    for board in boards:
        pcb = board.get("pcb") if isinstance(board, dict) else None
        if not isinstance(pcb, dict):
            continue
        if name and name not in {pcb.get("name"), pcb.get("uuid")}:
            continue
        return {
            "uuid": pcb.get("uuid"),
            "name": pcb.get("name") or "PCB",
            "board": board.get("name") or "",
        }
    if name:
        raise JLCError(f"工程里找不到 PCB：{name}")
    raise JLCError("工程里没有 PCB 文档。")


def normalize_drc(result: dict[str, Any], limit: int = 200) -> dict[str, Any]:
    """Turn the raw ``checkDetailed`` result into a small, UI-friendly dict."""

    raw = result.get("violations") or []
    violations: list[dict[str, Any]] = []
    for item in raw[:limit]:
        if not isinstance(item, dict):
            continue
        violations.append(
            {
                "rule": item.get("ruleName") or "",
                "type": item.get("errorType") or "",
                "layer": item.get("layerIds") or [],
                "x": (item.get("position") or {}).get("x"),
                "y": (item.get("position") or {}).get("y"),
                "obj": item.get("obj1") or "",
                "obj_type": item.get("obj1Type") or "",
                "explanation": item.get("explanation") or "",
            }
        )
    counts: dict[str, int] = {}
    for item in violations:
        key = item["type"] or item["rule"] or "Other"
        counts[key] = counts.get(key, 0) + 1
    return {
        "state": result.get("state") or "unknown",
        "total": int(result.get("totalCount") or len(raw)),
        "checked_at": result.get("checkedAt"),
        "counts": counts,
        "violations": violations,
        "truncated": len(raw) > limit,
    }


class JLCBridge:
    """Thin, testable wrapper around the LCEDA CLI."""

    def __init__(
        self,
        exe: str | None = None,
        timeout: float = 180.0,
        runner: Runner | None = None,
    ) -> None:
        self.exe = str(exe) if exe else find_executable()
        self.timeout = float(timeout)
        self._runner = runner

    # ------------------------------------------------------------------
    # low level
    def _run(self, args: list[str], timeout: float | None = None) -> Any:
        if self._runner is not None:
            return self._runner(args, float(timeout or self.timeout))

        try:
            proc = subprocess.run(
                [self.exe, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=float(timeout or self.timeout),
            )
        except FileNotFoundError as exc:
            raise JLCError(f"找不到嘉立创EDA CLI：{self.exe}") from exc
        except subprocess.TimeoutExpired as exc:
            raise JLCError(f"嘉立创EDA CLI 超时（{exc.timeout:.0f} 秒）。") from exc

        text = proc.stdout or proc.stderr
        data = _payload(text)
        if not data.get("ok"):
            raise JLCError(_error_message(data))
        return data.get("value")

    # ------------------------------------------------------------------
    # actions
    def doctor(self) -> dict[str, Any]:
        value = self._run(["doctor"])
        return value if isinstance(value, dict) else {"value": value}

    def mode(self) -> dict[str, Any]:
        value = self._run(["mode", "query"])
        return value if isinstance(value, dict) else {"value": value}

    def open(self, project: str | Path, headless: bool = True) -> str:
        path = _project_path(project)
        value = self._run(["open", "--path", str(path), "--headless", "true" if headless else "false"])
        if isinstance(value, dict):
            session = value.get("sessionId") or value.get("session")
        else:
            session = value
        if not session:
            raise JLCError("嘉立创EDA 没有返回 sessionId。")
        return str(session)

    def close(self, session: str) -> None:
        if not session:
            return
        try:
            self._run(["session", "close", "--session", session, "--destroy"])
        except JLCError:
            # Closing is best-effort; a lost session should not hide the DRC result.
            return

    def invoke(
        self,
        session: str,
        code: str,
        args: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        argv = [
            "invoke",
            "--session",
            session,
            "--code",
            code,
            "--timeout",
            str(int((timeout or self.timeout) * 1000)),
        ]
        if args:
            argv += ["--args", json.dumps(args, ensure_ascii=False)]
        return self._run(argv, timeout=timeout)

    def project_info(self, session: str) -> dict[str, Any]:
        # ``open`` returns before the project finishes loading, so poll briefly.
        last: Any = None
        for _ in range(10):
            last = self.invoke(session, _PROJECT_INFO_CODE)
            if isinstance(last, dict) and last.get("data"):
                return last
            time.sleep(0.6)
        raise JLCError(
            "无法读取工程信息：嘉立创EDA 尚未完成工程加载。"
            f"最后一次返回：{str(last)[:200]}"
        )

    def run_drc(self, project: str | Path, pcb: str | None = None) -> dict[str, Any]:
        """Copy the project, run official DRC on the copy, then clean up.

        The EDA editor may write view metadata (``.ecfg``) even when no design
        change is made, so the bridge never opens the user's original folder.
        """

        original = _project_path(project)
        temp, working = _copy_for_review(original)
        session: str | None = None
        try:
            session = self.open(working)
            info = self.project_info(session)
            target = select_pcb(info, pcb)
            value = self.invoke(
                session,
                _DRC_CODE,
                args={"pcb": target["uuid"]},
                timeout=max(self.timeout, 120.0),
            )
            if not isinstance(value, dict):
                raise JLCError("DRC 没有返回结果。")
            result = value.get("r") if isinstance(value.get("r"), dict) else value
            data = normalize_drc(result)
            data.update(
                {
                    "ok": True,
                    "pcb": target,
                    "project": str(original),
                    "session": session,
                }
            )
            return data
        finally:
            if session:
                self.close(session)
            temp.cleanup()

    def status(self) -> dict[str, Any]:
        out: dict[str, Any] = {"ok": True, "exe": self.exe}
        try:
            out["doctor"] = self.doctor()
            out["mode"] = self.mode()
        except JLCError as exc:
            out["ok"] = False
            out["error"] = str(exc)
        return out
