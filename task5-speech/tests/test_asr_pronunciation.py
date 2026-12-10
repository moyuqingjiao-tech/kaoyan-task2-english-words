"""ASR 与发音评测 Provider 测试（Mock 通道 + 需密钥通道的错误行为）。"""
from __future__ import annotations

import numpy as np
import pytest

from app.config import settings
from app.providers.asr import MockASRProvider, WhisperASRProvider
from app.providers.base import ProviderUnavailable
from app.providers.pronunciation import (
    IflytekPronunciationProvider,
    LocalRulePronunciationProvider,
    TencentSOEProvider,
)


def tone_pcm(seconds: float = 1.5) -> np.ndarray:
    t = np.arange(int(16000 * seconds)) / 16000
    return (0.2 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)


class TestMockASR:
    @pytest.mark.asyncio
    async def test_returns_words_with_timestamps(self):
        p = MockASRProvider("the red ball")
        r = await p.transcribe(tone_pcm(), 16000)
        assert r.text == "the red ball"
        assert len(r.words) == 3
        assert all(0 <= w.probability <= 1 for w in r.words)
        assert r.words[0].start < r.words[-1].end

    @pytest.mark.asyncio
    async def test_low_probability_reflected_in_avg(self):
        p = MockASRProvider("a b", probabilities=[0.3, 0.35])
        r = await p.transcribe(tone_pcm(), 16000)
        assert r.avg_confidence is not None and r.avg_confidence < 0.5

    @pytest.mark.asyncio
    async def test_empty_text_is_no_speech(self):
        p = MockASRProvider("")
        r = await p.transcribe(tone_pcm(), 16000)
        assert r.status == "no_speech" and r.words == []

    def test_capabilities_marked_mock(self):
        assert MockASRProvider().capabilities()["is_mock"] is True


class TestWhisperContract:
    def test_capabilities_verified_and_offline(self):
        cap = WhisperASRProvider().capabilities()
        assert cap["verified"] is True
        assert cap["offline"] is True
        assert cap["requires_api_key"] is False
        assert cap["word_timestamps"] is True

    @pytest.mark.asyncio
    async def test_empty_pcm_rejected(self):
        with pytest.raises(ProviderUnavailable) as ei:
            await WhisperASRProvider().transcribe(np.zeros(0, dtype=np.float32), 16000)
        assert ei.value.code == "empty_audio"

    @pytest.mark.asyncio
    async def test_wrong_sample_rate_rejected(self):
        with pytest.raises(ProviderUnavailable):
            await WhisperASRProvider().transcribe(tone_pcm(), 44100)


class TestLocalPronunciation:
    @pytest.mark.asyncio
    async def test_scores_from_mock_asr(self):
        pron = LocalRulePronunciationProvider(MockASRProvider("the red ball"))
        r = await pron.assess("The red ball.", tone_pcm(), 16000, {"duration": 1.5, "snr_db": 30})
        assert r.overall is not None and 0 <= r.overall <= 100
        assert len([w for w in r.words if w.word]) == 3
        assert r.disclosures["is_third_party_scoring_service"] is False

    @pytest.mark.asyncio
    async def test_empty_target_rejected(self):
        pron = LocalRulePronunciationProvider(MockASRProvider("a"))
        with pytest.raises(ValueError):
            await pron.assess("   ", tone_pcm(), 16000, {"duration": 1.5})

    def test_capabilities_declare_partial_phoneme(self):
        cap = LocalRulePronunciationProvider(MockASRProvider("a")).capabilities()
        assert cap["scores_provided"]["phoneme_level"] == "partial"
        assert cap["scores_provided"]["prosody"] is False
        assert cap["refuses_when"]


class TestRemoteScaffolds:
    def test_iflytek_reports_missing_keys(self):
        cap = IflytekPronunciationProvider().capabilities()
        assert cap["verified"] is False
        assert cap["status"] == "scaffold_only"
        assert "T5_IFLYTEK_APP_ID" in cap["missing_keys"]

    def test_tencent_reports_missing_keys(self):
        cap = TencentSOEProvider().capabilities()
        assert "T5_TENCENT_SECRET_ID" in cap["missing_keys"]

    @pytest.mark.asyncio
    async def test_iflytek_without_key_raises_not_configured(self, monkeypatch):
        monkeypatch.setattr(settings, "iflytek_app_id", "", raising=False)
        with pytest.raises(ProviderUnavailable) as ei:
            await IflytekPronunciationProvider().assess("hi", tone_pcm(), 16000, {})
        assert ei.value.code == "not_configured"

    @pytest.mark.asyncio
    async def test_iflytek_with_fake_key_refuses_to_fake_scores(self, monkeypatch):
        """有密钥但没做过真实联调时，必须明确拒绝，而不是返回编造的分数。"""
        monkeypatch.setattr(settings, "iflytek_app_id", "fake", raising=False)
        monkeypatch.setattr(settings, "iflytek_api_key", "fake", raising=False)
        monkeypatch.setattr(settings, "iflytek_api_secret", "fake", raising=False)
        with pytest.raises(ProviderUnavailable) as ei:
            await IflytekPronunciationProvider().assess("hi", tone_pcm(), 16000, {})
        assert ei.value.code == "unverified_implementation"
        assert "验证" in ei.value.reason
