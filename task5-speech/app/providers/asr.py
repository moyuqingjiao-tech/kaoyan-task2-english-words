"""ASR Provider 实现。

主通道：faster-whisper（CTranslate2 版 Whisper，本地 CPU，免密钥）
  - 使用官方发布的 tiny.en 权重，不训练任何模型
  - 返回词级时间戳与逐词置信度，这是发音评测能算流利度的基础
Mock 通道仅供单元测试。
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import numpy as np

from ..config import settings
from .base import ASRProvider, ASRResult, ASRWord, ProviderUnavailable


class WhisperASRProvider(ASRProvider):
    name = "whisper"
    _model: Any = None
    _lock = threading.Lock()

    def _get_model(self):
        if WhisperASRProvider._model is None:
            from faster_whisper import WhisperModel

            try:
                WhisperASRProvider._model = WhisperModel(
                    settings.whisper_model,
                    device=settings.whisper_device,
                    compute_type=settings.whisper_compute_type,
                    download_root=str(settings.models_dir),
                )
            except Exception as exc:
                raise ProviderUnavailable(
                    self.name,
                    f"模型加载失败（{settings.whisper_model}）：{type(exc).__name__}: {exc}",
                    "asr_unavailable",
                ) from exc
        return WhisperASRProvider._model

    def _transcribe_sync(self, pcm: np.ndarray, sr: int) -> tuple[str, list[ASRWord]]:
        model = self._get_model()
        audio = pcm.astype(np.float32)
        if sr != 16000:  # 兜底：模型只吃 16k
            raise ProviderUnavailable(self.name, f"内部采样率错误：{sr} != 16000", "asr_unavailable")
        with self._lock:  # CTranslate2 模型不是线程安全的，串行执行
            segments, _info = model.transcribe(
                audio, language="en", beam_size=1, word_timestamps=True,
                vad_filter=True, condition_on_previous_text=False,
            )
            words: list[ASRWord] = []
            texts: list[str] = []
            for seg in segments:
                texts.append(seg.text.strip())
                for w in seg.words or []:
                    token = w.word.strip()
                    if token:
                        words.append(
                            ASRWord(word=token, start=float(w.start), end=float(w.end),
                                    probability=float(w.probability))
                        )
        return " ".join(t for t in texts if t).strip(), words

    async def transcribe(self, pcm: np.ndarray, sample_rate: int) -> ASRResult:
        if pcm.size == 0:
            raise ProviderUnavailable(self.name, "音频为空", "empty_audio")
        t0 = time.time()
        try:
            text, words = await asyncio.wait_for(
                asyncio.to_thread(self._transcribe_sync, pcm, sample_rate),
                timeout=settings.asr_timeout,
            )
        except TimeoutError as exc:
            raise ProviderUnavailable(
                self.name, f"识别超时（>{settings.asr_timeout}s）", "asr_timeout"
            ) from exc
        avg = round(float(np.mean([w.probability for w in words])), 3) if words else None

        status, reason = "ok", ""
        if not text:
            status = "no_speech"
            reason = "未识别到任何语音内容（可能是静音、噪声或音量过低）"
        elif avg is not None and avg < settings.asr_low_confidence:
            status = "low_confidence"
            reason = f"识别成功但平均置信度偏低（{avg} < {settings.asr_low_confidence}），请靠近麦克风重录"

        return ASRResult(
            text=text, words=words, provider=self.name, model=f"faster-whisper/{settings.whisper_model}",
            language="en", duration=round(pcm.size / sample_rate, 2), avg_confidence=avg,
            latency_ms=int((time.time() - t0) * 1000), status=status, status_reason=reason,
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "model": f"faster-whisper/{settings.whisper_model}",
            "verified": True,
            "requires_api_key": False,
            "offline": True,
            "word_timestamps": True,
            "word_confidence": True,
            "languages": ["en"],
            "limitations": [
                "tiny.en 体积小、速度快，但嘈杂环境与重口音下的准确率低于 large 模型",
                "只加载英文模型，不支持多语种混说",
                "首次调用需下载约 75MB 权重（本机已缓存）",
            ],
            "docs": "https://github.com/SYSTRAN/faster-whisper",
        }


class MockASRProvider(ASRProvider):
    """单元测试用：按预设返回结果，不用于验收。"""

    name = "mock"

    def __init__(self, text: str = "the red ball is on the table",
                 probabilities: list[float] | None = None) -> None:
        self._text = text
        self._probs = probabilities

    async def transcribe(self, pcm: np.ndarray, sample_rate: int) -> ASRResult:
        tokens = self._text.split()
        n = max(len(tokens), 1)
        step = max(pcm.size / sample_rate / n, 0.05)
        words = [
            ASRWord(
                word=tok,
                start=round(i * step, 2),
                end=round((i + 0.9) * step, 2),
                probability=(self._probs[i] if self._probs and i < len(self._probs) else 0.95),
            )
            for i, tok in enumerate(tokens)
        ]
        avg = round(float(np.mean([w.probability for w in words])), 3) if words else None
        return ASRResult(
            text=self._text, words=words, provider=self.name, model="mock", language="en",
            duration=round(pcm.size / sample_rate, 2), avg_confidence=avg, latency_ms=1,
            status="ok" if self._text else "no_speech",
            status_reason="" if self._text else "未识别到任何语音内容",
        )

    def capabilities(self) -> dict[str, Any]:
        return {"provider": self.name, "verified": False, "is_mock": True,
                "note": "仅用于单元测试，不调用任何真实服务"}
