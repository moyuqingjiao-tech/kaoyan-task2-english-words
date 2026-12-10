"""测试公共夹具：合成 wav 字节、切换 Provider、清理缓存。"""
from __future__ import annotations

import io
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.providers import reset_providers  # noqa: E402
from app.routers import speech as speech_router  # noqa: E402


def make_wav(seconds: float = 1.5, freq: float = 220.0, sr: int = 16000,
             amplitude: float = 0.25, silence: bool = False) -> bytes:
    """生成一段正弦波 wav（不冒充语音，只用于测音频处理链路）。"""
    n = int(sr * seconds)
    if silence:
        pcm = np.zeros(n, dtype=np.int16)
    else:
        t = np.arange(n) / sr
        pcm = (amplitude * np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch, tmp_path):
    """每个用例前后都复位：单例 Provider、重复提交缓存、超时/时长配置。

    还要把 reports / recordings 指到临时目录：测试会调用 /api/practice，
    若和交付数据共用目录，假的练习记录会混进交付的 practice-records.jsonl
    （截图里真的出现过 hi there 这类测试残留，属于必须避免的污染）。
    """
    reset_providers()
    speech_router._CACHE.clear()
    monkeypatch.setattr(settings, "max_audio_seconds", 10.0, raising=False)
    monkeypatch.setattr(settings, "min_audio_seconds", 0.30, raising=False)
    monkeypatch.setattr(settings, "reports_dir", tmp_path / "reports", raising=False)
    monkeypatch.setattr(settings, "recordings_dir", tmp_path / "recordings", raising=False)
    monkeypatch.setattr(settings, "samples_dir", tmp_path / "samples", raising=False)
    for sub in ("reports", "recordings", "samples"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    yield
    reset_providers()
    speech_router._CACHE.clear()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


@pytest.fixture
def use_providers(monkeypatch):
    """把路由层用到的三个工厂换成测试替身。"""

    def _apply(tts=None, asr=None, pron=None):
        if tts is not None:
            monkeypatch.setattr(speech_router, "get_tts_provider", lambda: tts)
        if asr is not None:
            monkeypatch.setattr(speech_router, "get_asr_provider", lambda: asr)
        if pron is not None:
            monkeypatch.setattr(speech_router, "get_pronunciation_provider", lambda: pron)

    return _apply
