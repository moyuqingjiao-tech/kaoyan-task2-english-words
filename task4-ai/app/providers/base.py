"""Provider 抽象基类与统一错误类型。

业务逻辑只依赖 LLMProvider，不依赖任何具体厂商。
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class ProviderError(Exception):
    """Provider 层错误基类。code 供 API 层映射状态码与提示语。"""

    code = "provider_error"
    status_code = 502

    def __init__(self, message: str, *, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


class ProviderTimeout(ProviderError):
    code = "timeout"
    status_code = 504


class ProviderUnreachable(ProviderError):
    code = "unreachable"
    status_code = 502


class ProviderAuthError(ProviderError):
    code = "auth_failed"
    status_code = 502


class ProviderRateLimited(ProviderError):
    code = "rate_limited"
    status_code = 503


class ProviderUpstreamError(ProviderError):
    code = "upstream_error"
    status_code = 502


class ProviderBadOutput(ProviderError):
    """模型返回内容不是合法 JSON 或字段不合法。"""

    code = "bad_output"
    status_code = 502


class LLMProvider(ABC):
    """一次对话补全的最小接口。"""

    name: str = "unknown"
    model: str = "unknown"
    is_real: bool = False

    @abstractmethod
    def chat(self, messages: list[dict], *, temperature: float = 0.4) -> str:
        """返回模型原始文本（期望是 JSON 字符串）。失败必须抛 ProviderError 子类。"""

    def describe(self) -> dict:
        return {"name": self.name, "model": self.model, "real": self.is_real}
