"""集成测试：真实 Provider 串起来跑一遍（TTS → 解码 → ASR → 发音评测）。

标记为 slow：会真的调用 edge-tts 与本地 whisper 模型，约 5–15 秒。
运行：pytest -m slow
"""
from __future__ import annotations

import pytest

from app.audio import decode_audio
from app.providers import get_asr_provider, get_pronunciation_provider, get_tts_provider
from app.textutils import tokenize

pytestmark = pytest.mark.slow


@pytest.mark.asyncio
async def test_real_tts_to_real_asr_roundtrip():
    text = "I like red flowers."
    tts = get_tts_provider()
    out = await tts.synthesize(text, "en-US-AriaNeural", "normal")
    assert out.audio_format == "mp3" and len(out.audio) > 5000

    info = decode_audio(out.audio)
    assert 1.0 < info.duration < 6.0

    asr = get_asr_provider()
    result = await asr.transcribe(info.pcm, info.sample_rate)
    assert result.status == "ok"
    assert result.text, "真实识别不应返回空文本"
    overlap = set(tokenize(result.text)) & set(tokenize(text))
    assert len(overlap) >= 3, f"识别结果与目标句重合度过低：{result.text!r}"


@pytest.mark.asyncio
async def test_real_pronunciation_pipeline_scores_clear_speech():
    text = "The boy reads a book."
    out = await get_tts_provider().synthesize(text, "en-GB-SoniaNeural", "normal")
    info = decode_audio(out.audio)
    pron = get_pronunciation_provider()
    r = await pron.assess(text, info.pcm, info.sample_rate,
                          {"duration": info.duration, "snr_db": info.snr_db})
    assert r.overall is not None and r.overall >= 80.0, "标准合成音不该得低分"
    assert r.completeness >= 80.0
    assert r.disclosures["is_third_party_scoring_service"] is False
