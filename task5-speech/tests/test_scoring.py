"""评分逻辑测试：对齐、分数分离、同音词、可靠性降级、流利度。

核心断言只有一条：**读对的下限必须高于读错的上限**，
否则「故意读错」会反超「标准朗读」，验收标准 D 直接不成立。
"""
from __future__ import annotations

import pytest

from app.config import settings
from app.providers.base import ASRResult, ASRWord
from app.scoring import align, assess_from_asr, prob_to_score

TARGET = "Three thin fish swim in the sea."


def mk_asr(words: list[tuple[str, float]], duration: float = 2.0) -> ASRResult:
    step = duration / max(len(words), 1)
    ws = [
        ASRWord(word=w, start=round(i * step, 2), end=round((i + 0.85) * step, 2), probability=p)
        for i, (w, p) in enumerate(words)
    ]
    avg = round(sum(w.probability for w in ws) / len(ws), 3) if ws else None
    return ASRResult(
        text=" ".join(w for w, _ in words), words=ws, provider="mock", model="mock",
        language="en", duration=duration, avg_confidence=avg, latency_ms=1,
    )


def meta(snr: float | None = 30.0, duration: float = 2.0) -> dict:
    return {"duration": duration, "snr_db": snr}


class TestProbCurve:
    def test_range_is_84_to_100(self):
        assert prob_to_score(0.0) == 84.0
        assert prob_to_score(1.0) == 100.0

    def test_monotonic(self):
        scores = [prob_to_score(p) for p in (0.3, 0.5, 0.7, 0.9, 1.0)]
        assert all(a <= b for a, b in zip(scores, scores[1:]))

    def test_none_stays_none(self):
        assert prob_to_score(None) is None


