"""真实调用测试：TTS / ASR / 发音评测三块分别跑，原始结果落盘。

用法：
  .venv/Scripts/python.exe tools/run_real_tests.py            # 全部
  .venv/Scripts/python.exe tools/run_real_tests.py tts asr    # 只跑指定块

产出：
  reports/real-runs.json      完整原始结果（含逐词、逐音素、时间戳）
  reports/calibration.json    标准音逐词置信度分布（用于标定分数曲线）
不产出任何编造数据：每一项都来自真实调用。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.textutils import tokenize  # noqa: E402

BASE = Path(__file__).resolve().parent.parent
FIX = BASE / "samples" / "fixtures"
REPORTS = BASE / "reports"
REPORTS.mkdir(exist_ok=True)
client = TestClient(app)

# ---- TTS 测试文本（任务书 §三）----
TTS_TEXTS = {
    "A": "Hello! My name is Tom.",
    "B": "I like reading books.",
    "C": "My family has four people.",
    "D": "The three children play in the park.",
    "E": "I want to learn English every day.",
}
TTS_MATRIX = [
    ("en-US-AriaNeural", "normal"),
    ("en-US-GuyNeural", "normal"),
    ("en-US-AriaNeural", "slow"),
    ("en-GB-SoniaNeural", "normal"),
    ("en-GB-RyanNeural", "slow"),
]

# ---- ASR 五个场景（任务书 §四）----
ASR_CASES = [
    ("清晰正常语速", "A_clear", "A"),
    ("较慢语速", "A_slow", "A"),
    ("连续长句", "LONG_clear", "LONG"),
    ("含 th/r/l 易混音", "D_clear", "D"),
    ("带背景噪声", "A_noisy_snr8", "A"),
    ("带背景噪声长句", "LONG_noisy_snr10", "LONG"),
]

# ---- 发音评测用例（任务书 §五）----
PRON_CASES = [
    "A_clear", "A_slow", "A_accent_in", "A_accent_au",
    "A_wrong_three_tree", "A_wrong_thin_sink", "A_missing_swim", "A_noisy_snr8",
    "B_clear", "C_clear", "D_clear", "E_clear", "F_clear", "F_wrong_very_wery",
]


def wer(reference: str, hypothesis: str) -> float:
    """词级错误率（编辑距离 / 参考词数），人工核对用。"""
    r, h = tokenize(reference), tokenize(hypothesis)
    if not r:
        return 1.0
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw)))
        prev = cur
    return round(prev[-1] / len(r), 3)


def run_tts() -> list[dict]:
    results = []
    print(f"\n[TTS] {len(TTS_TEXTS)} 句 × {len(TTS_MATRIX)} 组声音/语速 = {len(TTS_TEXTS)*len(TTS_MATRIX)} 次真实合成")
    for key, text in TTS_TEXTS.items():
        for voice, rate in TTS_MATRIX:
            r = client.post("/api/tts", json={"text": text, "voice": voice, "rate": rate})
            if r.status_code != 200:
                results.append({"text_key": key, "voice": voice, "rate": rate,
                                "error": r.json()})
                print(f"  !! {key} {voice} {rate} -> {r.status_code}")
                continue
            j = r.json()
            audio_path = BASE / "samples" / j["filename"]
            playable = audio_path.is_file() and audio_path.stat().st_size > 2000
            results.append({
                "text_key": key, "text": text, "provider": j["provider"], "model": j["model"],
                "voice": j["voice"], "locale": j["locale"], "rate_requested": rate,
                "rate_applied": j["rate"], "audio_format": j["audio_format"],
                "chars": j["chars"], "latency_ms": j["latency_ms"],
                "filename": j["filename"], "audio_url": j["audio_url"],
                "bytes": audio_path.stat().st_size if audio_path.is_file() else 0,
                "file_replayable": playable,
            })
            print(f"  {key} {voice:24s} {rate:6s} {j['latency_ms']:5d}ms "
                  f"{audio_path.stat().st_size:6d}B {j['rate']}")
    return results


def run_asr() -> list[dict]:
    manifest = {m["case"]: m for m in json.loads((FIX / "manifest.json").read_text("utf-8"))}
    out = []
    print(f"\n[ASR] {len(ASR_CASES)} 个场景真实识别")
    for label, case, skey in ASR_CASES:
        raw = (FIX / f"{case}.wav").read_bytes()
        r = client.post("/api/asr", files={"file": (f"{case}.wav", raw, "audio/wav")})
        j = r.json()
        if r.status_code != 200:
            out.append({"scene": label, "case": case, "error": j})
            print(f"  !! {case} -> {r.status_code} {j}")
            continue
        ref = manifest[case]["target_text"]
        e = wer(ref, j["text"])
        out.append({
            "scene": label, "case": case, "reference_text": ref, "recognized_text": j["text"],
            "wer": e, "status": j["status"], "avg_confidence": j["avg_confidence"],
            "word_count": len(j["words"]), "provider": j["provider"], "model": j["model"],
            "duration": j["audio"]["duration"], "snr_db": j["audio"]["snr_db"],
            "latency_ms": j["latency_ms"],
            "words": j["words"],
        })
        print(f"  {case:18s} WER={e:<6} conf={j['avg_confidence']} "
              f"snr={j['audio']['snr_db']} → {j['text'][:56]!r}")
    return out


def run_pronunciation() -> tuple[list[dict], list[dict]]:
    manifest = {m["case"]: m for m in json.loads((FIX / "manifest.json").read_text("utf-8"))}
    out, calib = [], []
    print(f"\n[发音评测] {len(PRON_CASES)} 个用例真实评分")
    for case in PRON_CASES:
        meta = manifest[case]
        raw = (FIX / f"{case}.wav").read_bytes()
        r = client.post("/api/pronunciation", files={"file": (f"{case}.wav", raw, "audio/wav")},
                        data={"target_text": meta["target_text"]})
        j = r.json()
        if r.status_code != 200:
            out.append({"case": case, "error": j})
            print(f"  !! {case} -> {r.status_code}")
            continue
        out.append({
            "case": case,
            "expected_issue": meta["expected_issue"],
            "target_text": meta["target_text"],
            "overall": j["overall"], "accuracy": j["accuracy"], "fluency": j["fluency"],
            "completeness": j["completeness"], "reliable": j["reliable"],
            "confidence_level": j["confidence"]["level"],
            "confidence_reasons": j["confidence"]["reasons"],
            "quality_cap": j["raw"].get("quality_cap"),
            "raw_overall": j["raw"].get("raw_overall"),
            "phonemes": j["phonemes"], "issues": j["issues"],
            "words": [{k: w[k] for k in ("index", "word", "status", "score", "recognized", "confidence")}
                      for w in j["words"]],
            "asr_text": j["raw"]["asr"]["text"],
            "asr_words": [(w["word"], w["probability"]) for w in j["raw"]["asr"]["words"]],
            "duration": j["audio"]["duration"], "snr_db": j["audio"]["snr_db"],
            "provider": j["provider"], "model": j["model"],
            "disclosures": j["disclosures"], "latency_ms": j["latency_ms"],
        })
        if case.endswith("_clear") or case in ("A_slow", "A_accent_in", "A_accent_au"):
            calib.append({"case": case, "asr_text": j["raw"]["asr"]["text"],
                          "avg_conf": j["raw"]["asr"]["avg_confidence"],
                          "words": j["raw"]["asr"]["words"]})
        print(f"  {case:22s} 总分 {j['overall']:5.1f} 准确 {j['accuracy']:5.1f} "
              f"流利 {j['fluency']:5.1f} 完整 {j['completeness']:5.1f} "
              f"可靠={str(j['reliable']):5s} 音素提示 {len(j['phonemes'])}")
    return out, calib


def main(argv: list[str]) -> int:
    blocks = set(argv) or {"tts", "asr", "pron"}
    t0 = time.time()
    out_path = REPORTS / "real-runs.json"
    # 只跑部分块时，保留上次其它块的原始结果，不能整file覆盖
    payload: dict = {}
    if argv and out_path.is_file():
        try:
            payload = json.loads(out_path.read_text("utf-8"))
        except json.JSONDecodeError:
            payload = {}
    payload["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    payload["whisper_model"] = client.get("/api/health").json()["asr"].get("model")
    if "tts" in blocks:
        payload["tts"] = run_tts()
    if "asr" in blocks:
        payload["asr"] = run_asr()
    if "pron" in blocks:
        pron, calib = run_pronunciation()
        payload["pronunciation"] = pron
        (REPORTS / "calibration.json").write_text(
            json.dumps(calib, ensure_ascii=False, indent=2), encoding="utf-8")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成，用时 {time.time()-t0:.1f}s -> reports/real-runs.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
