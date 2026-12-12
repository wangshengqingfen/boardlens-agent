from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from boardlens.checks import review_project
from boardlens.parser import classify_sch_component, load_project, split_record
from boardlens.report import render_html, render_json, render_markdown, summary_text

from tests.helpers import (
    FIXTURE,
    clone_component,
    clone_project,
    component_ids,
    drop_records,
    id_list,
    mutate,
    rules,
    set_attr,
)


class ParserTests(unittest.TestCase):
    def test_split_record_with_empty_inner(self) -> None:
        outer, inner = split_record('{"type":"ATTR","ticket":34,"id":"e536"}|||')
        self.assertEqual(outer["type"], "ATTR")
        self.assertEqual(inner, {})

    def test_sheet_symbol_is_title_block(self) -> None:
        self.assertEqual(classify_sch_component("", "Sheet-Symbol_A4", "", {}), "title")
        self.assertEqual(classify_sch_component("", "Drawing-Symbol_A4", "", {}), "title")

    def test_official_sample_counts(self) -> None:
        project = load_project(FIXTURE)
        self.assertEqual(project.name, "eprj3-example")
        self.assertEqual(len(project.pages), 3)
        self.assertEqual(len(project.pcbs), 1)
        self.assertEqual(len(project.parts), 12)
        self.assertEqual(len(project.bom), 3)
        self.assertEqual(len(project.nets), 2)
        self.assertEqual(len(project.nets["VCC"]), 12)
        self.assertEqual(len(project.nets["GND"]), 12)
        self.assertEqual(project.meta["pad_net_count"], 24)
        self.assertEqual(project.warnings, [])
        self.assertEqual([line.designators for line in project.bom], [["C1", "C2", "C3"], ["L1", "L2", "L3"], ["R1", "R2", "R3", "R4", "R5", "R6"]])

    def test_load_by_index_file(self) -> None:
        index = FIXTURE / "eprj3-example.eprj3"
        project = load_project(index)
        self.assertEqual(len(project.parts), 12)
        self.assertEqual(project.root, FIXTURE)

    def test_schematic_components_get_footprint_from_pcb(self) -> None:
        project = load_project(FIXTURE)
        r1 = next(comp for comp in project.parts if comp.designator == "R1")
        self.assertEqual(r1.source, "both")
        self.assertEqual(r1.footprint, "R0201")
        self.assertEqual(r1.expected_pads, ["2", "1"])
        self.assertEqual(r1.pins, {"2": "VCC", "1": "GND"})
        self.assertEqual(r1.unconnected_pads, [])

    def test_simulation_folders_are_ignored(self) -> None:
        project = load_project(FIXTURE)
        titles = {page.title for page in project.pages}
        self.assertEqual(titles, {"P1", "P2", "P3"})


