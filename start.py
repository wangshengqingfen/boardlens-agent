#!/usr/bin/env python3
"""BoardLens 一键配置与启动。

双击 run.cmd，或在仓库根目录运行：
    python start.py              # 默认打开本地 Web 界面 BoardLens Studio

常用：
    python start.py --check      # 只检查环境与离线功能，不调用模型
    python start.py --demo       # 运行命令行演示
    python start.py --record     # 命令行演示并录屏（每步按 Enter）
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

PROVIDER_LABELS = {
    "qwen": "阿里云百炼 Qwen",
    "deepseek": "DeepSeek",
    "openai": "OpenAI",
    "ollama": "本地 Ollama（不需要 Key）",
    "custom": "其他 OpenAI 兼容服务",
}
PROVIDER_KEY_ENVS = {
    "qwen": "DASHSCOPE_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai": "OPENAI_API_KEY",
    "ollama": "",
    "custom": "BOARDLENS_API_KEY",
}
PROVIDER_KEY_URLS = {
    "qwen": "https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "openai": "https://platform.openai.com/api-keys",
    "ollama": "https://ollama.com/",
    "custom": "",
}


def _detect_provider() -> str:
    explicit = os.environ.get("BOARDLENS_PROVIDER", "").strip().lower()
    if explicit in PROVIDER_LABELS:
        return explicit
    if os.environ.get("DEEPSEEK_API_KEY", "").strip():
        return "deepseek"
    if os.environ.get("DASHSCOPE_API_KEY", "").strip():
        return "qwen"
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return "openai"
    return "deepseek"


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


def _has_key(provider: str) -> bool:
    if provider == "ollama":
        return True
    if provider == "custom" and not os.environ.get("BOARDLENS_BASE_URL", "").strip():
        return False
    key_env = PROVIDER_KEY_ENVS.get(provider, "")
    if os.environ.get("BOARDLENS_API_KEY", "").strip():
        return True
    return bool(key_env and os.environ.get(key_env, "").strip())


def _choose_provider(default: str) -> str:
    """没有 Key 时让用户选一次服务商，避免默认被理解成只能用百炼。"""
    order = ["qwen", "deepseek", "openai", "ollama", "custom"]
    print("\n选择模型服务商（只影响 Agent 步骤，离线功能不受影响）：", flush=True)
    for index, name in enumerate(order, start=1):
        mark = "（默认）" if name == default else ""
        print(f"  {index}. {PROVIDER_LABELS[name]}{mark}", flush=True)
    try:
        raw = input(f"输入序号，直接回车用 {default}：").strip()
    except (EOFError, KeyboardInterrupt):
        return default
    if not raw:
        return default
    try:
        index = int(raw)
    except ValueError:
        print("输入不是序号，使用默认服务商。", flush=True)
        return default
    if 1 <= index <= len(order):
        return order[index - 1]
    print("序号超出范围，使用默认服务商。", flush=True)
    return default


def _prompt_key(provider: str) -> bool:
    label = PROVIDER_LABELS.get(provider, provider)
    if provider == "ollama":
        os.environ["BOARDLENS_PROVIDER"] = "ollama"
        _ok("使用本地 Ollama，不需要 API Key；请确认 ollama 服务已启动")
        return True

    if provider == "custom":
        base_url = input("OpenAI 兼容接口地址（例如 https://api.deepseek.com/v1）：").strip()
        if not base_url:
            print("已跳过；Agent 步骤会自动禁用，scan/review/diff 仍可用。", flush=True)
            return False
        model = input("模型名（例如 deepseek-flash）：").strip() or "deepseek-flash"
        os.environ["BOARDLENS_BASE_URL"] = base_url.rstrip("/")
        os.environ["BOARDLENS_MODEL"] = model

    key_url = PROVIDER_KEY_URLS.get(provider, "")
    print(f"\n未检测到 {label} 的 API Key。", flush=True)
    if key_url:
        print(f"Key 页面：{key_url}", flush=True)
    print("请粘贴 API Key（输入不显示；直接回车跳过）：", flush=True)
    try:
        key = getpass.getpass("API Key: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n已跳过。", flush=True)
        return False
    if not key:
        print("已跳过；Agent 步骤会自动禁用，scan/review/diff 仍可用。", flush=True)
        return False

    os.environ["BOARDLENS_PROVIDER"] = provider
    os.environ["BOARDLENS_API_KEY"] = key
    default_model = {
        "qwen": "qwen-plus",
        "deepseek": "deepseek-flash",
        "openai": "gpt-4o-mini",
    }.get(provider, "gpt-4o-mini")
    os.environ.setdefault("BOARDLENS_MODEL", default_model)
    _ok(f"本次会话 {label} Key 已设置（不会写入仓库）")

    if os.name == "nt":
        answer = input("保存到当前 Windows 用户环境变量，之后不用每次输入？[Y/n] ").strip().lower()
        if answer in ("", "y", "yes"):
            values = [("BOARDLENS_PROVIDER", provider), ("BOARDLENS_API_KEY", key)]
            if provider == "custom":
                values.extend(
                    [
                        ("BOARDLENS_BASE_URL", os.environ["BOARDLENS_BASE_URL"]),
                        ("BOARDLENS_MODEL", os.environ["BOARDLENS_MODEL"]),
                    ]
                )
            failed = False
            for name, value in values:
                result = subprocess.run(
                    ["setx", name, value],
                    capture_output=True,
                    text=True,
                )
                if result.returncode != 0:
                    failed = True
            if failed:
                _warn("部分环境变量保存失败；本次仍可使用，下次需重新输入")
            else:
                _ok("已保存到用户环境变量；新开的终端会自动读取")
    return True


def _run(args: list[str], *, title: str = "") -> int:
    if title:
        print(f"\n--- {title} ---", flush=True)
    return subprocess.run([PY, "-m", "boardlens", *args], cwd=ROOT).returncode


def _check_files() -> bool:
    required = [
        ROOT / "boardlens",
        ROOT / "boardlens" / "studio.py",
        ROOT / "boardlens" / "workflows.py",
        ROOT / "boardlens" / "studio_assets" / "index.html",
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


def _check(provider: str) -> int:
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

    if _has_key(provider):
        _ok(f"{PROVIDER_LABELS.get(provider, provider)} 已配置（Agent 可用）")
    else:
        _warn(f"{PROVIDER_LABELS.get(provider, provider)} 未配置 Key；Agent 会跳过，离线功能不受影响")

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
    if _has_key(provider):
        print("Agent 未在 check 中自动调用（会消耗 token）；直接运行 python start.py 即可验证。", flush=True)
    else:
        print("设置 Key 后运行 python start.py，会打开 Studio，Agent 页可直接使用。", flush=True)
    return 0


def _run_demo(record: bool, no_agent: bool, wait: bool, pause: float, provider: str) -> int:
    demo_args = ["demo.py"]
    if record:
        demo_args.append("--record")
    if no_agent or not _has_key(provider):
        demo_args.append("--no-agent")
    if wait or record:
        demo_args.append("--wait")
    else:
        demo_args.extend(["--pause", str(pause)])
    return subprocess.run([PY, *demo_args], cwd=ROOT).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BoardLens 一键配置与启动")
    parser.add_argument("--check", action="store_true", help="只检查环境与离线功能")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ui", action="store_true", help="打开本地 Web 界面（默认）")
    mode.add_argument("--demo", action="store_true", help="运行命令行演示")
    parser.add_argument("--record", action="store_true", help="命令行演示并录屏（每步按 Enter）")
    parser.add_argument("--project", default="tests/fixtures/example", help="Web 界面默认工程")
    parser.add_argument("--no-agent", action="store_true", help="不调用模型")
    parser.add_argument(
        "--provider",
        choices=list(PROVIDER_LABELS),
        help="模型服务商；默认按环境变量识别，识别不到用 deepseek",
    )
    parser.add_argument("--wait", action="store_true", help="每步按 Enter 再继续")
    parser.add_argument("--pause", type=float, default=2.5, help="不等待时每步间隔秒数")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdout()
    args = build_parser().parse_args(argv)
    requested_provider = args.provider or os.environ.get("BOARDLENS_PROVIDER", "").strip().lower()
    provider = args.provider or _detect_provider()
    os.environ["BOARDLENS_PROVIDER"] = provider

    if args.check:
        return _check(provider)

    ui_mode = not args.demo and not args.record
    print(f"BoardLens Agent（板鉴智能体）一键启动 · {PROVIDER_LABELS.get(provider, provider)}", flush=True)
    print("=" * 48, flush=True)

    if not ui_mode and not args.no_agent and not _has_key(provider):
        if not requested_provider:
            provider = _choose_provider(provider)
            os.environ["BOARDLENS_PROVIDER"] = provider
        _prompt_key(provider)

    if args.record and not _ffmpeg_path():
        _warn("未找到 ffmpeg，本次不录屏；先安装 ffmpeg 再运行 --record")
        args.record = False

    if ui_mode:
        if not _has_key(provider):
            print("未配置 Key：Web 界面仍可体检/报告/对比；Agent 页可临时填入 Key。", flush=True)
        else:
            print("Key 已就绪：Web 界面可直接运行完整功能（含 Agent）。", flush=True)
        print(f"正在打开 BoardLens Studio，默认工程：{args.project}", flush=True)
        return subprocess.run(
            [PY, "-m", "boardlens", "ui", "--project", args.project, "--provider", provider],
            cwd=ROOT,
        ).returncode

    if args.no_agent:
        print("已选择离线模式：scan / review / diff 可用，Agent 跳过。", flush=True)
    elif not _has_key(provider):
        print("未配置 Key：本次自动跳过 Agent，离线功能完整可用。", flush=True)
    else:
        print("Key 已就绪：将运行完整功能（含 Agent）。", flush=True)

    return _run_demo(args.record, args.no_agent, args.wait, args.pause, provider)


if __name__ == "__main__":
    raise SystemExit(main())
