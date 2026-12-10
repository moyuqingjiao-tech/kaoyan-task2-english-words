"""API 层测试：正常路径 + 任务书 §七 的 10 项异常，逐项验证「失败要说清是哪一项失败」。"""
from __future__ import annotations

import numpy as np
import pytest

from app.config import settings
from app.providers.asr import MockASRProvider
from app.providers.base import (
    ASRProvider,
    ASRResult,
    PronunciationProvider,
    PronunciationResult,
    ProviderUnavailable,
    TTSProvider,
    TTSResult,
)
from app.providers.tts import MockTTSProvider
from tests.conftest import make_wav

TARGET = "Three thin fish swim in the sea."


class BoomTTS(TTSProvider):
    name = "boom"

    async def voices(self):
        raise ProviderUnavailable("boom", "服务端连接被拒绝", "tts_unavailable")

    async def synthesize(self, text, voice, rate):
        raise ProviderUnavailable("boom", "服务端连接被拒绝", "tts_unavailable")

    def capabilities(self):
        return {"provider": "boom", "verified": False}


class TimeoutASR(ASRProvider):
    name = "slow"

    async def transcribe(self, pcm, sample_rate):
        raise ProviderUnavailable("slow", "识别超时（>120s）", "asr_timeout")

    def capabilities(self):
        return {"provider": "slow", "verified": False}


class FixedPron(PronunciationProvider):
    name = "fixed"

    async def assess(self, target_text, pcm, sample_rate, audio_meta):
        return PronunciationResult(
            provider="fixed", model="fixed", overall=88.0, accuracy=90.0, fluency=85.0,
            completeness=100.0, words=[], phonemes=[], issues=[],
            confidence={"level": "high", "reasons": []}, reliable=True,
            disclosures={"note": "测试替身"}, raw={},
        )

    def capabilities(self):
        return {"provider": "fixed", "verified": False}


class BrokenPron(PronunciationProvider):
    name = "broken"

    async def assess(self, target_text, pcm, sample_rate, audio_meta):
        raise ProviderUnavailable("broken", "评测服务返回 500", "pronunciation_unavailable")

    def capabilities(self):
        return {"provider": "broken", "verified": False}


# ---------------------------------------------------------------- 正常路径

class TestHappyPath:
    def test_health_reports_three_capabilities(self, client):
        j = client.get("/api/health").json()
        assert j["status"] == "ok"
        assert {"tts", "asr", "pronunciation"} <= set(j)

    def test_tts_voices_and_synthesis(self, client, use_providers):
        use_providers(tts=MockTTSProvider())
        v = client.get("/api/tts/voices").json()
        assert v["count"] >= 2
        r = client.post("/api/tts", json={"text": "hello", "voice": "mock-us", "rate": "slow"})
        assert r.status_code == 200
        j = r.json()
        assert j["audio_format"] == "wav" and j["audio_url"].startswith("/api/tts/audio/")
        assert j["rate"] == "-35%"

    def test_asr_returns_words_and_audio_meta(self, client, use_providers):
        use_providers(asr=MockASRProvider("the red ball"))
        r = client.post("/api/asr", files={"file": ("a.wav", make_wav(1.5), "audio/wav")})
        assert r.status_code == 200
        j = r.json()
        assert j["text"] == "the red ball" and len(j["words"]) == 3
        assert j["audio"]["container"] == "wav" and len(j["audio"]["sha256"]) == 64
        assert j["duplicate"] is False

    def test_practice_returns_both_parts_separately(self, client, use_providers):
        use_providers(asr=MockASRProvider("three thin fish swim in the sea"), pron=FixedPron())
        r = client.post("/api/practice",
                        files={"file": ("a.wav", make_wav(2.0), "audio/wav")},
                        data={"target_text": TARGET})
        assert r.status_code == 200
        j = r.json()
        assert j["asr"]["text"].startswith("three")
        assert j["pronunciation"]["overall"] == 88.0
        assert "两次独立调用" in j["note"]
        assert j["record_id"]

    def test_records_endpoint_lists_saved_practice(self, client, use_providers):
        use_providers(asr=MockASRProvider("hi there"), pron=FixedPron())
        client.post("/api/practice",
                    files={"file": ("a.wav", make_wav(1.2), "audio/wav")},
                    data={"target_text": "hi there"})
        j = client.get("/api/records?limit=5").json()
        assert j["count"] >= 1 and j["records"][0]["overall"] == 88.0


# ---------------------------------------------------------------- 10 项异常

