"""文本与音素层测试：归一化、CMU 词典、最小对立对、疑似提示。"""
from __future__ import annotations

from app import phonetics
from app.textutils import normalize, strip_stress, tokenize


class TestTokenize:
    def test_lowercase_and_strip_punctuation(self):
        assert tokenize("Three thin fish swim in the sea.") == [
            "three", "thin", "fish", "swim", "in", "the", "sea"
        ]

    def test_numbers_become_words(self):
        """whisper 会把 three 输出成 3，必须归一化，否则标准录音被判读错。"""
        assert tokenize("I have 3 books and 20 pens") == [
            "i", "have", "three", "books", "and", "twenty", "pens"
        ]

    def test_contractions_expanded(self):
        assert tokenize("I'm fine, it's ok") == ["i", "am", "fine", "it", "is", "ok"]

    def test_empty_and_blank(self):
        assert tokenize("") == []
        assert tokenize("   ,. ! ") == []

    def test_normalize_collapses_space(self):
        assert normalize("  Hello   WORLD!! ") == "hello world"

    def test_strip_stress(self):
        assert strip_stress(["TH", "R", "IY1"]) == ["TH", "R", "IY"]


class TestPhonemes:
    def test_known_word_has_phonemes(self):
        assert phonetics.phonemes("three") == ("TH", "R", "IY")

    def test_unknown_word_returns_none(self):
        assert phonetics.phonemes("zzzqqq") is None

    def test_minimal_pair_three_tree(self):
        diff = phonetics.minimal_pair_diff("three", "tree")
        assert diff is not None
        assert (diff.index, diff.expected, diff.heard, diff.position) == (0, "TH", "T", "词首")

    def test_minimal_pair_very_wery(self):
        diff = phonetics.minimal_pair_diff("very", "wery")
        assert diff is not None and diff.expected == "V" and diff.heard == "W"

    def test_unequal_length_is_not_minimal_pair(self):
        """thin / sink 音素长度不同，不能宣称精确到某个音素。"""
        assert phonetics.minimal_pair_diff("thin", "sink") is None

    def test_similarity_bounds(self):
        a = list(phonetics.phonemes("three"))
        assert phonetics.phoneme_similarity(a, a) == 1.0
        assert 0.0 <= phonetics.phoneme_similarity(a, list(phonetics.phonemes("sink"))) < 1.0


class TestSuspectHint:
    def test_thin_sink_gives_suspect_not_exact(self):
        hint = phonetics.suspect_hint("thin", "sink")
        assert hint is not None
        assert hint["confidence"] == "suspect"
        assert hint["expected"] == "TH" and hint["heard"] == "S"

    def test_unlisted_heard_word_falls_back_to_grapheme(self):
        """very 被识别成词典里没有的 weri 时，只能给拼写层面的疑似提示。"""
        hint = phonetics.suspect_hint("very", "weri")
        assert hint is not None
        assert hint["confidence"] == "suspect"
        assert hint["expected"] == "V" and hint["heard"] == "W"

    def test_unrelated_words_give_nothing(self):
        assert phonetics.suspect_hint("book", "cat") is None

    def test_phoneme_table_disclosed(self):
        table = phonetics.describe_phoneme_table()
        assert table["granularity"] == "partial"
        assert table["not_provided"], "必须如实声明不提供逐音素独立分数"
