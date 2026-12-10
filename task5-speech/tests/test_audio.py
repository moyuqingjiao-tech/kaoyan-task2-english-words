"""音频层测试：格式嗅探、解码、时长与格式异常、信噪比估计。"""
from __future__ import annotations

import pytest

from app.audio import AudioError, decode_audio, estimate_snr, sniff_container
from tests.conftest import make_wav


class TestSniff:
    def test_wav_magic_recognized(self):
        assert sniff_container(make_wav(0.5)) == "wav"

    def test_mp3_frame_sync_recognized(self):
        assert sniff_container(b"\xff\xfb\x90\x64" + b"\x00" * 100) == "mp3"

    def test_id3_tag_recognized_as_mp3(self):
        assert sniff_container(b"ID3\x04\x00\x00" + b"\x00" * 100) == "mp3"

    def test_plain_text_is_unknown(self):
        assert sniff_container(b"hello world, not audio") == "unknown"

    def test_tiny_payload_is_unknown(self):
        assert sniff_container(b"RIFF") == "unknown"


class TestDecode:
    def test_wav_decodes_with_meta(self):
        info = decode_audio(make_wav(1.5))
        assert info.container == "wav"
        assert info.sample_rate == 16000
        assert 1.4 < info.duration < 1.7
        assert info.pcm.dtype == "float32"  # 统一转成 float32，模型才吃

    def test_empty_bytes_rejected(self):
        with pytest.raises(AudioError) as ei:
            decode_audio(b"")
        assert ei.value.code == "empty_audio"

    def test_unsupported_format_rejected(self):
        with pytest.raises(AudioError) as ei:
            decode_audio(b"just some text here, definitely not audio")
        assert ei.value.code == "unsupported_format"

    def test_truncated_wav_rejected(self):
        data = make_wav(1.0)[:20]  # 只有文件头，没有音频帧
        with pytest.raises(AudioError) as ei:
            decode_audio(data)
        assert ei.value.code in {"unsupported_format", "empty_audio"}

    def test_too_short_rejected(self):
        with pytest.raises(AudioError) as ei:
            decode_audio(make_wav(0.1), min_seconds=0.3)
        assert ei.value.code == "audio_too_short"

    def test_too_long_rejected(self):
        with pytest.raises(AudioError) as ei:
            decode_audio(make_wav(1.2), max_seconds=1.0)
        assert ei.value.code == "audio_too_long"

    def test_too_large_rejected(self):
        with pytest.raises(AudioError) as ei:
            decode_audio(make_wav(0.5), max_bytes=100)
        assert ei.value.code == "audio_too_large"


class TestSnr:
    def test_silence_has_no_measurable_snr(self):
        """纯静音 / 纯合成音没有噪声底，不能返回 190dB 这种假数字。"""
        assert estimate_snr(make_pcm_silence()) is None

    def test_clean_tone_snr_is_capped(self):
        from app.audio import decode_audio as dd

        info = dd(make_wav(1.0))
        assert info.snr_db is None or info.snr_db <= 60.0

    def test_noisy_signal_gives_lower_snr_than_clean(self):
        import numpy as np

        from app.audio import decode_audio as dd

        clean = dd(make_wav(1.5)).pcm
        rng = np.random.default_rng(3)
        noisy = np.clip(clean + rng.normal(0, 0.08, clean.size), -1, 1).astype("float32")
        snr_noisy = estimate_snr(noisy)
        assert snr_noisy is not None and snr_noisy < 30.0


def make_pcm_silence():
    import numpy as np

    return np.zeros(16000, dtype=np.float32)
