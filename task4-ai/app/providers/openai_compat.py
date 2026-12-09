"""OpenAI 兼容 Provider：任何兼容 /chat/completions 的服务都能直接替换。"""
from __future__ import annotations

import json
import threading
import time

import httpx

from ..config import get_api_key, get_base_url, get_model, get_timeout
from .base import (
    LLMProvider,
    ProviderAuthError,
    ProviderBadOutput,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnreachable,
    ProviderUpstreamError,
)

# 免费网关的匿名限速是每 IP 每 45 秒 1 次；对这类端点自动节流，避免修复调用必然撞限
_THROTTLE_HOSTS = {"text.pollinations.ai": 46.0}
_rate_lock = threading.Lock()
_last_call_at: dict[str, float] = {}


def _min_interval_for(base_url: str) -> float:
    host = base_url.split("//")[-1].split("/")[0].lower()
    return _THROTTLE_HOSTS.get(host, 0.0)


def _wait_for_slot(base_url: str) -> None:
    interval = _min_interval_for(base_url)
    if interval <= 0:
        return
    with _rate_lock:
        now = time.monotonic()
        last = _last_call_at.get(base_url, 0.0)
        wait = interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        _last_call_at[base_url] = time.monotonic()


class OpenAICompatibleProvider(LLMProvider):
    name = "openai-compatible"
    is_real = True

    def __init__(self, *, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None, timeout: float | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.base_url = (base_url or get_base_url()).rstrip("/")
        self.api_key = api_key if api_key is not None else get_api_key()
        self.model = model or get_model()
        self.timeout = timeout or get_timeout()
        # 测试可注入 MockTransport，生产为 None 走真实网络
        self._transport = transport

    @property
    def endpoint(self) -> str:
        # 允许用户直接填 .../v1 或 .../openai 这类完整前缀
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def chat(self, messages: list[dict], *, temperature: float = 0.4) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        _wait_for_slot(self.base_url)
        try:
            with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                resp = client.post(self.endpoint, headers=self._headers(), json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderTimeout(f"模型服务响应超时（{self.timeout} 秒）") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnreachable("无法连接模型服务，请检查网络或服务地址") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("模型服务拒绝了当前凭据（API Key 无效或无权限）")
        if resp.status_code in (402, 429):
            # 402 在部分免费网关表示免费额度/速率限制，与 429 同类
            raise ProviderRateLimited("模型服务限流（免费额度每 45 秒 1 次），请稍后重试")
        if resp.status_code >= 500:
            raise ProviderUpstreamError(f"模型服务端异常（HTTP {resp.status_code}）")
        if resp.status_code >= 400:
            raise ProviderUpstreamError(f"模型请求被拒绝（HTTP {resp.status_code}），请检查模型名称与参数")

        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            raise ProviderBadOutput("模型响应结构不符合预期，无法取出 content") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderBadOutput("模型返回内容为空")
        return content


def parse_json_content(raw: str) -> dict:
    """从模型文本中取出 JSON 对象；容忍 ```json 代码块包裹。"""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1] if text.count("```") >= 2 else text
        text = text.lstrip("json").strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderBadOutput("模型返回的不是合法 JSON") from exc
    if not isinstance(obj, dict):
        raise ProviderBadOutput("模型返回的 JSON 顶层必须是对象")
    return obj
