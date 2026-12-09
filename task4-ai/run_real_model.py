"""跑真实模型测试：三个主题 + 六个典型超纲/边界案例，逐条记录到 real-model-runs/。

只用 HTTP 调本机运行的真实服务；任何失败都如实记录，绝不伪造内容。

用法：
    python run_real_model.py              # 三主题 + 六案例，整份重跑
    python run_real_model.py --cases-only # 只重跑案例，保留已记录的主题结果
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8003"
OUT_DIR = Path(__file__).resolve().parent / "real-model-runs"
OUT_DIR.mkdir(exist_ok=True)

TOPICS = ["My School", "My Family", "My Favorite Animal"]

# 六个典型超纲/边界案例：直接喂文本给独立校验接口（不调用模型，纯规则判定）
CASES = [
    ("超纲名词 beautiful", "My School", "My school is beautiful. I like my school."),
    ("超纲连词 because", "My School", "I like my school because it is big."),
    ("越界时态 一般过去时", "My Day", "I went to school. I saw my cat."),
    ("越界时态 现在进行时", "My Cat", "The cat is sleeping. The dog is running."),
    (
        "规则无法判断 长句人工复核",
        "My School",
        "I like my school and I like my cat and I like my tree and I am happy and we play ball.",
    ),
    ("专名无法确认 人工复核不伪装通过", "My School", "I like my school. I play with Tom. We are happy."),
]


def post(path: str, payload: dict, timeout: float = 150.0) -> tuple[int, dict]:
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(f"{BASE}{path}", json=payload)
        try:
            return resp.status_code, resp.json()
        except Exception:
            return resp.status_code, {"raw": resp.text[:500]}


def post_with_retry(path: str, payload: dict, *, attempts: int = 3, wait: float = 48.0) -> tuple[int, dict, int]:
    """免费网关限速为每 45 秒 1 次，按节奏重试并如实记录尝试次数。"""
    last_code, last_data = 0, {}
    for i in range(1, attempts + 1):
        last_code, last_data = post(path, payload)
        if last_code == 200:
            return last_code, last_data, i
        if last_code < 500:
            return last_code, last_data, i
        print(f"    第 {i} 次尝试失败（HTTP {last_code}）：{str(last_data)[:120]}", flush=True)
        if i < attempts:
            time.sleep(wait)
    return last_code, last_data, attempts


def summarize_generate(data: dict) -> dict:
    vocab = data.get("vocabulary") or {}
    grammar = data.get("grammar") or {}
    return {
        "status": data.get("status"),
        "passed": data.get("passed"),
        "title": data.get("title"),
        "content": data.get("content"),
        "sentences": data.get("sentences"),
        "model": data.get("model"),
        "real_model": data.get("real_model"),
        "repair_attempts": data.get("repair_attempts"),
        "repaired": data.get("repaired"),
        "message": data.get("message"),
        "vocabulary": {
            "passed": vocab.get("passed"),
            "checked_words": vocab.get("checked_words"),
            "out_of_scope": [i["word"] for i in vocab.get("out_of_scope", [])],
            "manual_review": [i["word"] for i in vocab.get("manual_review", [])],
        },
        "grammar": {
            "status": grammar.get("status"),
            "issues": [i["rule"] for i in grammar.get("issues", [])],
            "manual_review_count": len(grammar.get("manual_review", [])),
        },
    }


def main() -> int:
    cases_only = "--cases-only" in sys.argv
    out = OUT_DIR / "real-model-runs.json"

    if cases_only:
        report = json.loads(out.read_text(encoding="utf-8"))
        report["cases_rerun_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        report["cases"] = []
    else:
        report = {
            "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "service": BASE,
            "generated_against_profile_version": None,
            "topics": [],
            "cases": [],
        }

    prof = httpx.get(f"{BASE}/api/profile", timeout=20).json()
    report["generated_against_profile_version"] = prof.get("version")

    if not cases_only:
        for topic in TOPICS:
            print(f"[真实模型] 生成主题：{topic}", flush=True)
            started = datetime.now().astimezone().isoformat(timespec="seconds")
            code, data, tries = post_with_retry(
                "/api/reading/generate", {"topic": topic, "target_length": 5, "new_word_count": 0}
            )
            entry = {
                "topic": topic,
                "requested_at": started,
                "http_status": code,
                "attempts": tries,
                "result": summarize_generate(data) if code == 200 else {"error": data},
            }
            report["topics"].append(entry)
            print(f"  -> HTTP {code} status={entry['result'].get('status')} repairs={entry['result'].get('repair_attempts')}", flush=True)
            time.sleep(8)  # 免费网关限速，留出间隔

    for name, title, content in CASES:
        print(f"[边界案例] {name}", flush=True)
        code, data = post("/api/reading/validate", {"title": title, "content": content}, timeout=60)
        vocab = data.get("vocabulary") or {}
        grammar = data.get("grammar") or {}
        report["cases"].append({
            "name": name,
            "input": {"title": title, "content": content},
            "http_status": code,
            "status": data.get("status"),
            "passed": data.get("passed"),
            "out_of_scope": [i["word"] for i in vocab.get("out_of_scope", [])],
            "grammar_issues": [i["rule"] for i in grammar.get("issues", [])],
            "manual_review": len(grammar.get("manual_review", [])) + len(vocab.get("manual_review", [])),
            "message": data.get("message"),
        })
        print(f"  -> status={data.get('status')} 超纲={[i['word'] for i in vocab.get('out_of_scope', [])]} 语法={[i['rule'] for i in grammar.get('issues', [])]}", flush=True)
        time.sleep(2)

    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