class TestScoreSeparation:
    def test_correct_words_score_at_least_84(self):
        """标准朗读每个词都必须 ≥84，不能因为 ASR 置信度抖动被扣成不及格。"""
        asr = mk_asr([("3", 0.42), ("thin", 0.40), ("fish", 0.98),
                      ("swim", 0.89), ("in", 0.86), ("the", 0.95), ("sea", 0.47)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        scored = [w.score for w in r.words if w.status in ("correct", "unclear")]
        assert scored and min(scored) >= 84.0, f"出现过低的正面词分：{scored}"

    def test_substituted_word_never_exceeds_45(self):
        asr = mk_asr([("tree", 0.9), ("thin", 0.95), ("fish", 0.98),
                      ("swim", 0.89), ("in", 0.86), ("the", 0.95), ("sea", 0.95)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        three = r.words[0]
        assert three.status == "mispronounced"
        assert three.score is not None and three.score <= 45.0

    def test_wrong_reading_scores_lower_than_clear_reading(self):
        """同一个句子，只把 three 换成 tree，总分必须更低。"""
        good = assess_from_asr(TARGET, mk_asr(
            [("three", 0.9), ("thin", 0.95), ("fish", 0.98), ("swim", 0.89),
             ("in", 0.86), ("the", 0.95), ("sea", 0.95)]), meta(), settings)
        bad = assess_from_asr(TARGET, mk_asr(
            [("tree", 0.9), ("thin", 0.95), ("fish", 0.98), ("swim", 0.89),
             ("in", 0.86), ("the", 0.95), ("sea", 0.95)]), meta(), settings)
        assert bad.overall < good.overall
        assert bad.accuracy < good.accuracy

    def test_missing_word_scores_zero_and_lowers_completeness(self):
        asr = mk_asr([("three", 0.9), ("thin", 0.95), ("fish", 0.98),
                      ("in", 0.86), ("the", 0.95), ("sea", 0.95)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        swim = next(w for w in r.words if w.word == "swim")
        assert swim.status == "missing" and swim.score == 0.0
        assert r.completeness < 100.0


class TestHomophone:
    def test_sea_heard_as_see_is_not_mispronounced(self):
        """sea / see 音素完全相同，ASR 选另一个写法不算读错（实测踩过）。"""
        asr = mk_asr([("three", 0.9), ("thin", 0.95), ("fish", 0.98),
                      ("swim", 0.89), ("in", 0.86), ("the", 0.95), ("see", 0.95)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        sea = r.words[-1]
        assert sea.status == "correct"
        assert "同音词" in (sea.issue or "")
        assert any("同音词" in i for i in r.issues)


class TestAlign:
    def test_equal_sequences(self):
        slots, extras = align(["a", "b"], ["a", "b"])
        assert all(s.status == "correct" for s in slots) and extras == []

    def test_extra_words_detected(self):
        slots, extras = align(["a", "b"], ["a", "x", "b"])
        assert extras == [1]

    def test_substitution_detected(self):
        slots, _ = align(["a", "b"], ["a", "c"])
        assert slots[1].status == "substituted"


class TestReliability:
    def test_no_speech_gives_zero_and_low(self):
        r = assess_from_asr(TARGET, mk_asr([]), meta(), settings)
        assert r.overall == 0.0 and r.reliable is False
        assert r.confidence["level"] == "low"

    def test_noisy_audio_capped_at_60(self):
        asr = mk_asr([("three", 0.95), ("thin", 0.95), ("fish", 0.98),
                      ("swim", 0.9), ("in", 0.9), ("the", 0.95), ("sea", 0.95)])
        r = assess_from_asr(TARGET, asr, meta(snr=4.0), settings)
        assert r.overall <= 60.0 and r.reliable is False
        assert any("封顶" in i for i in r.issues)

    def test_low_confidence_capped_at_60(self):
        asr = mk_asr([("three", 0.4), ("thin", 0.4), ("fish", 0.4),
                      ("swim", 0.4), ("in", 0.4), ("the", 0.4), ("sea", 0.4)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        assert r.overall <= 60.0 and r.confidence["level"] == "low"

    def test_suspect_only_difference_downgrades_to_medium(self):
        """只拿到「疑似」结论时不能当确定读错，总分封顶 85 并可复核。"""
        asr = mk_asr([("three", 0.9), ("sink", 0.9), ("fish", 0.98),
                      ("swim", 0.9), ("in", 0.9), ("the", 0.95), ("sea", 0.95)])
        r = assess_from_asr(TARGET, asr, meta(snr=40.0), settings)
        assert r.confidence["level"] == "medium"
        assert r.overall <= 85.0
        assert r.phonemes and r.phonemes[0]["confidence"] == "suspect"
        assert any("复核" in x for x in r.confidence["reasons"])

    def test_high_quality_clear_reading_is_reliable(self):
        asr = mk_asr([("three", 0.97), ("thin", 0.97), ("fish", 0.98),
                      ("swim", 0.97), ("in", 0.97), ("the", 0.98), ("sea", 0.97)])
        r = assess_from_asr(TARGET, asr, meta(snr=40.0), settings)
        assert r.reliable is True and r.confidence["level"] == "high"
        assert r.overall > 90.0


class TestFluency:
    def test_pauses_are_counted(self):
        words = [("three", 0.95), ("thin", 0.95), ("fish", 0.95)]
        asr = mk_asr(words, duration=3.0)
        asr.words[1].start = asr.words[0].end + 0.6  # 人为插入 0.6s 停顿
        r = assess_from_asr("three thin fish", asr, meta(duration=3.0), settings)
        detail = r.raw["fluency_detail"]
        assert detail["pause_count"] >= 1
        assert r.fluency <= 100.0

    def test_slow_speech_lowers_fluency(self):
        asr = mk_asr([("three", 0.95), ("thin", 0.95), ("fish", 0.95)], duration=6.0)
        r = assess_from_asr("three thin fish", asr, meta(duration=6.0), settings)
        assert r.raw["fluency_detail"]["words_per_minute"] < 60
        assert r.fluency < 100.0


class TestDisclosure:
    def test_disclosures_say_it_is_not_third_party_and_not_phoneme_exam(self):
        asr = mk_asr([("three", 0.9), ("thin", 0.9), ("fish", 0.9),
                      ("swim", 0.9), ("in", 0.9), ("the", 0.9), ("sea", 0.9)])
        r = assess_from_asr(TARGET, asr, meta(), settings)
        d = r.disclosures
        assert d["is_third_party_scoring_service"] is False
        assert d["scores_are_rule_based"] is True
        assert d["asr_text_is_not_pronunciation_score"] is True
        assert "partial" in d["phoneme_level"]

    def test_provider_model_mentions_asr_model(self):
        asr = mk_asr([("three", 0.9)], duration=1.0)
        r = assess_from_asr("three", asr, meta(), settings)
        assert "cmudict" in r.model
