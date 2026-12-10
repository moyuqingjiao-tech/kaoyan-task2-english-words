"""Provider 工厂：按配置装配，换服务商只改环境变量。

单例缓存避免每次请求都重建 whisper 模型 / 重新拉声音列表。
"""
from __future__ import annotations

from ..config import settings
from .asr import MockASRProvider, WhisperASRProvider
from .base import ASRProvider, PronunciationProvider, TTSProvider
from .pronunciation import (
    IflytekPronunciationProvider,
    LocalRulePronunciationProvider,
    TencentSOEProvider,
)
from .tts import EdgeTTSProvider, GoogleTTSProvider, MockTTSProvider

_tts: TTSProvider | None = None
_asr: ASRProvider | None = None
_pron: PronunciationProvider | None = None

_TTS_MAP = {"edge": EdgeTTSProvider, "google": GoogleTTSProvider, "mock": MockTTSProvider}
_ASR_MAP = {"whisper": WhisperASRProvider, "mock": MockASRProvider}
_PRON_MAP = {
    "local_rule": None,  # 需要注入 ASR
    "iflytek": IflytekPronunciationProvider,
    "tencent": TencentSOEProvider,
}


def reset_providers() -> None:
    """测试用：清掉单例，让改配置后立刻生效。"""
    global _tts, _asr, _pron
    _tts = _asr = _pron = None


def get_tts_provider() -> TTSProvider:
    global _tts
    if _tts is None:
        key = settings.tts_provider.lower()
        if key not in _TTS_MAP:
            raise ValueError(f"未知 TTS Provider：{key}，可选 {list(_TTS_MAP)}")
        _tts = _TTS_MAP[key]()
    return _tts


def get_asr_provider() -> ASRProvider:
    global _asr
    if _asr is None:
        key = settings.asr_provider.lower()
        if key not in _ASR_MAP:
            raise ValueError(f"未知 ASR Provider：{key}，可选 {list(_ASR_MAP)}")
        _asr = _ASR_MAP[key]()
    return _asr


def get_pronunciation_provider() -> PronunciationProvider:
    global _pron
    if _pron is None:
        key = settings.pronunciation_provider.lower()
        if key not in _PRON_MAP:
            raise ValueError(f"未知发音评测 Provider：{key}，可选 {list(_PRON_MAP)}")
        cls = _PRON_MAP[key]
        _pron = LocalRulePronunciationProvider(get_asr_provider()) if cls is None else cls()
    return _pron


__all__ = [
    "get_asr_provider",
    "get_pronunciation_provider",
    "get_tts_provider",
    "reset_providers",
    "ASRProvider",
    "PronunciationProvider",
    "TTSProvider",
]
