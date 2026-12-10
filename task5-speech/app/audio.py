"""音频解码、格式判定与质量测量。

本机没有 ffmpeg，也不依赖系统编解码器：统一用 PyAV 解码成 16k 单声道 float32。
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import av
import numpy as np


class AudioError(Exception):
    """音频不可用（空文件 / 格式不支持 / 时长越界）。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class AudioInfo:
    pcm: np.ndarray
    sample_rate: int
    duration: float
    container: str
    channels: int
    snr_db: float | None = None
    warnings: list[str] = field(default_factory=list)


_WAV_MAGIC = (b"RIFF", )
_CONTAINER_HINTS = (
    (b"ID3", "mp3"),
    (b"OggS", "ogg"),
    (b"fLaC", "flac"),
)


def sniff_container(data: bytes) -> str:
    """只认魔数，不信任文件名后缀（防止 .mp3 里塞 wav 之类）。"""
    if len(data) < 12:
        return "unknown"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == _WAV_MAGIC[0]:
        return "wav"
    for magic, name in _CONTAINER_HINTS:
        if data.startswith(magic):
            return name
    if data[:4] == b"fLaC":
        return "flac"
    # mp3 帧同步 11 位全 1
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return "mp3"
    if data[4:8] == b"ftyp":
        return "m4a"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "webm"
    return "unknown"


def estimate_snr(pcm: np.ndarray, frame_ms: int = 30, sr: int = 16000) -> float | None:
    """用帧能量分位数粗估信噪比：5% 分位当噪声底，95% 分位当语音峰值。

    这是**粗估**，不是标准 SNR 测量：
    - 纯合成音没有噪声底，噪声 RMS 接近 0，直接算会得到 190dB 这种荒谬值，
      所以噪声底低于 1e-4 时返回 None（表示「测不出噪声」），不返回假数字；
    - 结果封顶 60dB，避免把"极干净"写成天文数字；
    - 实测：人工加入 8dB 白噪声的夹具，本方法估出约 13dB，偏差较大，
      只用于「是否噪声过大」的分档，不能当精确值引用。
    """
    if pcm.size == 0:
        return None
    n = max(int(sr * frame_ms / 1000), 1)
    frames = pcm[: pcm.size - pcm.size % n].reshape(-1, n)
    if frames.size == 0:
        return None
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-12)
    noise = float(np.percentile(rms, 5))
    speech = float(np.percentile(rms, 95))
    if speech <= 1e-6 or noise < 1e-4:
        return None
    snr = 20 * float(np.log10(speech / noise))
    return round(min(max(snr, 0.0), 60.0), 1)


def decode_audio(
    data: bytes,
    *,
    target_sr: int = 16000,
    min_seconds: float = 0.30,
    max_seconds: float = 60.0,
    max_bytes: int = 25 * 1024 * 1024,
) -> AudioInfo:
    if not data:
        raise AudioError("empty_audio", "音频内容为空，没有收到任何字节")
    if len(data) > max_bytes:
        raise AudioError(
            "audio_too_large", f"音频超过体积上限（{len(data)} 字节 > {max_bytes} 字节）"
        )

    container = sniff_container(data)
    if container == "unknown":
        raise AudioError(
            "unsupported_format",
            "无法识别的音频格式（支持 wav / mp3 / ogg / flac / m4a / webm）",
        )

    try:
        with av.open(io.BytesIO(data), mode="r") as c:
            if not c.streams.audio:
                raise AudioError("unsupported_format", "文件里没有音频轨")
            stream = c.streams.audio[0]
            resampler = av.AudioResampler(format="s16", layout="mono", rate=target_sr)
            chunks: list[np.ndarray] = []
            for frame in c.decode(stream):
                for f in resampler.resample(frame):
                    chunks.append(f.to_ndarray().reshape(-1))
            for f in resampler.resample(None):
                chunks.append(f.to_ndarray().reshape(-1))
            channels = stream.codec_context.channels
    except AudioError:
        raise
    except Exception as exc:  # 解码器抛的任何异常都归为格式错误
        raise AudioError("unsupported_format", f"音频解码失败：{type(exc).__name__}: {exc}") from exc

    if not chunks:
        raise AudioError("empty_audio", "解码后没有拿到任何音频采样，文件可能损坏")

    pcm = np.concatenate(chunks).astype(np.int16)
    duration = pcm.size / target_sr
    if duration < min_seconds:
        raise AudioError("audio_too_short", f"音频过短（{duration:.2f}s < {min_seconds}s）")
    if duration > max_seconds:
        raise AudioError("audio_too_long", f"音频过长（{duration:.2f}s > {max_seconds}s）")

    info = AudioInfo(
        pcm=pcm.astype(np.float32) / 32768.0,
        sample_rate=target_sr,
        duration=round(duration, 2),
        container=container,
        channels=int(channels or 1),
        snr_db=estimate_snr(pcm, sr=target_sr),
    )
    if info.snr_db is not None and info.snr_db < 8.0:
        info.warnings.append(f"信噪比偏低（约 {info.snr_db} dB），识别与评分可靠性会下降")
    return info
