"""极简大模型客户端：只依赖标准库，兼容 OpenAI Chat Completions 协议。

目前用于阿里云百炼（DashScope）的 Qwen 系列；任何兼容
`/chat/completions` 的服务都可以通过 `DASHSCOPE_BASE_URL` 指向。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"


class LLMError(RuntimeError):
    """模型调用失败，消息可以直接展示给用户。"""


@dataclass
class ChatResult:
    message: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


def _usage_dict(usage: Any) -> dict[str, int]:
    raw = usage if isinstance(usage, dict) else {}
    result: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = raw.get(key, 0)
        try:
            result[key] = int(value or 0)
        except (TypeError, ValueError):
            result[key] = 0
    if not result["total_tokens"]:
        result["total_tokens"] = result["prompt_tokens"] + result["completion_tokens"]
    return result


def _http_error_message(status: int, detail: str) -> str:
    """把服务端错误转成用户能照着做的提示，而不是只抛原始 JSON。"""
    code = ""
    message = ""
    try:
        payload = json.loads(detail)
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, dict):
            code = str(error.get("code") or "")
            message = str(error.get("message") or "")
    except json.JSONDecodeError:
        pass

    lowered = message.lower()
    if code == "Arrearage" or "account is in good standing" in lowered:
        return (
            "阿里云账号欠费或未结清，模型接口已拒绝访问。"
            "请到费用中心查看并结清欠款：https://billing-cost.console.aliyun.com/home 。"
            "免费额度不等于不会欠费；如仍有免费额度，请确认账号没有其他未付账单。"
        )
    if code == "AllocationQuota.FreeTierOnly":
        return (
            "免费额度已用完，且「免费额度用完即停」已开启，接口拒绝继续调用。"
            "请充值、换用有额度的模型，或关闭该开关（关闭后会按量计费）。"
        )
    if status == 401:
        return f"模型接口鉴权失败（HTTP 401）：{message or detail[:300]}。请检查 DASHSCOPE_API_KEY。"
    if status == 429:
        return f"模型接口限流或额度受限（HTTP 429）：{message or detail[:300]}。请稍后重试或检查额度。"
    return f"模型接口返回 HTTP {status}：{message or detail[:600]}"


class QwenClient:
    """OpenAI 兼容的 Qwen 客户端。

    密钥只从环境变量读取，避免写入仓库或日志。
    """

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
        max_tokens: int = 1200,
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMError("缺少 API Key：请设置环境变量 DASHSCOPE_API_KEY。")
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_MODEL
        self.base_url = base_url.strip().rstrip("/") or DEFAULT_BASE_URL
        self.timeout = timeout
        self.max_tokens = max_tokens

    @classmethod
    def from_env(cls) -> "QwenClient":
        api_key = os.environ.get("DASHSCOPE_API_KEY", "")
        if not api_key.strip():
            raise LLMError(
                "未设置 DASHSCOPE_API_KEY。请先开通阿里云百炼并创建 API Key，"
                "然后运行：$env:DASHSCOPE_API_KEY=\"sk-...\""
            )
        model = os.environ.get("BOARDLENS_MODEL", DEFAULT_MODEL)
        base_url = os.environ.get("DASHSCOPE_BASE_URL", DEFAULT_BASE_URL)
        timeout = float(os.environ.get("BOARDLENS_TIMEOUT", "60"))
        max_tokens = int(os.environ.get("BOARDLENS_MAX_TOKENS", "1200"))
        return cls(
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout=timeout,
            max_tokens=max_tokens,
        )

    def build_payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **overrides: Any,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        payload.update(overrides)
        return payload

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint(),
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "boardlens-agent/0.2",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            code = exc.code
            exc.close()
            raise LLMError(_http_error_message(code, detail)) from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"无法连接模型接口：{exc.reason}") from exc
        except TimeoutError as exc:
            raise LLMError("模型接口超时，请检查网络或调大 BOARDLENS_TIMEOUT。") from exc

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型返回的不是 JSON：{text[:300]}") from exc
        if not isinstance(data, dict):
            raise LLMError("模型返回格式异常：顶层不是 JSON 对象。")
        if data.get("error"):
            error = data["error"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            raise LLMError(f"模型接口报错：{message}")
        return data

    def parse_response(self, data: dict[str, Any]) -> ChatResult:
        if data.get("error"):
            error = data["error"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            raise LLMError(f"模型接口报错：{message}")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError("模型返回没有 choices，无法解析回答。")
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message")
        if not isinstance(message, dict):
            raise LLMError("模型返回没有 message。")
        return ChatResult(
            message=message,
            usage=_usage_dict(data.get("usage")),
            model=str(data.get("model") or self.model),
            raw=data,
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **overrides: Any,
    ) -> ChatResult:
        return self.parse_response(self._post(self.build_payload(messages, tools, **overrides)))
