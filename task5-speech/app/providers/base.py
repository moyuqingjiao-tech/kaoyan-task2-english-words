"""三类语音服务的 Provider 抽象。

设计原则（沿用第四关 LLM Provider 的做法）：
1. 每类能力一个基类，换服务商只换实现，路由层不感知。
2. capabilities() 必须如实说明「提供什么 / 不提供什么 / 是否已验证」，
   不允许为了让报告好看而虚报。
3. 未配置密钥或服务不可用时抛 ProviderUnavailable，由路由层翻译成明确的错误响应，
   不允许降级成假数据。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np


class ProviderUnavailable(Exception):
    """服务不可用 / 未配置。code 用于前端区分是哪一项能力失败。"""

    def __init__(self, provider: str, reason: str, code: str = "provider_unavailable") -> None:
        super().__init__(f"{provider}: {reason}")
        self.provider = provider
        self.reason = reason
        self.code = code


@dataclass
class TTSResult:
    audio: bytes
    audio_format: str
    provider: str
    model: str
    voice: str
    locale: str
    rate: str
    text: str
    chars: int
    latency_ms: int
    filename: str = ""


@dataclass
class ASRWord:
    word: str
    start: float
    end: float
    probability: float


@dataclass
class ASRResult:
    text: str
    words: list[ASRWord]
    provider: str
    model: str
    language: str
    duration: float
    avg_confidence: float | None
    latency_ms: int
    status: str = "ok"  # ok / low_confidence / no_speech
    status_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "words": [asdict(w) for w in self.words],
            "provider": self.provider,
            "model": self.model,
            "language": self.language,
            "duration": self.duration,
            "avg_confidence": self.avg_confidence,
            "latency_ms": self.latency_ms,
            "status": self.status,
            "status_reason": self.status_reason,
        }


@dataclass
class WordAssessment:
    index: int
    word: str
    status: str  # correct / unclear / mispronounced / missing / extra
    score: float | None
    recognized: str | None
    confidence: float | None
    start: float | None
    end: float | None
    issue: str | None = None
    phoneme_hint: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PronunciationResult:
    provider: str
    model: str
    overall: float | None
    accuracy: float | None
    fluency: float | None
    completeness: float | None
    words: list[WordAssessment]
    phonemes: list[dict[str, Any]]
    issues: list[str]
    confidence: dict[str, Any]
    reliable: bool
    disclosures: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "overall": self.overall,
            "accuracy": self.accuracy,
            "fluency": self.fluency,
            "completeness": self.completeness,
            "words": [w.to_dict() for w in self.words],
            "phonemes": self.phonemes,
            "issues": self.issues,
            "confidence": self.confidence,
            "reliable": self.reliable,
            "disclosures": self.disclosures,
            "raw": self.raw,
            "latency_ms": self.latency_ms,
        }


class TTSProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def synthesize(self, text: str, voice: str, rate: str) -> TTSResult: ...

    @abstractmethod
    def voices(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def capabilities(self) -> dict[str, Any]: ...


class ASRProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def transcribe(self, pcm: np.ndarray, sample_rate: int) -> ASRResult: ...

    @abstractmethod
    def capabilities(self) -> dict[str, Any]: ...


class PronunciationProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def assess(
        self, target_text: str, pcm: np.ndarray, sample_rate: int, audio_meta: dict[str, Any]
    ) -> PronunciationResult: ...

    @abstractmethod
    def capabilities(self) -> dict[str, Any]: ...