class TestAbnormal:
    def test_01_missing_api_key_reported_as_not_configured(self, client, use_providers):
        from app.providers.pronunciation import IflytekPronunciationProvider

        use_providers(pron=IflytekPronunciationProvider())
        r = client.post("/api/pronunciation",
                        files={"file": ("a.wav", make_wav(1.5), "audio/wav")},
                        data={"target_text": TARGET})
        assert r.status_code == 503
        err = r.json()["error"]
        assert err["code"] == "not_configured" and err["capability"] == "pronunciation"
        assert "T5_IFLYTEK" in err["message"]

    def test_02_tts_service_down_returns_503_and_names_capability(self, client, use_providers):
        use_providers(tts=BoomTTS())
        r = client.post("/api/tts", json={"text": "hello", "voice": "x", "rate": "normal"})
        assert r.status_code == 503
        assert r.json()["error"]["capability"] == "tts"

    def test_03_empty_audio_rejected(self, client, use_providers):
        use_providers(asr=MockASRProvider("x"))
        r = client.post("/api/asr", files={"file": ("empty.wav", b"", "audio/wav")})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "empty_audio"

    def test_04_wrong_format_rejected(self, client, use_providers):
        use_providers(asr=MockASRProvider("x"))
        r = client.post("/api/asr", files={"file": ("x.txt", b"hello" * 200, "text/plain")})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "unsupported_format"

    def test_05_audio_too_long_rejected(self, client, use_providers, monkeypatch):
        monkeypatch.setattr(settings, "max_audio_seconds", 1.0, raising=False)
        use_providers(asr=MockASRProvider("x"))
        r = client.post("/api/asr", files={"file": ("a.wav", make_wav(2.0), "audio/wav")})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "audio_too_long"

    def test_06_interrupted_recording_too_short_rejected(self, client, use_providers):
        use_providers(asr=MockASRProvider("x"))
        r = client.post("/api/asr", files={"file": ("a.wav", make_wav(0.05), "audio/wav")})
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "audio_too_short"

    def test_07_network_timeout_reported_as_asr_timeout(self, client, use_providers):
        use_providers(asr=TimeoutASR())
        r = client.post("/api/asr", files={"file": ("a.wav", make_wav(1.5), "audio/wav")})
        assert r.status_code == 503
        err = r.json()["error"]
        assert err["code"] == "asr_timeout" and err["capability"] == "asr"

    def test_08_asr_ok_but_pronunciation_failed(self, client, use_providers):
        use_providers(asr=MockASRProvider("three thin fish swim in the sea"), pron=BrokenPron())
        r = client.post("/api/practice",
                        files={"file": ("a.wav", make_wav(2.0), "audio/wav")},
                        data={"target_text": TARGET})
        assert r.status_code == 200
        j = r.json()
        assert j["asr"]["text"].startswith("three")       # 识别结果照常展示
        assert j["pronunciation"]["overall"] is None       # 评测失败不编分数
        assert j["pronunciation"]["reliable"] is False
        assert any("评测服务" in i for i in j["pronunciation"]["issues"])

    def test_09_pronunciation_ok_but_asr_failed(self, client, use_providers):
        use_providers(asr=TimeoutASR(), pron=FixedPron())
        r = client.post("/api/practice",
                        files={"file": ("a.wav", make_wav(2.0), "audio/wav")},
                        data={"target_text": TARGET})
        assert r.status_code == 200
        j = r.json()
        assert j["asr"]["status"] == "failed" and j["asr"]["text"] == ""
        assert j["pronunciation"]["overall"] == 88.0
        assert "超时" in j["asr"]["status_reason"]

    def test_10_duplicate_submission_returns_same_result(self, client, use_providers):
        use_providers(asr=MockASRProvider("three thin fish"), pron=FixedPron())
        wav = make_wav(1.8)
        first = client.post("/api/asr", files={"file": ("a.wav", wav, "audio/wav")}).json()
        second = client.post("/api/asr", files={"file": ("b.wav", wav, "audio/wav")}).json()
        assert first["duplicate"] is False and second["duplicate"] is True
        assert first["text"] == second["text"]

    def test_11_both_failed_returns_503_with_both_codes(self, client, use_providers):
        use_providers(asr=TimeoutASR(), pron=BrokenPron())
        r = client.post("/api/practice",
                        files={"file": ("a.wav", make_wav(2.0), "audio/wav")},
                        data={"target_text": TARGET})
        assert r.status_code == 503
        err = r.json()["error"]
        assert err["code"] == "both_failed"
        assert "asr_timeout" in err["message"] and "pronunciation_unavailable" in err["message"]


# ---------------------------------------------------------------- 静态资源与边界

class TestStaticAndGuards:
    def test_audio_file_not_found(self, client):
        r = client.get("/api/tts/audio/nonexistent-xyz.mp3")
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "audio_not_found"

    def test_audio_path_traversal_blocked(self, client):
        r = client.get("/api/tts/audio/..%2F..%2Fapp%2Fconfig.py")
        assert r.status_code == 404

    def test_missing_target_text_rejected_by_validation(self, client, use_providers):
        use_providers(pron=FixedPron())
        r = client.post("/api/pronunciation", files={"file": ("a.wav", make_wav(1.5), "audio/wav")})
        assert r.status_code == 422

    def test_index_page_served(self, client):
        r = client.get("/")
        assert r.status_code == 200 and "跟读" in r.text
