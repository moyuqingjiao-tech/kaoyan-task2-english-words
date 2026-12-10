"""请求/响应模型（Pydantic v2）。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    voice: str = "en-US-AriaNeural"
    rate: str = "normal"


class TTSResponse(BaseModel):
    provider: str
    model: str
    voice: str
    locale: str
    rate: str
    audio_format: str
    chars: int
    latency_ms: int
    filename: str
    audio_url: str
    text: str


class AudioMeta(BaseModel):
    duration: float
    container: str
    sample_rate: int
    channels: int
    snr_db: float | None = None
    sha256: str
    warnings: list[str] = Field(default_factory=list)


class ASRResponse(BaseModel):
    provider: str
    model: str
    language: str
    text: str
    status: str
    status_reason: str
    avg_confidence: float | None
    words: list[dict[str, Any]]
    latency_ms: int
    audio: AudioMeta
    duplicate: bool = False


class WordScore(BaseModel):
    index: int
    word: str
    status: str
    score: float | None
    recognized: str | None
    confidence: float | None
    start: float | None
    end: float | None
    issue: str | None = None
    phoneme_hint: dict[str, Any] | None = None


class PronunciationResponse(BaseModel):
    provider: str
    model: str
    overall: float | None
    accuracy: float | None
    fluency: float | None
    completeness: float | None
    words: list[WordScore]
    phonemes: list[dict[str, Any]]
    issues: list[str]
    confidence: dict[str, Any]
    reliable: bool
    disclosures: dict[str, Any]
    raw: dict[str, Any]
    latency_ms: int
    audio: AudioMeta
    duplicate: bool = False


class PracticeResponse(BaseModel):
    """ASR 与发音评测分别调用、分别返回，前端分别展示。"""

    target_text: str
    asr: ASRResponse
    pronunciation: PronunciationResponse
    record_id: str
    note: str = (
        "识别文本与发音评分来自两次独立调用，识别对了不代表发音好；"
        "请以 pronunciation 部分的分项与逐词结果为准。"
    )


class ErrorDetail(BaseModel):
    code: str
    capability: str
    provider: str | None = None
    message: str
    hint: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str
    tts: dict[str, Any]
    asr: dict[str, Any]
    pronunciation: dict[str, Any]
