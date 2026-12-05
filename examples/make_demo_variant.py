#!/usr/bin/env python3
"""生成一个用于演示“改版影响分析”的第二版工程。

用法（在仓库根目录）：
    python examples/make_demo_variant.py

它会把官方样例复制到 out/demo-v2，并把 R1 的值从空改成 10k。
不会修改 tests/fixtures/example。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "example"
TARGET = ROOT / "out" / "demo-v2"

sys.path.insert(0, str(ROOT))

try:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

from tests.helpers import read_records, set_attr  # noqa: E402


def find_r1_sch() -> tuple[Path, str]:
    for path in sorted((FIXTURE / "sch" / "Schematic1").glob("P*.esch2")):
        records = read_records(path)
        for outer, inner in records:
            if (
                outer.get("type") == "ATTR"
                and inner.get("key") == "Designator"
                and inner.get("value") == "R1"
            ):
                return path, str(inner.get("parentId"))
    raise SystemExit("没有在样例中找到 R1")


def main() -> int:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(FIXTURE, TARGET)
    sch_path, parent_id = find_r1_sch()
    relative = sch_path.relative_to(FIXTURE)
    set_attr(TARGET / relative, parent_id, "Value", "10k")
    print(f"已生成演示第二版：{TARGET}")
    print(f"变更：{relative} 中 R1 的 Value -> 10k")
    print("下一步：python -m boardlens diff tests/fixtures/example out/demo-v2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
