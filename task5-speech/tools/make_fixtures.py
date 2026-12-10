"""生成测试夹具（合成音，非真人）。

为什么要「整句合成、只改一个词」：
第一版是逐词合成拼接，结果每个词都变成独立小句（大写、降调、带逗号），
whisper 对它们的置信度掉到 0.4，标准朗读反被扣分；而替换词的版本因为语流更顺，
总分反而比标准版高（88.4 > 87.8），直接违反验收标准 D。
改成整句合成后，正确版与错误版除那一个词外音频来源、语速、音色完全一致，
分数差异只能归因于那一个词。

仍是合成音，不是真人录音：manifest 里 synthetic=true，报告里如实标注。
"""
from __future__ import annotations

import asyncio
import json
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import edge_tts  # noqa: E402

from app.audio import decode_audio  # noqa: E402

SR = 16000
FIX = Path(__file__).resolve().parent.parent / "samples" / "fixtures"
FIX.mkdir(parents=True, exist_ok=True)
CACHE = FIX / "sentence-cache"
CACHE.mkdir(exist_ok=True)
HEAD_TRIM, TAIL_TRIM = 0.10, 0.12

SENTENCES = {
    "A": "Three thin fish swim in the sea.",
    "B": "I like red flowers.",
    "C": "The boy reads a book.",
    "D": "My mother makes breakfast.",
    "E": "I want to play with my friends.",
    "F": "Victor and Vera visit very wet villages.",
    "LONG": "I want to learn English every day and I read books with my mother after dinner.",
}

# case -> 说明；text 为实际朗读文本（与目标句不同即为"故意读错/漏读"）
CASES: dict[str, dict] = {
    "A_clear":            dict(key="A", voice="en-US-AriaNeural", rate="+0%", snr=None),
    "A_slow":             dict(key="A", voice="en-US-AriaNeural", rate="-35%", snr=None,
                               expect="慢速朗读（应判为合格，流利度可略降）"),
    "A_accent_in":        dict(key="A", voice="en-IN-NeerjaNeural", rate="+0%", snr=None,
                               expect="非母语口音（不应只因口音判低分）"),
    "A_accent_au":        dict(key="A", voice="en-AU-NatashaNeural", rate="+0%", snr=None,
                               expect="澳音朗读（应判为合格）"),
    "A_wrong_three_tree": dict(key="A", text="Tree thin fish swim in the sea.",
                               voice="en-US-AriaNeural", rate="+0%", snr=None,
                               expect="three 读成 tree（/θ/→/t/）"),
    "A_wrong_thin_sink":  dict(key="A", text="Three sink fish swim in the sea.",
                               voice="en-US-AriaNeural", rate="+0%", snr=None,
                               expect="thin 读成 sink（/θ/→/s/）"),
    "A_missing_swim":     dict(key="A", text="Three thin fish in the sea.",
                               voice="en-US-AriaNeural", rate="+0%", snr=None,
                               expect="漏读 swim"),
    "A_noisy_snr8":       dict(key="A", voice="en-US-AriaNeural", rate="+0%", snr=8,
                               expect="清晰朗读 + 8dB 白噪声（应降级不给高分）"),
    "B_clear":            dict(key="B", voice="en-US-AriaNeural", rate="+0%", snr=None),
    "C_clear":            dict(key="C", voice="en-US-GuyNeural", rate="+0%", snr=None),
    "D_clear":            dict(key="D", voice="en-GB-SoniaNeural", rate="+0%", snr=None),
    "E_clear":            dict(key="E", voice="en-US-AriaNeural", rate="+0%", snr=None),
    "F_clear":            dict(key="F", voice="en-US-AriaNeural", rate="+0%", snr=None),
    "F_wrong_very_wery":  dict(key="F", text="Victor and Vera visit wery wet villages.",
                               voice="en-US-AriaNeural", rate="+0%", snr=None,
                               expect="very 读成 wery（/v/→/w/）"),
    "LONG_clear":         dict(key="LONG", voice="en-US-AriaNeural", rate="+0%", snr=None),
    "LONG_noisy_snr10":   dict(key="LONG", voice="en-US-AriaNeural", rate="+0%", snr=10,
                               expect="长句 + 10dB 白噪声"),
}


async def synth_sentence(text: str, voice: str, rate: str) -> np.ndarray:
    """整句合成（带磁盘缓存），只裁掉首尾静音，保留句内自然停顿。"""
    key = f"{voice}_{rate.replace('%', '').replace('+', 'p').replace('-', 'm')}_{abs(hash(text)) % (10**10)}.mp3"
    path = CACHE / key
    if not path.exists():
        comm = edge_tts.Communicate(text, voice, rate=rate)
        audio = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        if len(audio) < 1000:
            raise RuntimeError(f"合成失败：{text!r} -> {len(audio)} 字节")
        path.write_bytes(bytes(audio))
    pcm = decode_audio(path.read_bytes()).pcm
    return trim_edges(pcm)


def trim_edges(pcm: np.ndarray) -> np.ndarray:
    env = np.abs(pcm)
    peak = float(env.max()) if pcm.size else 0.0
    if peak <= 1e-6:
        return pcm
    thr = max(peak * 0.02, 0.004)
    idx = np.flatnonzero(env > thr)
    if idx.size == 0:
        return pcm
    start = max(int(idx[0]) - int(SR * HEAD_TRIM), 0)
    end = min(int(idx[-1]) + int(SR * TAIL_TRIM), pcm.size)
    return pcm[start:end]


def add_noise(pcm: np.ndarray, snr_db: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    speech_rms = float(np.sqrt(np.mean(pcm.astype(np.float64) ** 2)))
    noise = rng.normal(0, 1, pcm.size)
    noise_rms = float(np.sqrt(np.mean(noise ** 2)))
    target = speech_rms / (10 ** (snr_db / 20))
    return np.clip(pcm + noise * (target / noise_rms), -1.0, 1.0).astype(np.float32)


def write_wav(path: Path, pcm: np.ndarray) -> None:
    int16 = (np.clip(pcm, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(int16.tobytes())


async def build_case(name: str, spec: dict) -> dict:
    target = SENTENCES[spec["key"]]
    spoken = spec.get("text", target)
    pcm = await synth_sentence(spoken, spec["voice"], spec["rate"])
    if spec["snr"]:
        pcm = add_noise(pcm, spec["snr"])
    path = FIX / f"{name}.wav"
    write_wav(path, pcm)
    duration = round(pcm.size / SR, 2)
    expect = spec.get("expect") or "标准朗读（应判为合格）"
    print(f"  {name:22s} {duration:5.2f}s  预期：{expect}")
    return {
        "case": name,
        "synthetic": True,
        "target_text": target,
        "spoken_text": spoken,
        "is_modified": spoken != target,
        "voice": spec["voice"],
        "rate": spec["rate"],
        "noise_snr_db": spec["snr"],
        "duration_sec": duration,
        "file": path.name,
        "expected_issue": expect,
    }


async def main() -> None:
    print("整句合成夹具：")
    manifest = [await build_case(n, s) for n, s in CASES.items()]
    (FIX / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n共 {len(manifest)} 个夹具 -> {FIX / 'manifest.json'}")
    print("注意：全部为合成音（synthetic=true），真人录音仍待补。")


if __name__ == "__main__":
    asyncio.run(main())
