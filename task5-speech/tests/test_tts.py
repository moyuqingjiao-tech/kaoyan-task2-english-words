"""TTS Provider 测试：声音列表、语速归一化、参数校验、Mock 与真实 Provider 能力声明。"""
from __future__ import annotations

import pytest

from app.providers.base import ProviderUnavailable
from app.providers.tts import (
    RATE_PRESETS,
    EdgeTTSProvider,
    GoogleTTSProvider,
    MockTTSProvider,
    normalize_rate,
)


class TestRate:
    def test_presets(self):
        assert normalize_rate("normal") == RATE_PRESETS["normal"]
        assert normalize_rate("slow") == RATE_PRESETS["slow"]

    def test_percent_passthrough(self):
        assert normalize_rate("+10%") == "+10%"
        assert normalize_rate("-45%") == "-45%"

    def test_none_defaults_to_normal(self):
        assert normalize_rate(None) == "+0%"

    def test_illegal_rate_rejected(self):
        for bad in ("fast", "+5", "abc%", "+1000%"):
            with pytest.raises(ValueError):
                normalize_rate(bad)


class TestMockProvider:
    @pytest.mark.asyncio
    async def test_returns_playable_wav(self):
        p = MockTTSProvider()
        r = await p.synthesize("hello", "mock-us", "normal")
        assert r.audio_format == "wav" and len(r.audio) > 1000
        assert r.audio[:4] == b"RIFF"

    @pytest.mark.asyncio
    async def test_two_voices(self):
        voices = await MockTTSProvider().voices()
        assert len({v["id"] for v in voices}) >= 2

    def test_capabilities_marked_not_verified(self):
        cap = MockTTSProvider().capabilities()
        assert cap["verified"] is False and cap["is_mock"] is True


class TestEdgeProviderContract:
    def test_capabilities_declare_limits(self):
        cap = EdgeTTSProvider().capabilities()
        assert cap["verified"] is True
        assert cap["requires_api_key"] is False
        assert cap["limitations"], "必须如实写出非官方通道的风险"

    @pytest.mark.asyncio
    async def test_empty_text_rejected(self):
        with pytest.raises(ValueError):
            await EdgeTTSProvider().synthesize("", "en-US-AriaNeural", "normal")

    @pytest.mark.asyncio
    async def test_too_long_text_rejected(self):
        with pytest.raises(ValueError):
            await EdgeTTSProvider().synthesize("a" * 700, "en-US-AriaNeural", "normal")

    @pytest.mark.asyncio
    async def test_unknown_voice_rejected(self):
        with pytest.raises((ValueError, ProviderUnavailable)):
            await EdgeTTSProvider().synthesize("hello", "xx-XX-NobodyNeural", "normal")


class TestGoogleProvider:
    def test_capabilities_honest_about_single_voice(self):
        cap = GoogleTTSProvider().capabilities()
        assert cap["voice_count_en"] == 1
        assert "不支持" in cap["rate_control"]

    @pytest.mark.asyncio
    async def test_rate_control_rejected(self):
        with pytest.raises(ValueError):
            await GoogleTTSProvider().synthesize("hello", "en", "slow")
