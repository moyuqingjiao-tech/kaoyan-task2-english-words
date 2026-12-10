"""发音评分计算（本地规则 Provider 的核心）。

对外必须诚实的三件事：
1. 分数来自「ASR 词级置信度 + 音素相似度 + 时间信息」，不是声学音素模型打的分。
2. 只有在最小对立对时才有音素级结论，其余一律只到词级。
3. 录音质量差、置信度低、大段漏读时，分数按上限封顶并标注 low/medium，
   绝不因为「识别出来的文本恰好和标准文本一样」就给高分。
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

import numpy as np

from . import phonetics
from .providers.base import ASRResult, PronunciationResult, WordAssessment
from .textutils import tokenize

# 置信度 -> 单词分。两次实测踩坑后改成现在的形式（详见 reports/calibration.md）：
#   1. 识别出来的词就是目标词（对齐一致）→ 基础分 84，置信度只在 84–100 内微调。
#      理由：低置信度常来自 ASR 的分词/大小写/数字写法（"Three"→"3,"），不等于读错；
#      早期用「0.5→40 分」把标准合成音打成 65 分，属自己造的假阴性。
#   2. 识别成另一个词（真读错）→ 上限 45，必须明显低于「读对」的下限 84。
#      理由：早期替换词可拿 76.7 分，导致「故意读错」总分反超「标准朗读」（88.4 > 87.8），
#      与通过标准 D 直接冲突。
_PAUSE_THRESHOLD = 0.35  # 词间超过 0.35s 视为停顿
_LOW_WPM = 60.0
_HIGH_WPM = 220.0
_QUALITY_CAPS = {"high": 100.0, "medium": 85.0, "low": 60.0}
_UNCLEAR_PROB = 0.55  # 低于此置信度只标「含糊」，不直接扣成错


def prob_to_score(p: float | None) -> float | None:
    if p is None:
        return None
    p = float(min(max(p, 0.0), 1.0))
    ratio = min(max((p - 0.35) / 0.65, 0.0), 1.0)
    return round(84.0 + 16.0 * ratio, 1)


@dataclass
class _Slot:
    status: str  # correct / substituted / missing
    rec_index: int | None
    score: float | None = None
    issue: str | None = None
    phoneme_hint: dict[str, Any] | None = None


def align(expected: list[str], recognized: list[str]) -> tuple[list[_Slot], list[int]]:
    """把识别词序列对齐到目标词序列，返回每个目标词的槽位与多读词下标。"""
    slots: list[_Slot | None] = [None] * len(expected)
    extras: list[int] = []
    sm = SequenceMatcher(a=expected, b=recognized, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                slots[i1 + k] = _Slot("correct", j1 + k)
        elif tag == "replace":
            for k in range(i2 - i1):
                j = j1 + k
                slots[i1 + k] = _Slot("substituted", j) if j < j2 else _Slot("missing", None)
        elif tag == "delete":
            for i in range(i1, i2):
                slots[i] = _Slot("missing", None)
        elif tag == "insert":
            extras.extend(range(j1, j2))
    for i, s in enumerate(slots):
        if s is None:
            slots[i] = _Slot("missing", None)
    return [s for s in slots if s is not None], extras


def _clean(word: str) -> str:
    return tokenize(word)[0] if tokenize(word) else ""


def _score_substitution(expected_word: str, heard_word: str) -> tuple[float, str, dict | None]:
    """替换词打分：上限 45，保证「读错」必然低于「读对」的下限 84。

    音素相似度只在 20–45 之间做区分（越像扣得越少），并提供两级提示：
    - 最小对立对（等长、仅差一个音素）→ confidence=exact，可确定到第几个音素
    - 其余情况 → confidence=suspect，只能给"疑似"，措辞里必须带"疑似"
    """
    exp_ph = list(phonetics.phonemes(expected_word) or [])
    heard_ph = list(phonetics.phonemes(heard_word) or [])
    sim = phonetics.phoneme_similarity(exp_ph, heard_ph) if (exp_ph and heard_ph) else 0.0
    score = round(min(45.0, 20.0 + 25.0 * sim), 1)

    diff = phonetics.minimal_pair_diff(expected_word, heard_word)
    if diff is not None:
        hint = {
            "index": diff.index,
            "expected": diff.expected,
            "heard": diff.heard,
            "position": diff.position,
            "advice": phonetics.hint_for(diff.expected, diff.heard),
            "confidence": "exact",
        }
        issue = (
            f"「{expected_word}」被识别为「{heard_word}」，{diff.position}的"
            f"/{diff.expected.lower()}/ 疑似发成 /{diff.heard.lower()}/"
        )
        return score, issue, hint

    suspect = phonetics.suspect_hint(expected_word, heard_word)
    if suspect is not None:
        issue = (
            f"「{expected_word}」被识别为「{heard_word}」，{suspect['position']}的"
            f"/{suspect['expected'].lower()}/ 疑似发成 /{suspect['heard'].lower()}/"
            f"（疑似：{suspect['basis']}）"
        )
        return score, issue, suspect

    if not exp_ph or not heard_ph:
        return score, f"「{expected_word}」被识别为「{heard_word}」（词典无音标，未做音素比对）", None
    return score, f"「{expected_word}」被识别为「{heard_word}」，音素差异较大（相似度 {sim:.2f}）", None


def _fluency(words_by_index: dict[int, tuple[str, float, float, float]], duration: float) -> tuple[float, dict]:
    words = [w for _, w in sorted(words_by_index.items())]
    if not words:
        return 0.0, {"reason": "没有识别到任何词，无法计算流利度"}
    starts = [s for _, s, _, _ in words]
    ends = [e for _, _, e, _ in words]
    span = max(ends[-1] - starts[0], 0.1)
    n = len(words)
    wpm = round(n / (span / 60.0), 1)
    pauses = []
    for i in range(1, n):
        gap = round(starts[i] - ends[i - 1], 3)
        if gap >= _PAUSE_THRESHOLD:
            pauses.append(gap)
    score = 100.0
    score -= min(30.0, 8.0 * len(pauses))
    if wpm < _LOW_WPM:
        score -= min(20.0, (_LOW_WPM - wpm) * 0.5)
    elif wpm > _HIGH_WPM:
        score -= min(10.0, (wpm - _HIGH_WPM) * 0.3)
    score = round(max(40.0, min(100.0, score)), 1)
    return score, {
        "words_per_minute": wpm,
        "spoken_span_sec": round(span, 2),
        "audio_duration_sec": round(duration, 2),
        "pause_count": len(pauses),
        "pause_total_sec": round(sum(pauses), 2),
        "longest_pause_sec": round(max(pauses), 2) if pauses else 0.0,
        "threshold_sec": _PAUSE_THRESHOLD,
    }


def _reliability(
    *,
    snr_db: float | None,
    avg_conf: float | None,
    missing_ratio: float,
    duration: float,
    recognized_count: int,
    cfg: Any,
) -> tuple[str, list[str], dict[str, Any]]:
    reasons: list[str] = []
    level = "high"
    if recognized_count == 0:
        reasons.append("未识别到任何词，可能没说话或录音失败")
        level = "low"
    if snr_db is not None:
        if snr_db < cfg.snr_bad_db:
            reasons.append(f"信噪比过低（{snr_db} dB < {cfg.snr_bad_db} dB），疑似噪声过大")
            level = "low"
        elif snr_db < cfg.snr_good_db:
            reasons.append(f"信噪比一般（{snr_db} dB < {cfg.snr_good_db} dB），评分可能偏低")
            level = "low" if level == "low" else "medium"
    if avg_conf is not None:
        if avg_conf < cfg.asr_usable_confidence:
            reasons.append(
                f"识别平均置信度偏低（{avg_conf:.2f} < {cfg.asr_usable_confidence}），"
                "可能是含糊、口音重或麦克风太远"
            )
            level = "low"
        elif avg_conf < cfg.asr_low_confidence:
            reasons.append(f"识别平均置信度一般（{avg_conf:.2f} < {cfg.asr_low_confidence}）")
            level = "low" if level == "low" else "medium"
    if missing_ratio > 0.6:
        reasons.append(f"漏读比例过高（{missing_ratio:.0%}）")
        level = "low"
    elif missing_ratio > 0.35:
        reasons.append(f"漏读比例偏高（{missing_ratio:.0%}）")
        level = "low" if level == "low" else "medium"
    if duration < 1.0:
        reasons.append(f"录音过短（{duration:.2f}s），评分参考价值有限")
        level = "low" if level == "low" else "medium"
    return level, reasons, {
        "level": level,
        "cap": _QUALITY_CAPS[level],
        "reasons": reasons,
        "snr_db": snr_db,
        "asr_avg_confidence": avg_conf,
        "missing_ratio": round(missing_ratio, 3),
    }


def assess_from_asr(
    target_text: str,
    asr: ASRResult,
    audio_meta: dict[str, Any],
    cfg: Any,
) -> PronunciationResult:
    """把一条 ASR 结果转成发音评测结果（纯函数，便于单测）。"""
    expected = tokenize(target_text)
    recognized_clean = [_clean(w.word) for w in asr.words]
    recognized_clean = [w for w in recognized_clean if w]

    slots, extras = align(expected, recognized_clean)

    words: list[WordAssessment] = []
    phonemes: list[dict[str, Any]] = []
    issues: list[str] = []
    used_records: dict[int, tuple[str, float, float, float]] = {}
    correct = 0

    for i, (word, slot) in enumerate(zip(expected, slots)):
        if slot.status == "correct" and slot.rec_index is not None:
            rec = asr.words[slot.rec_index]
            score = prob_to_score(rec.probability)
            # 置信度只决定「要不要提示含糊」，不再决定「是不是读错」
            status = "correct" if rec.probability >= _UNCLEAR_PROB else "unclear"
            if status == "unclear":
                issues.append(
                    f"「{word}」识别置信度偏低（{rec.probability:.2f}），读音可能含糊"
                )
            correct += 1
            used_records[slot.rec_index] = (rec.word, rec.start, rec.end, rec.probability)
            words.append(
                WordAssessment(
                    index=i, word=word, status=status, score=score,
                    recognized=rec.word, confidence=round(rec.probability, 3),
                    start=round(rec.start, 2), end=round(rec.end, 2),
                    issue=None if status == "correct" else "读音含糊，置信度偏低",
                )
            )
        elif slot.status == "substituted" and slot.rec_index is not None:
            rec = asr.words[slot.rec_index]
            heard = _clean(rec.word)
            exp_ph, heard_ph = phonetics.phonemes(word), phonetics.phonemes(heard)
            if exp_ph and heard_ph and exp_ph == heard_ph:
                # 同音词：sea/see、meat/meet —— 发音完全相同，ASR 选了另一个写法不算读错
                # 这是实测发现的假阳性，必须在这里拦掉，否则标准录音会被扣分
                score = min(prob_to_score(rec.probability) or 90.0, 95.0)
                correct += 1
                used_records[slot.rec_index] = (rec.word, rec.start, rec.end, rec.probability)
                issues.append(
                    f"「{word}」被识别为同音词「{heard}」，两者发音完全相同，不计为读错"
                )
                words.append(
                    WordAssessment(
                        index=i, word=word, status="correct", score=round(score, 1),
                        recognized=rec.word, confidence=round(rec.probability, 3),
                        start=round(rec.start, 2), end=round(rec.end, 2),
                        issue=f"同音词（识别为 {heard}），发音相同",
                    )
                )
                continue
            score, issue, hint = _score_substitution(word, heard)
            used_records[slot.rec_index] = (rec.word, rec.start, rec.end, rec.probability)
            issues.append(issue)
            if hint:
                phonemes.append({"word": word, **hint})
            words.append(
                WordAssessment(
                    index=i, word=word, status="mispronounced", score=score,
                    recognized=rec.word, confidence=round(rec.probability, 3),
                    start=round(rec.start, 2), end=round(rec.end, 2),
                    issue=issue, phoneme_hint=hint,
                )
            )
        else:
            issues.append(f"「{word}」没有识别到，疑似漏读")
            words.append(
                WordAssessment(
                    index=i, word=word, status="missing", score=0.0,
                    recognized=None, confidence=None, start=None, end=None,
                    issue="漏读或读得太轻未被识别",
                )
            )

    for j in extras:
        rec = asr.words[j]
        words.append(
            WordAssessment(
                index=len(words), word="", status="extra", score=None,
                recognized=rec.word, confidence=round(rec.probability, 3),
                start=round(rec.start, 2), end=round(rec.end, 2),
                issue="多读了目标句以外的词",
            )
        )
        if _clean(rec.word):
            issues.append(f"多读了「{_clean(rec.word)}」")

    scored = [w.score for w in words if w.status != "extra" and w.score is not None]
    accuracy = round(float(np.mean(scored)), 1) if scored else 0.0
    completeness = round(100.0 * correct / len(expected), 1) if expected else 0.0
    fluency, fluency_detail = _fluency(used_records, audio_meta.get("duration", asr.duration))

    raw_overall = 0.55 * accuracy + 0.25 * fluency + 0.20 * completeness
    level, reasons, confidence = _reliability(
        snr_db=audio_meta.get("snr_db"),
        avg_conf=asr.avg_confidence,
        missing_ratio=(len(expected) - correct) / len(expected) if expected else 1.0,
        duration=audio_meta.get("duration", asr.duration),
        recognized_count=len(recognized_clean),
        cfg=cfg,
    )

    # 只拿到「疑似」结论的差异，不能当确定读错处理。
    # 实测：合成印度口音把 thin 读成近乎 "ten"，ASR 记成 "10"，若直接按读错扣分，
    # 就是把非母语口音判成发音错误。这里的做法是：分数仍然反映观察到的差异，
    # 但把可靠性降到 medium（总分封顶 85）并要求人工复核，绝不宣称"已确认读错"。
    suspect_count = sum(1 for p in phonemes if p.get("confidence") == "suspect")
    if suspect_count and level == "high":
        level = "medium"
        reasons.append(
            f"{suspect_count} 处差异只能定位到「疑似」（不构成严格最小对立对），"
            "可能是口音或连读造成的，不排除是发音问题，需老师复核"
        )
        confidence["level"] = level
        confidence["cap"] = _QUALITY_CAPS[level]
        confidence["reasons"] = reasons
        confidence["suspect_count"] = suspect_count

    cap = _QUALITY_CAPS[level]
    overall = round(min(raw_overall, cap), 1)
    if level != "high":
        issues.append(f"因录音/识别质量不足，总分已按 {cap:.0f} 分封顶（原始计算 {raw_overall:.1f}）")

    return PronunciationResult(
        provider="local_rule",
        model=f"{asr.model} + cmudict 规则评分",
        overall=overall,
        accuracy=accuracy,
        fluency=fluency,
        completeness=completeness,
        words=words,
        phonemes=phonemes,
        issues=issues,
        confidence=confidence,
        reliable=level == "high",
        disclosures={
            "is_third_party_scoring_service": False,
            "scores_are_rule_based": True,
            "phoneme_level": "partial（仅最小对立对）",
            "asr_text_is_not_pronunciation_score": True,
            "note": (
                "本 Provider 的分数由 ASR 词级置信度、音素相似度与时间特征计算得到，"
                "不是考试级音素评分；需要权威音素分请切换到讯飞/腾讯云 Provider。"
            ),
        },
        raw={
            "accuracy_formula": "0.55*accuracy + 0.25*fluency + 0.20*completeness，再按质量上限封顶",
            "expected_words": expected,
            "recognized_words": [w.word for w in asr.words],
            "extra_count": len(extras),
            "raw_overall": round(raw_overall, 1),
            "quality_cap": cap,
            "fluency_detail": fluency_detail,
            "word_score_curve": {
                "correct_word": "84 + 16×clip((置信度-0.35)/0.65) → 84–100",
                "substituted_word": "20 + 25×音素相似度，上限 45",
                "missing_word": 0,
                "rationale": "读对的下限 84 必须高于读错的上限 45，两端不允许重叠",
            },
        },
    )
