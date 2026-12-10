"""探测离线 ASR：faster-whisper（tiny.en）与 vosk（small-en-us）能否免密钥转写。

本机没有 ffmpeg，PyAV 与 faster-whisper 内置 decode_audio 版本不兼容，
所以统一用 PyAV 自己解码成 16k 单声道 PCM 再喂给两个引擎。
"""
import os, time, json, wave, zipfile, urllib.request

import av
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
MODELS = os.path.join(HERE, "models")
os.makedirs(MODELS, exist_ok=True)


def decode_to_pcm(path, sr=16000):
    """任意音频 -> (float32 单声道 16k 数组)"""
    with av.open(path) as container:
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=sr)
        chunks = []
        for frame in container.decode(stream):
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in resampler.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    pcm = np.concatenate(chunks).astype(np.int16)
    return pcm


def write_wav(path, pcm, sr=16000):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def probe_whisper(pcm, tag):
    from faster_whisper import WhisperModel
    t0 = time.time()
    model = WhisperModel("tiny.en", device="cpu", compute_type="int8", download_root=MODELS)
    load = time.time() - t0
    t1 = time.time()
    segs, info = model.transcribe(pcm.astype(np.float32) / 32768.0, language="en",
                                  beam_size=1, word_timestamps=True)
    segs = list(segs)
    text = " ".join(s.text.strip() for s in segs).strip()
    words = [(w.word, round(w.start, 2), round(w.end, 2), round(w.probability, 3))
             for s in segs for w in (s.words or [])]
    dur = len(pcm) / 16000
    print(f"[whisper/{tag}] 加载 {load:.1f}s 转写 {time.time()-t1:.2f}s 音频 {dur:.1f}s")
    print(f"[whisper/{tag}] 文本: {text!r}")
    print(f"[whisper/{tag}] 词级时间戳 {len(words)} 个 -> {words[:5]}")
    print(f"[whisper/{tag}] 平均词置信度: {sum(w[3] for w in words)/max(len(words),1):.3f}")
    return {"text": text, "words": words, "sec": round(time.time() - t1, 2)}


def probe_vosk(wav):
    import vosk
    zp = os.path.join(MODELS, "vosk-model-small-en-us-0.15.zip")
    d = os.path.join(MODELS, "vosk-model-small-en-us-0.15")
    if not os.path.isdir(d):
        if not os.path.exists(zp):
            print("[vosk] 下载模型 ...")
            urllib.request.urlretrieve(
                "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip", zp)
        with zipfile.ZipFile(zp) as z:
            z.extractall(MODELS)
    vosk.SetLogLevel(-1)
    model = vosk.Model(d)
    rec = vosk.KaldiRecognizer(model, 16000)
    rec.SetWords(True)
    t0 = time.time()
    with open(wav, "rb") as raw:
        raw.read(44)
        rec.AcceptWaveform(raw.read())
    res = json.loads(rec.FinalResult())
    print(f"[vosk] 转写 {time.time()-t0:.2f}s 文本: {res.get('text')!r} 词数 {len(res.get('result', []))}")
    return res


if __name__ == "__main__":
    results = {}
    for tag in ("normal_us", "slow_us", "normal_gb"):
        src = os.path.join(OUT, f"{tag}.mp3")
        pcm = decode_to_pcm(src)
        write_wav(os.path.join(OUT, f"{tag}.wav"), pcm)
        results[tag] = probe_whisper(pcm, tag)
    print()
    try:
        results["vosk"] = probe_vosk(os.path.join(OUT, "normal_us.wav"))
    except Exception as e:
        print(f"[vosk] 失败: {type(e).__name__}: {e}")
    json.dump(results, open(os.path.join(OUT, "asr.json"), "w"), ensure_ascii=False, indent=2)
