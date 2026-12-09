"""Provider 工厂：业务代码只调 get_provider()，换模型服务不改教学逻辑。"""
from __future__ import annotations

from ..config import provider_is_mock
from .base import LLMProvider
from .mock import MockProvider
from .openai_compat import OpenAICompatibleProvider

__all__ = ["LLMProvider", "MockProvider", "OpenAICompatibleProvider", "get_provider"]


def get_provider(override: LLMProvider | None = None) -> LLMProvider:
    if override is not None:
        return override
    if provider_is_mock():
        return MockProvider([])
    return OpenAICompatibleProvider()
