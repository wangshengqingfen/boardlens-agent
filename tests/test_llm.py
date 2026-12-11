from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from boardlens.llm import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMClient,
    LLMError,
    QwenClient,
)


class QwenClientTests(unittest.TestCase):
    def test_constructor_requires_api_key(self) -> None:
        with self.assertRaises(LLMError):
            QwenClient("")
        client = QwenClient("sk-test", model="qwen-turbo")
        self.assertEqual(client.model, "qwen-turbo")
        self.assertEqual(client.base_url, DEFAULT_BASE_URL)

    def test_from_env_reads_overrides(self) -> None:
        env = {
            "DASHSCOPE_API_KEY": "sk-env",
            "BOARDLENS_MODEL": "qwen-max",
            "DASHSCOPE_BASE_URL": "https://example.invalid/v1/",
            "BOARDLENS_TIMEOUT": "12.5",
            "BOARDLENS_MAX_TOKENS": "777",
        }
        with patch.dict(os.environ, env, clear=True):
            client = QwenClient.from_env()
        self.assertEqual(client.api_key, "sk-env")
        self.assertEqual(client.model, "qwen-max")
        self.assertEqual(client.base_url, "https://example.invalid/v1")
        self.assertEqual(client.timeout, 12.5)
        self.assertEqual(client.max_tokens, 777)

    def test_from_env_requires_key(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(LLMError):
                QwenClient.from_env()

    def test_build_payload_keeps_tools_and_budget(self) -> None:
        tools = [{"type": "function", "function": {"name": "boardlens_scan"}}]
        client = QwenClient("sk-test")
        payload = client.build_payload(
            [{"role": "user", "content": "体检"}],
            tools=tools,
            temperature=0.1,
            max_tokens=321,
        )
        self.assertEqual(payload["model"], DEFAULT_MODEL)
        self.assertEqual(payload["messages"], [{"role": "user", "content": "体检"}])
        self.assertEqual(payload["tools"], tools)
        self.assertEqual(payload["tool_choice"], "auto")
        self.assertEqual(payload["temperature"], 0.1)
        self.assertEqual(payload["max_tokens"], 321)

    def test_parse_response(self) -> None:
        data = {
            "model": "qwen-plus",
            "choices": [{"message": {"role": "assistant", "content": "结论"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        result = QwenClient("sk-test").parse_response(data)
        self.assertEqual(result.message["content"], "结论")
        self.assertEqual(result.usage["total_tokens"], 15)
        self.assertEqual(result.model, "qwen-plus")
        self.assertEqual(result.raw, data)

    def test_parse_response_error_payload(self) -> None:
        with self.assertRaises(LLMError) as ctx:
            QwenClient("sk-test").parse_response({"error": {"message": "invalid api key"}})
        self.assertIn("invalid api key", str(ctx.exception))

    def test_parse_response_missing_choices(self) -> None:
        with self.assertRaises(LLMError):
            QwenClient("sk-test").parse_response({"choices": []})


class ProviderTests(unittest.TestCase):
    def test_deepseek_is_detected_from_its_key(self) -> None:
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-ds"}, clear=True):
            client = LLMClient.from_env()
        self.assertEqual(client.provider, "deepseek")
        self.assertEqual(client.base_url, "https://api.deepseek.com/v1")
        self.assertEqual(client.model, "deepseek-flash")

    def test_explicit_provider_overrides_detection(self) -> None:
        env = {"OPENAI_API_KEY": "sk-openai", "BOARDLENS_PROVIDER": "openai"}
        with patch.dict(os.environ, env, clear=True):
            client = LLMClient.from_env()
        self.assertEqual(client.provider, "openai")
        self.assertEqual(client.model, "gpt-4o-mini")

    def test_custom_base_url_uses_boardlens_key(self) -> None:
        env = {
            "BOARDLENS_BASE_URL": "https://example.invalid/v1/",
            "BOARDLENS_API_KEY": "sk-custom",
            "BOARDLENS_MODEL": "my-model",
        }
        with patch.dict(os.environ, env, clear=True):
            client = LLMClient.from_env()
        self.assertEqual(client.provider, "custom")
        self.assertEqual(client.base_url, "https://example.invalid/v1")
        self.assertEqual(client.model, "my-model")

    def test_ollama_does_not_require_a_key(self) -> None:
        with patch.dict(os.environ, {"BOARDLENS_PROVIDER": "ollama"}, clear=True):
            client = LLMClient.from_env()
        self.assertEqual(client.provider, "ollama")
        self.assertEqual(client.base_url, "http://127.0.0.1:11434/v1")
        self.assertEqual(client.api_key, "ollama")

    def test_boardlens_key_without_provider_is_actionable(self) -> None:
        with patch.dict(os.environ, {"BOARDLENS_API_KEY": "sk-generic"}, clear=True):
            with self.assertRaises(LLMError) as ctx:
                LLMClient.from_env()
        self.assertIn("BOARDLENS_PROVIDER", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
