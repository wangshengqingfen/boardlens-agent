#!/usr/bin/env python3
"""一条命令跑完 BoardLens 演示。

用法（在仓库根目录）：
    python demo.py
    python demo.py --record          # 同时录屏到 out/screen-raw.mp4
    python demo.py --record --wait   # 每步按 Enter 继续，方便配音
    python demo.py --no-agent        # 不调用模型，只跑离线步骤

设计目标：演示时不需要记多条命令，也不用来回切换窗口。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
FIXTURE = ROOT / "tests" / "fixtures" / "example"
VARIANT = ROOT / "out" / "demo-v2"
REPORT = ROOT / "out" / "report.html"
DIFF = ROOT / "out" / "diff.md"
TRACE = ROOT / "out" / "agent-trace.jsonl"
VIDEO = ROOT / "out" / "screen-raw.mp4"
_ffmpeg = shutil.which("ffmpeg")
FFMPEG = Path(_ffmpeg) if _ffmpeg else Path(r"C:\ffmpeg\bin\ffmpeg.exe")

AGENT_QUESTION = (
    "对比旧版 tests/fixtures/example 和新版 out/demo-v2，"
    "调用 boardlens_diff，说明 R1 改值的影响；给出复现命令。"
)

MODEL_KEY_ENVS = (
    "BOARDLENS_API_KEY",
    "DASHSCOPE_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENAI_API_KEY",
)


def _has_model_key() -> bool:
    """Ollama 不需要 Key；其他兼容服务至少要有一个 Key。"""
    if os.environ.get("BOARDLENS_PROVIDER", "").strip().lower() == "ollama":
        return True
    return any(os.environ.get(name, "").strip() for name in MODEL_KEY_ENVS)


def _configure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _run(title: str, args: list[str], *, required: bool = True) -> int:
    print(f"\n=== {title} ===", flush=True)
    print("$ python -m boardlens " + " ".join(args), flush=True)
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    result = subprocess.run([PY, "-m", "boardlens", *args], cwd=ROOT, env=env)
    if required and result.returncode != 0:
        raise SystemExit(f"步骤失败，退出码 {result.returncode}：{title}")
    return result.returncode


def _ensure_variant() -> None:
    print("准备演示工程（复制官方样例并修改 R1 的值）...", flush=True)
    result = subprocess.run(
        [PY, str(ROOT / "examples" / "make_demo_variant.py")],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise SystemExit(f"生成演示工程失败：{result.stderr.strip()}")
    print(f"演示工程：{VARIANT.relative_to(ROOT)}", flush=True)


def _start_recording() -> subprocess.Popen[bytes] | None:
    if not FFMPEG.is_file():
        print(f"未找到 ffmpeg：{FFMPEG}，本次不录屏。", flush=True)
        return None
    VIDEO.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            str(FFMPEG),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "gdigrab",
            "-framerate",
            "30",
            "-i",
            "desktop",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(VIDEO),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    if proc.poll() is not None:
        print("ffmpeg 启动失败，本次不录屏。", flush=True)
        return None
    print(f"录屏中：{VIDEO.relative_to(ROOT)}（结束时自动停止）", flush=True)
    return proc


def _stop_recording(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    try:
        if proc.stdin:
            proc.stdin.write(b"q")
            proc.stdin.flush()
        proc.wait(timeout=15)
    except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    if VIDEO.is_file():
        size_mb = VIDEO.stat().st_size / 1024 / 1024
        print(f"录屏已保存：{VIDEO.relative_to(ROOT)}（{size_mb:.1f} MB）", flush=True)


def _pause(seconds: float, wait: bool = False) -> None:
    if wait:
        input("\n按 Enter 继续...")
    elif seconds > 0:
        time.sleep(seconds)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BoardLens 一键演示")
    parser.add_argument("--record", action="store_true", help="同时录屏到 out/screen-raw.mp4")
    parser.add_argument("--no-agent", action="store_true", help="不调用模型，只跑离线步骤")
    parser.add_argument("--wait", action="store_true", help="每步结束后按 Enter 再继续，方便配音")
    parser.add_argument("--pause", type=float, default=2.5, help="步骤间隔秒数，默认 2.5")
    parser.add_argument("--project", default="tests/fixtures/example", help="体检工程路径")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    args = build_parser().parse_args(argv)

    _ensure_variant()
    if args.record and os.name == "nt":
        os.system("cls")
    recorder = _start_recording() if args.record else None

    print("\nBoardLens Agent（板鉴智能体）一键演示", flush=True)
    print("=" * 44, flush=True)

    try:
        _run("1/4 快速体检", ["scan", args.project])
        _pause(args.pause, args.wait)

        _run(
            "2/4 生成 HTML 报告",
            ["review", args.project, "--format", "html", "--out", str(REPORT.relative_to(ROOT))],
        )
        _pause(args.pause, args.wait)

        _run(
            "3/4 改版影响对比",
            [
                "diff",
                args.project,
                str(VARIANT.relative_to(ROOT)),
                "--format",
                "md",
                "--out",
                str(DIFF.relative_to(ROOT)),
            ],
        )
        _pause(args.pause, args.wait)

        if args.no_agent:
            print("\n=== 4/4 Agent（已跳过） ===", flush=True)
            print("按 --no-agent 跳过模型调用。", flush=True)
        elif not _has_model_key():
            print("\n=== 4/4 Agent（未配置 Key，跳过） ===", flush=True)
            print("设置 BOARDLENS_API_KEY（或对应服务商的 Key）后，去掉 --no-agent 再运行。", flush=True)
        else:
            print("\n=== 4/4 Agent 改版分析 ===", flush=True)
            print('$ python -m boardlens agent "..." --project ... --trace out/agent-trace.jsonl', flush=True)
            _run(
                "Agent 调用 Qwen",
                [
                    "agent",
                    AGENT_QUESTION,
                    "--project",
                    args.project,
                    "--trace",
                    str(TRACE.relative_to(ROOT)),
                ],
                required=False,
            )

        print("\n完成。", flush=True)
        print(f"报告：{REPORT.relative_to(ROOT)}", flush=True)
        print(f"改版：{DIFF.relative_to(ROOT)}", flush=True)
        print(f"Agent trace：{TRACE.relative_to(ROOT)}", flush=True)
        if args.record:
            print(f"无声录屏：{VIDEO.relative_to(ROOT)}", flush=True)
        print("下一步：按 docs/voiceover.md 配音并合成。", flush=True)
        return 0
    finally:
        _stop_recording(recorder)


if __name__ == "__main__":
    raise SystemExit(main())
