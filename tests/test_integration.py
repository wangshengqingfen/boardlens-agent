from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from boardlens.checks import review_project
from boardlens.cli import main
from boardlens.diff import diff_projects, render_json as render_diff_json, render_markdown as render_diff_markdown
from boardlens.mcp import handle_request
from boardlens.parser import load_project

from tests.helpers import clone_project, component_ids, mutate, set_attr

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "example"


def run_main(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class DiffTests(unittest.TestCase):
    def test_value_change_is_electrical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = clone_project(Path(tmp), "old")
            new_dir = clone_project(Path(tmp), "new")
            sch_id, _ = component_ids(new_dir, "R1")
            set_attr(new_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Value", "10k")
            old_project = load_project(old_dir)
            new_project = load_project(new_dir)
            review_project(old_project)
            review_project(new_project)
            result = diff_projects(old_project, new_project)
            value_changes = [c for c in result.changes if c.kind == "value_changed" and c.target == "R1"]
            self.assertEqual(len(value_changes), 1)
            self.assertEqual(value_changes[0].impact, "electrical")
            self.assertEqual(value_changes[0].new, "10k")
            self.assertIn("值变更", render_diff_markdown(result))
            data = json.loads(render_diff_json(result))
            self.assertEqual(data["summary"]["total"], len(result.changes))

    def test_designator_rename_shows_add_and_remove(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = clone_project(Path(tmp), "old")
            new_dir = clone_project(Path(tmp), "new")
            sch_id, pcb_id = component_ids(new_dir, "R1")
            set_attr(new_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Designator", "R7")
            set_attr(new_dir / "pcb" / "PCB1.epcb2", pcb_id, "Designator", "R7")
            result = diff_projects(load_project(old_dir), load_project(new_dir))
            kinds = {(c.kind, c.target) for c in result.changes}
            self.assertIn(("component_added", "R7"), kinds)
            self.assertIn(("component_removed", "R1"), kinds)

    def test_net_rename_keeps_pin_signature(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = clone_project(Path(tmp), "old")
            new_dir = clone_project(Path(tmp), "new")

            def rename_vcc(outer, inner):
                if outer.get("type") == "PAD_NET" and inner.get("padNet") == "VCC":
                    inner = dict(inner)
                    inner["padNet"] = "3V3"
                return outer, inner

            mutate(new_dir / "pcb" / "PCB1.epcb2", rename_vcc)
            result = diff_projects(load_project(old_dir), load_project(new_dir))
            renamed = [c for c in result.changes if c.kind == "net_renamed"]
            self.assertEqual(len(renamed), 1)
            self.assertEqual((renamed[0].old, renamed[0].new), ("VCC", "3V3"))

    def test_no_changes(self) -> None:
        old_project = load_project(FIXTURE)
        new_project = load_project(FIXTURE)
        result = diff_projects(old_project, new_project)
        self.assertFalse(result.has_changes)
        self.assertIn("未发现差异", render_diff_markdown(result))


class McpTests(unittest.TestCase):
    def test_initialize_and_list_tools(self) -> None:
        response = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(response["result"]["serverInfo"]["name"], "boardlens")
        listing = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {tool["name"] for tool in listing["result"]["tools"]}
        self.assertEqual(names, {"boardlens_scan", "boardlens_review", "boardlens_diff"})

    def test_scan_tool(self) -> None:
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "boardlens_scan", "arguments": {"project": str(FIXTURE)}},
            }
        )
        text = response["result"]["content"][0]["text"]
        self.assertFalse(response["result"]["isError"])
        self.assertIn("图页 3 | PCB 1 | 元件 12", text)

    def test_json_review_tool(self) -> None:
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "boardlens_review", "arguments": {"project": str(FIXTURE), "format": "json"}},
            }
        )
        data = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(data["counts"]["parts"], 12)

    def test_unknown_tool_is_an_error(self) -> None:
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "nope", "arguments": {}},
            }
        )
        self.assertIn("error", response)

    def test_stdio_server_process(self) -> None:
        request = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
            ]
        ) + "\n"
        process = subprocess.run(
            [sys.executable, "-m", "boardlens", "mcp"],
            input=request,
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=ROOT,
            timeout=30,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        lines = [line for line in process.stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["result"]["serverInfo"]["name"], "boardlens")


class CliTests(unittest.TestCase):
    def test_scan_json(self) -> None:
        code, out, err = run_main(["scan", str(FIXTURE), "--json"])
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["counts"]["parts"], 12)

    def test_review_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "report.json"
            code, out, err = run_main(["review", str(FIXTURE), "--format", "json", "--out", str(out_path)])
            self.assertEqual(code, 0, err)
            self.assertTrue(out_path.exists())
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["counts"]["errors"], 0)
            self.assertIn("已写入", out)

    def test_review_fail_on_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            _, pcb_id = component_ids(project_dir, "R1")
            set_attr(project_dir / "pcb" / "PCB1.epcb2", pcb_id, "Footprint", None)
            code, out, err = run_main(
                ["review", str(project_dir), "--format", "json", "--out", str(Path(tmp) / "r.json"), "--fail-on", "warning"]
            )
            self.assertEqual(code, 2, err)
            self.assertIn("BOM004", out)

    def test_diff_fail_on_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = clone_project(Path(tmp), "old")
            new_dir = clone_project(Path(tmp), "new")
            sch_id, _ = component_ids(new_dir, "R1")
            set_attr(new_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Value", "10k")
            code, out, err = run_main(["diff", str(old_dir), str(new_dir), "--fail-on-change"])
            self.assertEqual(code, 2, err)
            self.assertIn("改版影响分析", out)

    def test_missing_project_returns_one(self) -> None:
        code, out, err = run_main(["review", "D:\\definitely-not-here"])
        self.assertEqual(code, 1)
        self.assertIn("错误", err)


if __name__ == "__main__":
    unittest.main()
