"""Mock Provider：测试与演示用，按脚本顺序返回预设响应。

它不是真实模型，report 里必须如实标注 real_model=false。
"""
from __future__ import annotations

from .base import LLMProvider, ProviderBadOutput, ProviderUpstreamError


class MockProvider(LLMProvider):
    name = "mock"
    is_real = False

    def __init__(self, scripted: list, *, model: str = "mock-teacher-v1", name_suffix: str = ""):
        """scripted：按顺序消费；元素可以是 str（原样返回）或 Exception（抛出）。"""
        self._script = list(scripted)
        self.model = model
        self.name = "mock" + name_suffix
        self.calls: list[list[dict]] = []

    def chat(self, messages: list[dict], *, temperature: float = 0.4) -> str:
        self.calls.append(messages)
        if not self._script:
            raise ProviderUpstreamError("Mock 脚本已用尽，没有更多预设响应")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        if not isinstance(item, str):
            raise ProviderBadOutput("Mock 预设响应必须是字符串或异常")
        return item

    @property
    def remaining(self) -> int:
        return len(self._script)
