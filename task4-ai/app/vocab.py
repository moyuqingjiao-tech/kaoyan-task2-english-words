"""词汇边界校验：不信模型的 vocabulary_used，从正文独立取词判断。

判定顺序（严格）：
1. 原形在白名单 → 通过
2. 原形的规则屈折形式命中白名单（like→likes / play→plays / book→books）→ 通过
3. 首字母大写且不在白名单 → 疑似专有名词，进人工复核（不算通过）
4. 其余 → 超纲

关键约束：只有「白名单词的屈折形式」才放行。陌生词即使能被词形还原出一个常见词根，
只要词根本身不在白名单，仍然判超纲——绝不用词形还原把陌生词洗成已掌握。
"""
from __future__ import annotations

import re

from .schemas import VocabularyReport, WordIssue

# 字符位置 → 句子序号：按句末标点切分
_SENTENCE_SPLIT = re.compile(r"[.!?]+")
_TOKEN = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)*")
_NUMERIC = re.compile(r"^\d+$")

# 闭类不规则变形：词根 → 允许的变形（只覆盖小学阶段高频词）
IRREGULAR: dict[str, set[str]] = {
    "be": {"am", "is", "are", "was", "were", "be", "been", "being"},
    "have": {"have", "has", "had", "having"},
    "do": {"do", "does", "did", "doing", "done"},
    "go": {"go", "goes", "went", "gone", "going"},
    "like": {"like", "likes", "liked", "liking"},
    "play": {"play", "plays", "played", "playing"},
    "run": {"run", "runs", "ran", "running"},
    "see": {"see", "sees", "saw", "seen", "seeing"},
    "eat": {"eat", "eats", "ate", "eaten", "eating"},
    "make": {"make", "makes", "made", "making"},
    "take": {"take", "takes", "took", "taken", "taking"},
    "get": {"get", "gets", "got", "gotten", "getting"},
    "come": {"come", "comes", "came", "coming"},
    "say": {"say", "says", "said", "saying"},
    "read": {"read", "reads", "reading"},
    "this": {"this"},
    "that": {"that"},
}

VOWELS = set("aeiou")


def _plural_forms(word: str) -> set[str]:
    forms = {word + "s", word + "es"}
    if word.endswith("y") and len(word) > 1 and word[-2] not in VOWELS:
        forms.add(word[:-1] + "ies")
    if word.endswith(("s", "x", "z", "ch", "sh")):
        forms.add(word + "es")
    return forms


def _verb_forms(word: str) -> set[str]:
    forms = {word + "s", word + "ed", word + "ing"}
    if word.endswith("e"):
        forms |= {word + "d", word[:-1] + "ing"}
    if len(word) > 2 and word[-1] not in VOWELS and word[-2] in VOWELS and word[-3] not in VOWELS:
        forms.add(word + word[-1] + "ing")   # run → running
        forms.add(word + word[-1] + "ed")    # stop → stopped
    if word.endswith("y") and len(word) > 1 and word[-2] not in VOWELS:
        forms |= {word[:-1] + "ies", word[:-1] + "ied"}
    return forms


def _adj_forms(word: str) -> set[str]:
    forms = {word + "er", word + "est"}
    if word.endswith("e"):
        forms |= {word + "r", word + "st"}
    if word.endswith("y") and len(word) > 1 and word[-2] not in VOWELS:
        forms |= {word[:-1] + "ier", word[:-1] + "iest"}
    if len(word) > 2 and word[-1] not in VOWELS and word[-2] in VOWELS and word[-3] not in VOWELS:
        forms |= {word + word[-1] + "er", word + word[-1] + "est"}
    return forms


def allowed_forms(whitelist: set[str]) -> set[str]:
    """白名单 + 其规则屈折形式的合法集合。"""
    allowed: set[str] = set()
    for word in whitelist:
        allowed.add(word)
        allowed |= _plural_forms(word)
        allowed |= _verb_forms(word)
        allowed |= _adj_forms(word)
        allowed |= IRREGULAR.get(word, set())
    return allowed


