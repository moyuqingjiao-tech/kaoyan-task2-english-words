"""冒烟检查：不启动外网服务，直接用 TestClient 打真实端点。

用法：.venv/Scripts/python.exe tools/smoke_check.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def show(title, obj):
    print(f"\n=== {title} ===")
    print(json.dumps(obj, ensure_ascii=False, indent=2)[:1200])


def main() -> int:
    r = client.get("/api/health")
    h = r.json()
    print("health:", r.status_code, h["status"])
    print("  tts:", h["tts"]["provider"], "verified=", h["tts"]["verified"])
    print("  asr:", h["asr"]["provider"], h["asr"].get("model"), "verified=", h["asr"]["verified"])
    print("  pron:", h["pronunciation"]["provider"], "verified=", h["pronunciation"]["verified"])

    r = client.get("/api/tts/voices")
    v = r.json()
    print(f"voices: {r.status_code} count={v.get('count')} locales={len(v.get('locales', []))}")

    r = client.post("/api/tts", json={"text": "Three thin fish swim in the sea.",
                                      "voice": "en-US-AriaNeural", "rate": "slow"})
    t = r.json()
    if r.status_code != 200:
        print("tts 失败:", t)
        return 1
    print(f"tts: {t['provider']} {t['voice']} {t['rate']} {t['audio_format']} {t['latency_ms']}ms -> {t['filename']}")

    audio = Path("samples", t["filename"]).read_bytes()
    r = client.post("/api/asr", files={"file": ("a.mp3", audio, "audio/mpeg")})
    a = r.json()
    print(f"asr: {r.status_code} status={a.get('status')} text={a.get('text')!r} conf={a.get('avg_confidence')}")

    r = client.post("/api/pronunciation",
                    files={"file": ("a.mp3", audio, "audio/mpeg")},
                    data={"target_text": "Three thin fish swim in the sea."})
    p = r.json()
    print(f"pron: {r.status_code} overall={p.get('overall')} acc={p.get('accuracy')} "
          f"flu={p.get('fluency')} comp={p.get('completeness')} reliable={p.get('reliable')}")
    print("  词级:", [(w["word"], w["status"], w["score"]) for w in p.get("words", [])])

    r = client.post("/api/practice",
                    files={"file": ("a.mp3", audio, "audio/mpeg")},
                    data={"target_text": "Three thin fish swim in the sea."})
    pr = r.json()
    print(f"practice: {r.status_code} record={pr.get('record_id')} "
          f"asr={pr.get('asr', {}).get('status')} pron_reliable={pr.get('pronunciation', {}).get('reliable')}")

    r = client.post("/api/asr", files={"file": ("empty.wav", b"", "audio/wav")})
    print("空音频:", r.status_code, r.json()["error"]["code"])
    r = client.post("/api/asr", files={"file": ("x.txt", b"hello world" * 10, "text/plain")})
    print("错误格式:", r.status_code, r.json()["error"]["code"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
