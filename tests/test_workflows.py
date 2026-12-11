from __future__ import annotations

import unittest

from boardlens.agent import TOOL_SPECS, ToolBox
from boardlens.workflows import WORKFLOWS, get_workflow, list_workflows


class WorkflowTests(unittest.TestCase):
    def test_has_five_distinct_workflows(self) -> None:
        self.assertEqual(set(WORKFLOWS), {"triage", "diff", "bom", "net", "rules"})
        ids = [workflow["id"] for workflow in list_workflows()]
        self.assertEqual(len(ids), len(set(ids)))
        for workflow in list_workflows():
            self.assertTrue(workflow["name"])
            self.assertTrue(workflow["agent"])
            self.assertTrue(workflow["tools"])
            self.assertNotIn("prompt", workflow)

    def test_get_workflow_is_case_insensitive(self) -> None:
        self.assertEqual(get_workflow(" DIFF ").id, "diff")
        self.assertIsNone(get_workflow("missing"))
        self.assertIsNone(get_workflow(""))

    def test_tool_specs_are_filtered_to_the_whitelist(self) -> None:
        workflow = WORKFLOWS["diff"]
        names = {spec["function"]["name"] for spec in workflow.tool_specs}
        self.assertEqual(names, set(workflow.tools))
        self.assertIn("boardlens_diff", names)
        self.assertNotIn("boardlens_review", names)

        all_names = {spec["function"]["name"] for spec in TOOL_SPECS}
        self.assertTrue(names.issubset(all_names))

    def test_system_prompt_names_the_subagent(self) -> None:
        workflow = WORKFLOWS["bom"]
        self.assertIn("BOM 审核子智能体", workflow.system_prompt)
        self.assertIn("BOM001-005", workflow.system_prompt)

    def test_toolbox_rejects_tools_outside_the_whitelist(self) -> None:
        toolbox = ToolBox(allowed_tools=("boardlens_scan", "boardlens_rules"))
        result = toolbox.call("boardlens_diff", {})
        self.assertFalse(result["ok"])
        self.assertIn("不允许", result["error"])
        self.assertTrue(toolbox.call("boardlens_rules", {})["ok"])

    def test_diff_workflow_requires_both_paths(self) -> None:
        workflow = WORKFLOWS["diff"]
        self.assertTrue(workflow.needs_diff)
        self.assertFalse(WORKFLOWS["triage"].needs_diff)


if __name__ == "__main__":
    unittest.main()
