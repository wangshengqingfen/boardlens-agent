from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from boardlens.agent import BoardLensAgent
from boardlens.llm import LLMError, QwenClient


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        body = json.loads(raw.decode("utf-8"))
        self.server.requests.append(
            {"body": body, "authorization": self.headers.get("Authorization", "")}
        )
        response = self.server.responses.pop(0) if self.server.responses else self.server.response
        payload = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


class HttpTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.requests = []
        self.server.responses = []
        self.server.status = 200
        self.server.response = {
            "model": "qwen-plus",
            "choices": [{"message": {"role": "assistant", "content": "收到"}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        }
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def client(self) -> QwenClient:
        return QwenClient("sk-test", base_url=self.base_url, timeout=5.0)

    def test_chat_posts_openai_payload_and_parses_answer(self) -> None:
        result = self.client().chat(
            [{"role": "user", "content": "你好"}],
            tools=[{"type": "function", "function": {"name": "boardlens_scan"}}],
            max_tokens=42,
        )
        self.assertEqual(result.message["content"], "收到")
        self.assertEqual(result.usage["total_tokens"], 5)
        request = self.server.requests[0]
        self.assertEqual(request["authorization"], "Bearer sk-test")
        self.assertEqual(request["body"]["model"], "qwen-plus")
        self.assertEqual(request["body"]["max_tokens"], 42)
        self.assertEqual(request["body"]["tool_choice"], "auto")
        self.assertEqual(request["body"]["tools"][0]["function"]["name"], "boardlens_scan")
        self.assertTrue(request["body"]["messages"])

    def test_chat_parses_tool_call(self) -> None:
        self.server.response = {
            "model": "qwen-plus",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "boardlens_scan",
                                    "arguments": json.dumps({"project": "demo"}),
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        result = self.client().chat([{"role": "user", "content": "体检"}])
        calls = result.message["tool_calls"]
        self.assertEqual(calls[0]["function"]["name"], "boardlens_scan")
        self.assertEqual(json.loads(calls[0]["function"]["arguments"]), {"project": "demo"})

    def test_agent_runs_tool_call_over_http(self) -> None:
        fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "example"
        tool_response = {
            "model": "qwen-plus",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "boardlens_scan",
                                    "arguments": json.dumps({"project": str(fixture)}),
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
        }
        final_response = {
            "model": "qwen-plus",
            "choices": [{"message": {"role": "assistant", "content": "工程共 12 个元件，未发现问题。"}}],
            "usage": {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52},
        }
        self.server.responses = [tool_response, final_response]

        result = BoardLensAgent(self.client(), max_steps=4).run("体检", project=str(fixture))

        self.assertIn("12 个元件", result.answer)
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(len(self.server.requests), 2)
        second_messages = self.server.requests[1]["body"]["messages"]
        self.assertTrue(any(m.get("role") == "assistant" and m.get("tool_calls") for m in second_messages))
        tool_messages = [m for m in second_messages if m.get("role") == "tool"]
        self.assertTrue(tool_messages)
        self.assertEqual(tool_messages[0]["tool_call_id"], "call_1")
        self.assertIn("12", tool_messages[0]["content"])

    def test_http_error_is_readable(self) -> None:
        self.server.status = 401
        self.server.response = {"error": {"message": "invalid api key"}}
        with self.assertRaises(LLMError) as ctx:
            self.client().chat([{"role": "user", "content": "你好"}])
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertIn("invalid api key", str(ctx.exception))

    def test_arrearage_error_is_actionable(self) -> None:
        self.server.status = 400
        self.server.response = {
            "error": {
                "message": "Access denied, please make sure your account is in good standing.",
                "type": "Arrearage",
                "code": "Arrearage",
            }
        }
        with self.assertRaises(LLMError) as ctx:
            self.client().chat([{"role": "user", "content": "你好"}])
        text = str(ctx.exception)
        self.assertIn("欠费", text)
        self.assertIn("billing-cost.console.aliyun.com", text)
        self.assertNotIn('"code"', text)

if __name__ == "__main__":
    unittest.main()
