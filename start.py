#!/usr/bin/env python3
"""BoardLens 一键配置与启动。

双击 start.cmd，或在仓库根目录运行：
    python start.py

常用：
    python start.py --check      # 只检查环境与离线功能，不调用模型
    python start.py --record     # 配置后直接录演示视频（每步按 Enter）
    python start.py --no-agent   # 只跑离线功能
"""

from __future__ import annotations

import argparse
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
MIN_PYTHON = (3, 10)
FFMPEG_FALLBACK = Path(r"C:\ffmpeg\bin\ffmpeg.exe")


def _configure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _ok(message: str) -> None:
    print(f"  [OK] {message}", flush=True)


def _warn(message: str) -> None:
    print(f"  [!!] {message}", flush=True)


def _ffmpeg_path() -> Path | None:
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    if FFMPEG_FALLBACK.is_file():
        return FFMPEG_FALLBACK
    return None


def _has_key() -> bool:
    return bool(os.environ.get("DASHSCOPE_API_KEY"))


def _prompt_key() -> bool:
    print("\n未检测到 DASHSCOPE_API_KEY。", flush=True)
    print("请粘贴阿里云百炼 API Key（输入不显示；直接回车跳过）：", flush=True)
    try:
        key = getpass.getpass("API Key: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n已跳过。", flush=True)
        return False
    if not key:
        print("已跳过；Agent 步骤会自动禁用，scan/review/diff 仍可用。", flush=True)
        return False

    os.environ["DASHSCOPE_API_KEY"] = key
    os.environ.setdefault("BOARDLENS_MODEL", "qwen-plus")
    _ok("本次会话 Key 已设置（不会写入仓库）")

    if os.name == "nt":
        answer = input("保存到当前 Windows 用户环境变量，之后不用每次输入？[Y/n] ").strip().lower()
        if answer in ("", "y", "yes"):
            result = subprocess.run(
                ["setx", "DASHSCOPE_API_KEY", key],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                _ok("已保存到用户环境变量；新开的终端会自动读取")
            else:
                _warn("保存失败；本次仍可使用，下次需重新输入")
    return True


def _run(args: list[str], *, title: str = "") -> int:
    if title:
        print(f"\n--- {title} ---", flush=True)
    return subprocess.run([PY, "-m", "boardlens", *args], cwd=ROOT).returncode


def _check_files() -> bool:
    required = [
        ROOT / "boardlens",
        ROOT / "tests" / "fixtures" / "example",
        ROOT / "demo.py",
        ROOT / "examples" / "make_demo_variant.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.exists()]
    if missing:
        _warn("缺少文件/目录：" + "、".join(missing))
        return False
    _ok("项目文件完整")
    return True


def _check() -> int:
    print("BoardLens 环境与功能检查", flush=True)
    print("=" * 36, flush=True)

    if sys.version_info < MIN_PYTHON:
        _warn(f"Python 版本过低：{sys.version.split()[0]}，需要 3.10+")
        return 1
    _ok(f"Python {sys.version.split()[0]}")

    if not _check_files():
        return 1

    ffmpeg = _ffmpeg_path()
    if ffmpeg:
        _ok(f"ffmpeg：{ffmpeg}")
    else:
        _warn("未找到 ffmpeg；scan/review/diff/agent 仍可用，只是不能自动录屏")

    if _has_key():
        _ok("DASHSCOPE_API_KEY 已设置（Agent 可用）")
    else:
        _warn("DASHSCOPE_API_KEY 未设置；Agent 会跳过，离线功能不受影响")

    version = subprocess.run(
        [PY, "-m", "boardlens", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if version.returncode != 0:
        _warn(version.stderr.strip() or "无法运行 boardlens")
        return 1
    _ok(version.stdout.strip())

    print("\n运行离线功能检查...", flush=True)
    if _run(["scan", "tests/fixtures/example"], title="scan") != 0:
        return 1
    if (
        _run(
            ["review", "tests/fixtures/example", "--format", "html", "--out", "out/check-report.html"],
            title="review",
        )
        != 0
    ):
        return 1

    variant = subprocess.run(
        [PY, "examples/make_demo_variant.py"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if variant.returncode != 0:
        _warn("生成演示工程失败：" + variant.stderr.strip())
        return 1
    if _run(["diff", "tests/fixtures/example", "out/demo-v2"], title="diff") != 0:
        return 1

    print("\n检查完成。", flush=True)
    if _has_key():
        print("Agent 未在 check 中自动调用（会消耗 token）；直接运行 python start.py 即可验证。", flush=True)
    else:
        print("设置 Key 后运行 python start.py，Agent 步骤会自动启用。", flush=True)
    return 0


def _run_demo(record: bool, no_agent: bool, wait: bool, pause: float) -> int:
    demo_args = ["demo.py"]
    if record:
        demo_args.append("--record")
    if no_agent or not _has_key():
        demo_args.append("--no-agent")
    if wait or record:
        demo_args.append("--wait")
    else:
        demo_args.extend(["--pause", str(pause)])
    return subprocess.run([PY, *demo_args], cwd=ROOT).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BoardLens 一键配置与启动")
    parser.add_argument("--check", action="store_true", help="只检查环境与离线功能")
    parser.add_argument("--record", action="store_true", help="录演示视频（每步按 Enter）")
    parser.add_argument("--no-agent", action="store_true", help="不调用 Qwen")
    parser.add_argument("--wait", action="store_true", help="每步按 Enter 再继续")
    parser.add_argument("--pause", type=float, default=2.5, help="不等待时每步间隔秒数")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    args = build_parser().parse_args(argv)

    if args.check:
        return _check()

    print("BoardLens Agent（板鉴智能体）一键启动", flush=True)
    print("=" * 40, flush=True)

    if not args.no_agent and not _has_key():
        _prompt_key()

    if args.record and not _ffmpeg_path():
        _warn("未找到 ffmpeg，本次不录屏；先安装 ffmpeg 再运行 --record")
        args.record = False

    if args.no_agent:
        print("已选择离线模式：scan / review / diff 可用，Agent 跳过。", flush=True)
    elif not _has_key():
        print("未配置 Key：本次自动跳过 Agent，离线功能完整可用。", flush=True)
    else:
        print("Key 已就绪：将运行完整功能（含 Agent）。", flush=True)

    return _run_demo(args.record, args.no_agent, args.wait, args.pause)


if __name__ == "__main__":
    raise SystemExit(main())
