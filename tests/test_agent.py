from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from boardlens.agent import BoardLensAgent, ToolBox
from boardlens.llm import ChatResult, LLMError, QwenClient

from tests.test_integration import FIXTURE, run_main

ROOT = Path(__file__).resolve().parents[1]


def result(
    message: dict,
    *,
    model: str = "fake",
    total_tokens: int = 10,
) -> ChatResult:
    usage = {"prompt_tokens": 6, "completion_tokens": 4, "total_tokens": total_tokens}
    return ChatResult(message=message, usage=usage, model=model, raw={})


def final(text: str, **kwargs) -> ChatResult:
    return result({"role": "assistant", "content": text}, **kwargs)


def call(name: str, arguments: dict | str, call_id: str = "call_1") -> ChatResult:
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    return result(
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name, "arguments": raw},
                }
            ],
        }
    )


class FakeModel:
    def __init__(self, responses: list[ChatResult | Exception]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.model = "fake"

    def chat(self, messages, tools=None, **overrides) -> ChatResult:
        self.calls.append(
            {
                "messages": json.loads(json.dumps(messages, ensure_ascii=False)),
                "tools": tools,
                "overrides": overrides,
            }
        )
        if not self.responses:
            raise AssertionError("FakeModel 没有更多响应")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class ToolBoxTests(unittest.TestCase):
    def test_scan_tool(self) -> None:
        payload = ToolBox().call("boardlens_scan", {"project": str(FIXTURE)})
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["counts"]["parts"], 12)
        self.assertEqual(payload["counts"]["errors"], 0)
        self.assertEqual(len(payload["bom"]), 3)
        self.assertIn("bom", payload["interpretation"])
        self.assertIn("归并", payload["interpretation"]["bom"])
        self.assertIn("网络名数量", payload["interpretation"]["nets"])
        self.assertIn("DRC", payload["scope"])
        self.assertEqual(payload["rule_legend"]["BOM003"], "元件缺少器件信息")

    def test_review_tool_is_json_serializable(self) -> None:
        payload = ToolBox().call("boardlens_review", {"project": str(FIXTURE)})
        self.assertTrue(payload["ok"])
        json.dumps(payload, ensure_ascii=False)
        self.assertEqual(payload["report"]["counts"]["pages"], 3)

    def test_diff_tool(self) -> None:
        payload = ToolBox().call(
            "boardlens_diff",
            {"old_project": str(FIXTURE), "new_project": str(FIXTURE)},
        )
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["diff"]["summary"]["total"], 0)
        self.assertEqual(
            payload["reproduction"],
            f'python -m boardlens diff "{FIXTURE}" "{FIXTURE}"',
        )
        self.assertNotIn("--old-project", payload["reproduction"])

    def test_unknown_tool(self) -> None:
        payload = ToolBox().call("nope", {})
        self.assertFalse(payload["ok"])
        self.assertIn("未知工具", payload["error"])

    def test_missing_project(self) -> None:
        payload = ToolBox().call("boardlens_scan", {})
        self.assertFalse(payload["ok"])
        self.assertIn("project", payload["error"])