class CheckTests(unittest.TestCase):
    def test_clean_sample_has_no_issues(self) -> None:
        project = load_project(FIXTURE)
        issues = review_project(project)
        self.assertEqual(issues, [])
        self.assertEqual(project.counts, {"errors": 0, "warnings": 0, "infos": 0})
        self.assertIn("未发现阻断性问题", project.verdict)

    def test_bom001_missing_designator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            sch_id, _ = component_ids(project_dir, "R1")
            set_attr(project_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Designator", "")
            self.assertIn("BOM001", rules(project_dir))

    def test_bom002_duplicate_designator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            sch_id, _ = component_ids(project_dir, "R1")
            clone_component(project_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "test-dup-r1")
            project = load_project(project_dir)
            review_project(project)
            self.assertEqual(project.meta["duplicates"], ["R1"])
            self.assertIn("BOM002", {issue.rule for issue in project.issues})

    def test_bom004_missing_footprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            _, pcb_id = component_ids(project_dir, "R1")
            set_attr(project_dir / "pcb" / "PCB1.epcb2", pcb_id, "Footprint", None)
            project = load_project(project_dir)
            review_project(project)
            r1 = next(comp for comp in project.parts if comp.designator == "R1")
            self.assertEqual(r1.footprint, "")
            self.assertIn("BOM004", {issue.rule for issue in project.issues})

    def test_bom005_schematic_only_component(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            _, pcb_id = component_ids(project_dir, "R1")
            drop_records(
                project_dir / "pcb" / "PCB1.epcb2",
                lambda outer, inner: outer.get("type") == "COMPONENT" and outer.get("id") == pcb_id,
            )
            project = load_project(project_dir)
            review_project(project)
            r1 = next(comp for comp in project.parts if comp.designator == "R1")
            self.assertEqual(r1.source, "sch")
            self.assertIn("BOM005", {issue.rule for issue in project.issues})

    def test_net001_unconnected_pad(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            _, pcb_id = component_ids(project_dir, "R1")

            def is_r1_pad1(outer, inner):
                if outer.get("type") != "PAD_NET":
                    return False
                parts = id_list(outer.get("id"))
                return len(parts) >= 3 and parts[1] == pcb_id and parts[2] == "1"

            drop_records(project_dir / "pcb" / "PCB1.epcb2", is_r1_pad1)
            project = load_project(project_dir)
            review_project(project)
            r1 = next(comp for comp in project.parts if comp.designator == "R1")
            self.assertEqual(r1.unconnected_pads, ["1"])
            self.assertIn("NET001", {issue.rule for issue in project.issues})

    def test_net002_single_pad_net(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            pcb = project_dir / "pcb" / "PCB1.epcb2"
            changed = False

            def rename_first(outer, inner):
                nonlocal changed
                if not changed and outer.get("type") == "PAD_NET" and inner.get("padNet") == "VCC":
                    inner = dict(inner)
                    inner["padNet"] = "SIG_SINGLE"
                    changed = True
                return outer, inner

            mutate(pcb, rename_first)
            project = load_project(project_dir)
            review_project(project)
            self.assertEqual(len(project.nets["SIG_SINGLE"]), 1)
            self.assertIn("NET002", {issue.rule for issue in project.issues})

    def test_net003_case_duplicate_net_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = clone_project(Path(tmp))
            pcb = project_dir / "pcb" / "PCB1.epcb2"
            changed = False

            def lower_one(outer, inner):
                nonlocal changed
                if not changed and outer.get("type") == "PAD_NET" and inner.get("padNet") == "VCC":
                    inner = dict(inner)
                    inner["padNet"] = "vcc"
                    changed = True
                return outer, inner

            mutate(pcb, lower_one)
            project = load_project(project_dir)
            review_project(project)
            self.assertIn("net003", {issue.rule.lower() for issue in project.issues})

    def test_prj001_missing_pages_and_pcb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = Path(tmp) / "empty"
            project_dir.mkdir()
            (project_dir / "empty.eprj3").write_text(
                json.dumps({"name": "empty", "profile": {}}, ensure_ascii=False),
                encoding="utf-8",
            )
            project = load_project(project_dir)
            review_project(project)
            rules_found = [issue.rule for issue in project.issues]
            self.assertEqual(rules_found.count("PRJ001"), 2)


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = load_project(FIXTURE)
        review_project(self.project)

    def test_markdown_report(self) -> None:
        text = render_markdown(self.project, generated_at="2026-01-01 00:00:00")
        self.assertIn("# BoardLens 工程体检报告", text)
        self.assertIn("未发现问题", text)
        self.assertIn("R1, R2, R3, R4, R5, R6", text)

    def test_html_report(self) -> None:
        text = render_html(self.project, generated_at="2026-01-01 00:00:00")
        self.assertTrue(text.startswith("<!doctype html>"))
        self.assertIn("BoardLens 工程体检报告", text)
        self.assertIn("未发现问题", text)

    def test_json_report(self) -> None:
        data = json.loads(render_json(self.project))
        self.assertEqual(data["counts"]["pages"], 3)
        self.assertEqual(data["counts"]["pcbs"], 1)
        self.assertEqual(data["counts"]["parts"], 12)
        self.assertEqual(data["counts"]["bom_lines"], 3)
        self.assertEqual(data["counts"]["errors"], 0)
        self.assertEqual(len(data["bom"]), 3)
        self.assertEqual(len(data["components"]), 21)  # 12 真实件 + 6 电源 + 3 图框

    def test_summary_text(self) -> None:
        text = summary_text(self.project)
        self.assertIn("图页 3 | PCB 1 | 元件 12", text)
        self.assertIn("0 错误 / 0 警告 / 0 提示", text)


if __name__ == "__main__":
    unittest.main()
