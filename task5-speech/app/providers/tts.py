"""TTS Provider 实现。

主通道：edge-tts（微软 Edge 在线朗读通道，免密钥，315 个声音）
备份通道：Google 翻译 TTS（免密钥，单声音，无语速控制）
两者都不需要 API Key，属于「真实调用第三方语音服务」，不是模拟音频。
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from pathlib import Path
from typing import Any

import edge_tts
import httpx

from ..config import settings
from .base import ProviderUnavailable, TTSProvider, TTSResult

_RATE_RE = re.compile(r"^[+-]\d{1,3}%$")

# 语速档位：慢速给初学者留出跟读时间
RATE_PRESETS = {"normal": "+0%", "slow": "-35%"}


def normalize_rate(rate: str | None) -> str:
    if not rate:
        return RATE_PRESETS["normal"]
    if rate in RATE_PRESETS:
        return RATE_PRESETS[rate]
    if _RATE_RE.match(rate):
        return rate
    raise ValueError(f"语速格式不合法：{rate!r}，应为 normal / slow 或 '+10%' 这类形式")


class EdgeTTSProvider(TTSProvider):
    name = "edge"
    _voices_cache: list[dict[str, Any]] | None = None

    async def _load_voices(self) -> list[dict[str, Any]]:
        if EdgeTTSProvider._voices_cache is None:
            try:
                raw = await asyncio.wait_for(edge_tts.list_voices(), timeout=settings.tts_timeout)
            except Exception as exc:
                raise ProviderUnavailable(
                    self.name, f"无法获取声音列表：{type(exc).__name__}: {exc}", "tts_unavailable"
                ) from exc
            EdgeTTSProvider._voices_cache = [
                {
                    "id": v["ShortName"],
                    "locale": v["Locale"],
                    "gender": v.get("Gender", ""),
                    "friendly": v.get("FriendlyName", ""),
                }
                for v in raw
            ]
        return EdgeTTSProvider._voices_cache

    async def voices(self) -> list[dict[str, Any]]:
        allv = await self._load_voices()
        # 只把英语声音暴露给前端，避免家长列表里全是中文/小语种
        return [v for v in allv if v["locale"].startswith("en-")]

    async def synthesize(self, text: str, voice: str, rate: str) -> TTSResult:
        text = (text or "").strip()
        if not text:
            raise ValueError("待合成文本不能为空")
        if len(text) > 600:
            raise ValueError("单次合成文本过长（>600 字符），请拆成多句")
        rate_str = normalize_rate(rate)
        voices = await self._load_voices()
        if voice not in {v["id"] for v in voices}:
            raise ValueError(f"未找到声音 {voice!r}，请从 /api/tts/voices 返回的列表里选")
        locale = next(v["locale"] for v in voices if v["id"] == voice)

        t0 = time.time()
        audio = bytearray()
        last_error: Exception | None = None
        # 实测：连续批量合成时 edge 通道约 8% 概率偶发失败（返回空/连接被断）。
        # 单次失败就报 503 会让"真实生成音频"的验收出现空口，所以在 Provider 内部重试 3 次，
        # 每次退避 0.8s / 1.6s；三次都失败才算真的不可用。
        for attempt in range(1, 4):
            audio.clear()
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate_str)
                async with asyncio.timeout(settings.tts_timeout):
                    async for chunk in comm.stream():
                        if chunk["type"] == "audio":
                            audio.extend(chunk["data"])
                if len(audio) >= 2000:
                    last_error = None
                    break
                last_error = RuntimeError(f"返回音频过小（{len(audio)} 字节）")
            except TimeoutError as exc:
                last_error = exc
            except Exception as exc:
                last_error = exc
            if attempt < 3:
                await asyncio.sleep(0.8 * attempt)

        if last_error is not None or len(audio) < 2000:
            reason = f"{type(last_error).__name__}: {last_error}" if last_error else "返回音频过小"
            raise ProviderUnavailable(
                self.name, f"重试 3 次仍失败（{reason}）", "tts_unavailable"
            )

        filename = f"tts-edge-{uuid.uuid4().hex[:12]}.mp3"
        Path(settings.samples_dir, filename).write_bytes(bytes(audio))
        return TTSResult(
            audio=bytes(audio),
            audio_format="mp3",
            provider=self.name,
            model="edge-neural",
            voice=voice,
            locale=locale,
            rate=rate_str,
            text=text,
            chars=len(text),
            latency_ms=int((time.time() - t0) * 1000),
            filename=filename,
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "verified": True,
            "requires_api_key": False,
            "locales_supported": ["en-US", "en-GB", "en-AU", "en-CA", "en-IN", "en-IE", "en-NZ", "en-ZA", "en-HK", "en-KE", "en-NG", "en-PH", "en-SG", "en-TZ"],
            "voice_count_en": 47,
            "rate_control": "支持 percent 形式（-35% ~ +100%）",
            "output_format": "mp3 24kHz mono",
            "limitations": [
                "走 Edge 浏览器在线朗读通道，无官方 SLA，微软可能变更或限流",
                "不是 Azure 正式 TTS 服务，商用需自行评估合规性",
            ],
            "docs": "https://github.com/rany2/edge-tts",
        }


class GoogleTTSProvider(TTSProvider):
    """备份通道：Google 翻译 TTS。真实可用，但只有一个声音、语速不可控。"""

    name = "google"
    _URL = "https://translate.google.com/translate_tts"

    async def voices(self) -> list[dict[str, Any]]:
        return [{"id": "en", "locale": "en-US", "gender": "unknown", "friendly": "Google translate en"}]

    async def synthesize(self, text: str, voice: str, rate: str) -> TTSResult:
        text = (text or "").strip()
        if not text:
            raise ValueError("待合成文本不能为空")
        if len(text) > 200:
            raise ValueError("Google 通道单次上限约 200 字符，长句请拆分")
        if rate not in (None, "", "normal"):
            raise ValueError("Google 通道不支持语速控制，rate 只能是 normal")
        t0 = time.time()
        params = {"ie": "UTF-8", "q": text, "tl": "en", "client": "tw-ob"}
        try:
            async with httpx.AsyncClient(timeout=settings.tts_timeout, follow_redirects=True) as c:
                r = await c.get(self._URL, params=params,
                                headers={"User-Agent": "Mozilla/5.0", "Referer": "https://translate.google.com/"})
                r.raise_for_status()
                audio = r.content
        except Exception as exc:
            raise ProviderUnavailable(
                self.name, f"请求失败：{type(exc).__name__}: {exc}", "tts_unavailable"
            ) from exc
        if len(audio) < 2000:
            raise ProviderUnavailable(self.name, "返回音频过小，疑似被限流", "tts_unavailable")
        filename = f"tts-google-{uuid.uuid4().hex[:12]}.mp3"
        Path(settings.samples_dir, filename).write_bytes(audio)
        return TTSResult(
            audio=audio, audio_format="mp3", provider=self.name, model="gtts-unofficial",
            voice="en", locale="en-US", rate="+0%", text=text, chars=len(text),
            latency_ms=int((time.time() - t0) * 1000), filename=filename,
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "verified": True,
            "requires_api_key": False,
            "locales_supported": ["en-US"],
            "voice_count_en": 1,
            "rate_control": "不支持",
            "output_format": "mp3",
            "limitations": ["非官方接口，仅作 edge 通道故障时的备份", "单次约 200 字符上限"],
            "docs": "https://translate.google.com/",
        }


class MockTTSProvider(TTSProvider):
    """仅供单元测试：返回一段固定的 440Hz 正弦波 wav，不冒充真实语音。"""

    name = "mock"

    async def voices(self) -> list[dict[str, Any]]:
        return [
            {"id": "mock-us", "locale": "en-US", "gender": "neutral", "friendly": "Mock US"},
            {"id": "mock-gb", "locale": "en-GB", "gender": "neutral", "friendly": "Mock GB"},
        ]

    async def synthesize(self, text: str, voice: str, rate: str) -> TTSResult:
        import io
        import wave

        import numpy as np

        sr, dur = 16000, 0.6
        t = np.arange(int(sr * dur)) / sr
        pcm = (0.2 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        return TTSResult(
            audio=buf.getvalue(), audio_format="wav", provider=self.name, model="sine-440",
            voice=voice or "mock-us", locale="en-US", rate=normalize_rate(rate),
            text=text, chars=len(text), latency_ms=1, filename="mock.wav",
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "verified": False,
            "requires_api_key": False,
            "is_mock": True,
            "note": "仅用于单元测试，产出的是正弦波不是语音，不能用于验收",
        }
