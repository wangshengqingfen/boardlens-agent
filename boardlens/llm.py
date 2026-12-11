"""极简大模型客户端：只依赖标准库，兼容 OpenAI Chat Completions 协议。

默认服务商是阿里云百炼（DashScope）的 Qwen，但同一套客户端可以指向
DeepSeek、OpenAI、Ollama、vLLM、LM Studio 等任何兼容
`/chat/completions` 的服务。服务商只影响默认地址、默认模型和 Key 的
环境变量；协议本身完全一致。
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
DEFAULT_PROVIDER = "qwen"


class LLMError(RuntimeError):
    """模型调用失败，消息可以直接展示给用户。"""


@dataclass(frozen=True)
class Provider:
    """一个 OpenAI 兼容服务商的默认配置。"""

    name: str
    label: str
    base_url: str
    model: str
    key_envs: tuple[str, ...] = ()
    base_envs: tuple[str, ...] = ()
    allow_empty_key: bool = False
    homepage: str = ""


PROVIDERS: dict[str, Provider] = {
    "qwen": Provider(
        name="qwen",
        label="阿里云百炼 Qwen",
        base_url=DEFAULT_BASE_URL,
        model=DEFAULT_MODEL,
        key_envs=("DASHSCOPE_API_KEY",),
        base_envs=("DASHSCOPE_BASE_URL",),
        homepage="https://bailian.console.aliyun.com/",
    ),
    "deepseek": Provider(
        name="deepseek",
        label="DeepSeek",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-flash",
        key_envs=("DEEPSEEK_API_KEY",),
        base_envs=("DEEPSEEK_BASE_URL",),
        homepage="https://platform.deepseek.com/",
    ),
    "openai": Provider(
        name="openai",
        label="OpenAI",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        key_envs=("OPENAI_API_KEY",),
        base_envs=("OPENAI_BASE_URL",),
        homepage="https://platform.openai.com/",
    ),
    "ollama": Provider(
        name="ollama",
        label="本地 Ollama",
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5:7b",
        key_envs=(),
        base_envs=("OLLAMA_BASE_URL",),
        allow_empty_key=True,
        homepage="https://ollama.com/",
    ),
    "custom": Provider(
        name="custom",
        label="自定义 OpenAI 兼容服务",
        base_url="",
        model="gpt-4o-mini",
        key_envs=("BOARDLENS_API_KEY",),
        base_envs=("BOARDLENS_BASE_URL",),
        homepage="",
    ),
}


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


def _first_env(names: tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _provider_for(name: str) -> Provider:
    key = (name or "").strip().lower()
    if key not in PROVIDERS:
        choices = "、".join(PROVIDERS)
        raise LLMError(f"未知的服务商 {name!r}。可选：{choices}。")
    return PROVIDERS[key]


def _http_error_message(status: int, detail: str, provider: str = "qwen") -> str:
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
    preset = PROVIDERS.get(provider) or PROVIDERS[DEFAULT_PROVIDER]
    if code == "Arrearage" or "account is in good standing" in lowered:
        if provider == "qwen":
            return (
                "阿里云账号欠费或未结清，模型接口已拒绝访问。"
                "请到费用中心查看并结清欠款：https://billing-cost.console.aliyun.com/home 。"
                "免费额度不等于不会欠费；如仍有免费额度，请确认账号没有其他未付账单。"
            )
        return (
            f"{preset.label} 账号欠费或未结清，模型接口已拒绝访问。"
            f"请到服务商控制台检查余额/账单：{preset.homepage or '服务商控制台'}。"
        )
    if code == "AllocationQuota.FreeTierOnly":
        return (
            "免费额度已用完，且「免费额度用完即停」已开启，接口拒绝继续调用。"
            "请充值、换用有额度的模型，或关闭该开关（关闭后会按量计费）。"
        )
    if status == 401:
        key_hint = " 或 ".join(preset.key_envs) or "BOARDLENS_API_KEY"
        return f"模型接口鉴权失败（HTTP 401）：{message or detail[:300]}。请检查 {key_hint}。"
    if status == 429:
        return f"模型接口限流或额度受限（HTTP 429）：{message or detail[:300]}。请稍后重试或检查额度。"
    return f"模型接口返回 HTTP {status}：{message or detail[:600]}"


class LLMClient:
    """OpenAI 兼容客户端；默认配置为 Qwen，可切换到任意兼容服务。

    密钥只从环境变量或显式参数读取，避免写入仓库或日志。
    """

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
        max_tokens: int = 1200,
        provider: str = DEFAULT_PROVIDER,
        allow_empty_key: bool = False,
    ) -> None:
        if not api_key or not api_key.strip():
            if not allow_empty_key:
                preset = PROVIDERS.get(provider) or PROVIDERS[DEFAULT_PROVIDER]
                key_hint = " 或 ".join(preset.key_envs) or "BOARDLENS_API_KEY"
                raise LLMError(f"缺少 API Key：请设置环境变量 {key_hint}。")
            api_key = "ollama"
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_MODEL
        self.base_url = base_url.strip().rstrip("/") or DEFAULT_BASE_URL
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.provider = provider

    @classmethod
    def from_env(cls, provider: str | None = None) -> "LLMClient":
        explicit = (provider or os.environ.get("BOARDLENS_PROVIDER", "")).strip().lower()
        base_override = os.environ.get("BOARDLENS_BASE_URL", "").strip()

        if explicit:
            preset = _provider_for(explicit)
        elif base_override:
            preset = PROVIDERS["custom"]
        else:
            detected = ""
            for name in ("deepseek", "qwen", "openai"):
                candidate = PROVIDERS[name]
                if _first_env(candidate.key_envs):
                    detected = name
                    break
            if detected:
                preset = PROVIDERS[detected]
            elif os.environ.get("BOARDLENS_API_KEY", "").strip():
                raise LLMError(
                    "检测到 BOARDLENS_API_KEY，但未指定服务商。"
                    "请设置 BOARDLENS_PROVIDER=qwen|deepseek|openai|ollama，"
                    "或设置 BOARDLENS_BASE_URL 指向兼容接口。"
                )
            else:
                preset = PROVIDERS[DEFAULT_PROVIDER]

        api_key = os.environ.get("BOARDLENS_API_KEY", "").strip()
        if not api_key:
            api_key = _first_env(preset.key_envs)
        if not api_key and preset.name == "custom":
            api_key = _first_env(("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"))

        if not api_key and not preset.allow_empty_key:
            key_hint = " 或 ".join(preset.key_envs) or "BOARDLENS_API_KEY"
            raise LLMError(
                f"未设置 {preset.label} 的 API Key。请设置 {key_hint}，"
                "也可以设置 BOARDLENS_API_KEY + BOARDLENS_PROVIDER。"
            )

        if preset.name == "custom":
            base_url = base_override or _first_env(preset.base_envs)
            if not base_url:
                raise LLMError(
                    "自定义服务商需要设置 BOARDLENS_BASE_URL，"
                    "例如 https://api.deepseek.com/v1。"
                )
        else:
            base_url = base_override or _first_env(preset.base_envs) or preset.base_url

        model = os.environ.get("BOARDLENS_MODEL", "").strip() or preset.model

        try:
            timeout = float(os.environ.get("BOARDLENS_TIMEOUT", "60"))
        except ValueError as exc:
            raise LLMError("BOARDLENS_TIMEOUT 必须是数字（秒）。") from exc
        try:
            max_tokens = int(os.environ.get("BOARDLENS_MAX_TOKENS", "1200"))
        except ValueError as exc:
            raise LLMError("BOARDLENS_MAX_TOKENS 必须是整数。") from exc

        return cls(
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout=timeout,
            max_tokens=max_tokens,
            provider=preset.name,
            allow_empty_key=preset.allow_empty_key,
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
                "User-Agent": "boardlens-agent/0.3",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            code = exc.code
            exc.close()
            raise LLMError(_http_error_message(code, detail, self.provider)) from exc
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


# 向后兼容：旧代码、旧文档和测试仍可 import QwenClient。
QwenClient = LLMClient