class AgentLoopTests(unittest.TestCase):
    def test_tool_then_final(self) -> None:
        model = FakeModel(
            [
                call("boardlens_scan", {"project": str(FIXTURE)}),
                final("工程有 12 个元件，未发现阻断性问题。"),
            ]
        )
        agent = BoardLensAgent(model, max_steps=4)
        response = agent.run("请体检", project=str(FIXTURE))
        self.assertIn("12 个元件", response.answer)
        self.assertEqual(len(response.tool_calls), 1)
        self.assertEqual(response.tool_calls[0]["name"], "boardlens_scan")
        self.assertTrue(response.tool_calls[0]["result"]["ok"])
        self.assertEqual(response.stopped_reason, "final")
        self.assertGreaterEqual(response.usage["total_tokens"], 20)
        self.assertEqual(model.calls[0]["tools"][0]["function"]["name"], "boardlens_scan")

    def test_invalid_arguments_are_reported_to_model(self) -> None:
        model = FakeModel(
            [
                call("boardlens_scan", "{not json"),
                final("参数有误，但没有中断。"),
            ]
        )
        response = BoardLensAgent(model).run("体检", project=str(FIXTURE))
        self.assertTrue(response.tool_calls[0]["result"]["ok"] is False)
        self.assertIn("JSON", response.tool_calls[0]["result"]["error"])
        self.assertIn("没有中断", response.answer)

    def test_max_tool_calls_answers_every_call(self) -> None:
        two_calls = result(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_a",
                        "type": "function",
                        "function": {"name": "boardlens_rules", "arguments": "{}"},
                    },
                    {
                        "id": "call_b",
                        "type": "function",
                        "function": {
                            "name": "boardlens_scan",
                            "arguments": json.dumps({"project": str(FIXTURE)}),
                        },
                    },
                ],
            }
        )
        model = FakeModel([two_calls, final("工具预算用完了，先给结论。")])
        response = BoardLensAgent(model, max_tool_calls=1).run("体检", project=str(FIXTURE))
        self.assertEqual(response.stopped_reason, "max_tool_calls")
        self.assertEqual(len(response.tool_calls), 2)
        self.assertTrue(response.tool_calls[0]["result"]["ok"])
        self.assertFalse(response.tool_calls[1]["result"]["ok"])
        self.assertIn("上限", response.tool_calls[1]["result"]["error"])
        self.assertIn("工具预算", response.answer)

        assistant = next(m for m in response.messages if m.get("tool_calls"))
        call_ids = {item["id"] for item in assistant["tool_calls"]}
        answered = {m["tool_call_id"] for m in response.messages if m.get("role") == "tool"}
        self.assertEqual(call_ids, answered)

    def test_max_steps_triggers_final_summary(self) -> None:
        model = FakeModel(
            [
                call("boardlens_rules", {}),
                final("达到轮数上限后的总结。"),
            ]
        )
        response = BoardLensAgent(model, max_steps=1).run("有什么规则", project=str(FIXTURE))
        self.assertEqual(response.stopped_reason, "max_steps")
        self.assertIn("总结", response.answer)
        self.assertEqual(len(model.calls), 2)

    def test_token_budget_stops_loop(self) -> None:
        model = FakeModel(
            [
                result(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {"name": "boardlens_rules", "arguments": "{}"},
                            }
                        ],
                    },
                    total_tokens=5000,
                ),
                final("超出预算，先总结。"),
            ]
        )
        response = BoardLensAgent(model, max_total_tokens=1000).run("规则", project=str(FIXTURE))
        self.assertEqual(response.stopped_reason, "token_budget")
        self.assertIn("预算", response.answer)

    def test_trace_is_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.jsonl"
            model = FakeModel(
                [
                    call("boardlens_rules", {}),
                    final("完成。"),
                ]
            )
            response = BoardLensAgent(model, trace_path=trace).run("规则", project=str(FIXTURE))
            self.assertTrue(trace.exists())
            lines = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(item["type"] == "assistant" for item in lines))
            self.assertTrue(any(item["type"] == "tool" for item in lines))
            self.assertIn("完成", response.answer)


class AgentCliTests(unittest.TestCase):
    def test_cli_agent_uses_env_client(self) -> None:
        model = FakeModel([final("CLI 回答")])
        with patch.object(QwenClient, "from_env", return_value=model):
            code, out, err = run_main(["agent", "请体检", "--project", str(FIXTURE)])
        self.assertEqual(code, 0, err)
        self.assertIn("CLI 回答", out)
        self.assertIn("[model]", err)

    def test_cli_agent_without_key_returns_one(self) -> None:
        with patch.object(QwenClient, "from_env", side_effect=LLMError("缺少 DASHSCOPE_API_KEY")):
            code, out, err = run_main(["agent", "请体检"])
        self.assertEqual(code, 1)
        self.assertIn("缺少 DASHSCOPE_API_KEY", err)

    def test_cli_agent_model_error_returns_one(self) -> None:
        model = FakeModel([LLMError("connection reset")])
        with patch.object(QwenClient, "from_env", return_value=model):
            code, out, err = run_main(["agent", "请体检", "--project", str(FIXTURE)])
        self.assertEqual(code, 1)
        self.assertIn("connection reset", err)


if __name__ == "__main__":
    unittest.main()