def normalize(token: str) -> str:
    """小写化并统一撇号；剥离所有格 's。"""
    text = token.replace("\u2019", "'").lower()
    if text.endswith("'s"):
        text = text[:-2]
    return text


def sentence_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for match in _SENTENCE_SPLIT.finditer(text):
        end = match.end()
        if text[start:end].strip():
            spans.append((start, end))
        start = end
    if start < len(text) and text[start:].strip():
        spans.append((start, len(text)))
    return spans or [(0, len(text))]


def _sentence_index(spans: list[tuple[int, int]], position: int) -> int:
    for idx, (start, end) in enumerate(spans):
        if start <= position < end:
            return idx
    return max(len(spans) - 1, 0)


def _is_sentence_start(text: str, position: int) -> bool:
    """判断该位置是否处于句首（前面只有空白或句末标点）。句首大写是语法要求，不算专名。"""
    prefix = text[:position].rstrip()
    return not prefix or prefix[-1] in ".!?\"'\u201d"


def check_vocabulary(
    text: str,
    whitelist: set[str],
    *,
    new_word_allowance: int = 0,
    proper_noun_review: bool = True,
    is_title: bool = False,
    exempt_words: set[str] | None = None,
) -> VocabularyReport:
    """exempt_words：家长自己给出的主题词。仅用于标题，避免“标题照抄主题”被判超纲。"""
    allowed = allowed_forms(whitelist)
    exempt = {w.lower() for w in (exempt_words or set())}
    spans = sentence_spans(text)

    out: list[WordIssue] = []
    manual: list[WordIssue] = []
    checked = 0
    exempted = 0
    new_words: list[str] = []
    seen_new: set[str] = set()

    for match in _TOKEN.finditer(text):
        original = match.group(0)
        base = normalize(original)
        if not base or _NUMERIC.match(base):
            continue
        if base in exempt:
            exempted += 1
            continue
        if len(base) == 1 and base not in whitelist:
            # 单字母（a / I）只有在白名单里才算掌握
            checked += 1
            out.append(WordIssue(word=original, position=match.start(),
                                 sentence_index=_sentence_index(spans, match.start()),
                                 reason="单字母词不在白名单"))
            continue
        checked += 1
        if base in allowed:
            continue
        # 专名判定：标题整份、正文句首都不做专名推测，只按实际词形判是否超纲
        at_sentence_start = _is_sentence_start(text, match.start())
        if proper_noun_review and not is_title and not at_sentence_start and original[:1].isupper():
            manual.append(WordIssue(word=original, position=match.start(),
                                    sentence_index=_sentence_index(spans, match.start()),
                                    reason="疑似专有名词，自动规则无法确认，需人工复核"))
            continue
        out.append(WordIssue(word=original, position=match.start(),
                             sentence_index=_sentence_index(spans, match.start()),
                             reason="不在孩子词汇白名单内，且不属于白名单词的规则变形"))
        if base not in seen_new:
            seen_new.add(base)
            new_words.append(original)

    within_allowance = len(new_words) <= new_word_allowance
    # 专名待确认不算通过；只有额度内的新词才可放行
    passed = (not out or within_allowance) and not manual

    counts = {
        "checked": checked,
        "out_of_scope": len(out),
        "manual_review": len(manual),
        "new_words": len(new_words),
        "allowance": new_word_allowance,
        "exempt_topic_words": exempted,
    }
    return VocabularyReport(
        passed=passed,
        checked_words=checked,
        out_of_scope=[] if within_allowance else out,
        manual_review=manual,
        new_words=new_words,
        counts=counts,
    )


def extract_words(text: str) -> list[str]:
    """调试与报告用的原始词列表。"""
    return [m.group(0) for m in _TOKEN.finditer(text)]
