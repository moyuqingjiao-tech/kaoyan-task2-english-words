"""A 组：Provider 测试 1-7（对着 MockTransport 真实走 HTTP 分支）。"""
from __future__ import annotations

import json

import httpx
import pytest

from app.providers.base import (
    ProviderAuthError,
    ProviderBadOutput,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnreachable,
    ProviderUpstreamError,
)
from app.providers.openai_compat import OpenAICompatibleProvider, parse_json_content

VALID = {
    "title": "My School",
    "content": "I like my school. The school is big.",
    "sentences": ["I like my school.", "The school is big."],
    "vocabulary_used": ["I", "like", "my", "school", "the", "is", "big"],
    "grammar_used": ["一般现在时", "be 动词"],
    "difficulty": "beginner",
}


def _provider(handler) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url="http://mock.local/v1",
        api_key="test-key-not-real",
        model="mock-model",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )


def _ok_response(payload) -> httpx.Response:
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)}}]
    })


def test_01_normal_response():
    """1. 正常模型响应。"""
    provider = _provider(lambda request: _ok_response(VALID))
    raw = provider.chat([{"role": "user", "content": "hi"}])
    assert parse_json_content(raw)["title"] == "My School"


def test_02_timeout():
    """2. 超时。"""
    def handler(request):
        raise httpx.TimeoutException("timeout")
    with pytest.raises(ProviderTimeout):
        _provider(handler).chat([{"role": "user", "content": "hi"}])


def test_03_network_failure():
    """3. 网络连接失败。"""
    def handler(request):
        raise httpx.ConnectError("boom")
    with pytest.raises(ProviderUnreachable):
        _provider(handler).chat([{"role": "user", "content": "hi"}])


def test_04_bad_api_key():
    """4. API Key 错误（401/403）。"""
    def handler(request):
        return httpx.Response(401, json={"error": "unauthorized"})
    with pytest.raises(ProviderAuthError):
        _provider(handler).chat([{"role": "user", "content": "hi"}])


def test_05_illegal_json():
    """5. 模型返回非法 JSON。"""
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "这不是 JSON"}}]})
    raw = _provider(handler).chat([{"role": "user", "content": "hi"}])
    with pytest.raises(ProviderBadOutput):
        parse_json_content(raw)


def test_06_missing_fields():
    """6. 模型返回字段缺失。"""
    from app.engine import _parse_material

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"title": "只有标题"})}}]})
    raw = _provider(handler).chat([{"role": "user", "content": "hi"}])
    with pytest.raises(ProviderBadOutput):
        _parse_material(raw)


def test_07_rate_limited_and_upstream_error():
    """7. 限流与服务端错误。"""
    def limited(request):
        return httpx.Response(429, json={"error": "slow down"})

    def broken(request):
        return httpx.Response(500, json={"error": "boom"})

    with pytest.raises(ProviderRateLimited):
        _provider(limited).chat([{"role": "user", "content": "hi"}])
    with pytest.raises(ProviderUpstreamError):
        _provider(broken).chat([{"role": "user", "content": "hi"}])
