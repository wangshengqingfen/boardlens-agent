from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from boardlens.studio import create_server

from tests.helpers import clone_project, component_ids, set_attr

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "example"


class StudioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server(project=str(FIXTURE), port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, path: str, payload: dict | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        if payload is None:
            req = urllib.request.Request(url)
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read())
            finally:
                exc.close()

    def get_text(self, path: str) -> str:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as response:
            return response.read().decode("utf-8")

    def test_state_and_static(self) -> None:
        status, data = self.request("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(data["version"], "0.4.0")
        self.assertIn("deepseek", {p["name"] for p in data["providers"]})
        self.assertTrue(data["default_project"].endswith("example"))

        html = self.get_text("/")
        self.assertIn("BoardLens Studio", html)
        self.assertIn("概览", html)
        self.assertIn("--bg", self.get_text("/static/style.css"))

    def test_scan_returns_counts(self) -> None:
        status, data = self.request("/api/scan", {"project": str(FIXTURE)})
        self.assertEqual(status, 200)
        counts = data["project"]["counts"]
        self.assertEqual(counts["pages"], 3)
        self.assertEqual(counts["pcbs"], 1)
        self.assertEqual(counts["parts"], 12)
        self.assertEqual(counts["nets"], 2)
        self.assertEqual(data["project"]["parts"][0]["source"], "both")

    def test_review_html(self) -> None:
        status, data = self.request("/api/review", {"project": str(FIXTURE), "format": "html"})
        self.assertEqual(status, 200)
        self.assertEqual(data["format"], "html")
        self.assertIn("<!doctype html>", data["content"].lower())
        self.assertIn("未发现阻断性问题", data["content"])

    def test_diff_uses_project_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            new_dir = clone_project(Path(tmp), "new")
            sch_id, _ = component_ids(new_dir, "R1")
            set_attr(new_dir / "sch" / "Schematic1" / "P1.esch2", sch_id, "Value", "10k")
            status, data = self.request("/api/diff", {"old": str(FIXTURE), "new": str(new_dir)})
            self.assertEqual(status, 200)
            changes = data["diff"]["data"]["changes"]
            self.assertTrue(any(c["target"] == "R1" and c["kind"] == "value_changed" for c in changes))
            self.assertEqual(data["diff"]["data"]["summary"]["total"], len(changes))

    def test_invalid_project_returns_json_error(self) -> None:
        status, data = self.request("/api/scan", {"project": str(FIXTURE / "missing")})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        self.assertTrue(data["error"])

    def test_agent_without_key_is_actionable(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            status, data = self.request(
                "/api/agent",
                {"project": str(FIXTURE), "question": "体检", "provider": "deepseek"},
            )
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        self.assertIn("DeepSeek", data["error"])

    def test_agent_with_key_returns_trace(self) -> None:
        class FakeAgent:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

            def run(self, question, project=None):
                return SimpleNamespace(
                    answer="已体检，未发现阻断性问题。",
                    model="deepseek-flash",
                    usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                    tool_calls=[{"step": 1, "name": "boardlens_scan", "arguments": {}, "result": {"ok": True}}],
                    stopped_reason="final",
                )

        with patch("boardlens.studio.BoardLensAgent", FakeAgent):
            status, data = self.request(
                "/api/agent",
                {
                    "project": str(FIXTURE),
                    "question": "体检",
                    "provider": "deepseek",
                    "api_key": "test-key",
                },
            )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["provider"], "deepseek")
        self.assertIn("未发现阻断性问题", data["answer"])
        self.assertEqual(data["tool_calls"][0]["name"], "boardlens_scan")


if __name__ == "__main__":
    unittest.main()
