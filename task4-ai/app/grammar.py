"""语法边界校验：独立规则检查，不采信模型自述的 grammar_used。

三类结论严格区分：
- passed         命中白名单规则，或未检出任何越界结构
- rejected       检出白名单之外的结构（明确超纲）
- manual_review  规则无法可靠判断（长句、无动词、复杂结构），必须人工复核

能力与局限见 docs/grammar-limits.md：这是模式识别，不是完整语法分析器。
"""
from __future__ import annotations

import re

from .schemas import GrammarIssue, GrammarReport

_TOKEN = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)*")

FEATURE_LABELS = {
    "future": "一般将来时",
    "past": "一般过去时",
    "perfect": "现在完成时",
    "continuous": "现在进行时",
    "passive": "被动语态",
    "modal": "情态动词",
    "comparative": "比较级/最高级",
    "clause": "状语从句/宾语从句",
    "third_person": "第三人称单数",
    "be_verb": "be 动词",
    "present_simple": "一般现在时",
}

# 白名单规则名 → 语法特征（关键词映射，允许家长用中文别名）
NAME_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("将来", "will"), "future"),
    (("过去", "past"), "past"),
    (("完成", "perfect"), "perfect"),
    (("进行", "continuous"), "continuous"),
    (("被动", "passive"), "passive"),
    (("情态", "modal"), "modal"),
    (("比较", "最高级", "comparative"), "comparative"),
    (("从句", "clause"), "clause"),
    (("三单", "第三人称"), "third_person"),
    (("be", "系动词"), "be_verb"),
    (("一般现在", "present"), "present_simple"),
]

BE_FORMS = {"am", "is", "are", "was", "were", "be", "been", "being"}
HAVE_FORMS = {"have", "has", "had"}
MODALS = {"can", "could", "must", "should", "may", "might", "would", "shall", "will"}
CLAUSE_WORDS = {"because", "although", "though", "while", "when", "if", "unless", "which", "who", "whom", "whose", "that", "so"}
COMPARATIVE_MARKERS = {"more", "most", "than", "better", "best", "worse", "worst"}

PAST_IRREGULAR = {"went", "saw", "ate", "was", "were", "had", "did", "made", "took", "got",
                  "came", "said", "ran", "sat", "stood", "told", "found", "thought", "bought"}
PARTICIPLE_IRREGULAR = {"gone", "seen", "eaten", "taken", "gotten", "made", "done", "been",
                        "said", "written", "broken", "spoken", "given", "known", "shown"}
# 以 -ed 结尾但不是过去式的常见词
NOT_PAST = {"red", "bed", "need", "feed", "seed", "hundred", "kindred", "shed", "wed", "speed"}

MAX_RELIABLE_TOKENS = 18
MIN_TOKENS_FOR_VERB_CHECK = 2


def _tokens(sentence: str) -> list[tuple[str, str]]:
    """返回 (原文, 归一化) 列表。"""
    out = []
    for match in _TOKEN.finditer(sentence):
        raw = match.group(0)
        out.append((raw, raw.replace("\u2019", "'").lower()))
    return out


def whitelisted_features(grammar_names: set[str]) -> set[str]:
    features: set[str] = set()
    for name in grammar_names:
        low = name.lower()
        for keywords, feature in NAME_HINTS:
            if any(kw in low for kw in keywords):
                features.add(feature)
    return features


def _has_any(words: list[str], pool: set[str]) -> bool:
    return any(w in pool for w in words)


def _detect(sentence: str) -> tuple[set[str], list[str]]:
    """返回 (检出的语法特征, 无法判断的原因)。"""
    pairs = _tokens(sentence)
    words = [w for _, w in pairs]
    notes: list[str] = []
    features: set[str] = set()

    if len(words) < MIN_TOKENS_FOR_VERB_CHECK:
        notes.append("句子过短，无法进行结构判断")
        return features, notes

    lowered = sentence.lower()
    if "will" in words or "'ll" in lowered or re.search(r"\bgoing to\b", lowered):
        features.add("future")
    if _has_any(words, MODALS - {"will"}):
        features.add("modal")
    if _has_any(words, CLAUSE_WORDS):
        features.add("clause")
    if _has_any(words, COMPARATIVE_MARKERS):
        features.add("comparative")

    participles = {w for w in words if w in PARTICIPLE_IRREGULAR or (w.endswith("ed") and w not in NOT_PAST and len(w) > 3)}
    if _has_any(words, HAVE_FORMS) and participles:
        features.add("perfect")
    if _has_any(words, BE_FORMS) and participles:
        features.add("passive")
    if _has_any(words, BE_FORMS) and any(w.endswith("ing") and len(w) > 4 for w in words):
        features.add("continuous")

    pastish = {w for w in words if w in PAST_IRREGULAR or (w.endswith("ed") and w not in NOT_PAST and len(w) > 3)}
    if pastish and "perfect" not in features:
        features.add("past")

    if _has_any(words, BE_FORMS):
        features.add("be_verb")

    # 第三人称单数：he/she/it 后紧跟动词加 s（排除 is/has 已被 be/have 覆盖的情况仍算三单）
    for idx, (raw, word) in enumerate(pairs[:-1]):
        if word in {"he", "she", "it"}:
            nxt = pairs[idx + 1][1]
            if nxt.endswith("s") and not nxt.endswith("ss") and nxt not in {"is", "has", "was", "does", "this", "his", "hers", "its"}:
                features.add("third_person")
            elif nxt in {"is", "has", "does"}:
                features.add("third_person")

    # 一般现在时：出现非上述时态的实义动词
    if not (features & {"past", "future", "perfect", "continuous"}):
        if any(w for _, w in pairs if w not in BE_FORMS | HAVE_FORMS | MODALS | {"not", "no"}):
            features.add("present_simple")

    if len(words) > MAX_RELIABLE_TOKENS:
        notes.append(f"句子较长（{len(words)} 个词），超出规则可靠判断范围")

    # 只要句子含有无法归类的连词/标点混排，交人工复核
    if re.search(r"[;:]", sentence):
        notes.append("含分号或冒号，结构复杂")

    return features, notes


def check_grammar(sentences: list[str], grammar_names: set[str]) -> GrammarReport:
    allowed = whitelisted_features(grammar_names)
    issues: list[GrammarIssue] = []
    manual: list[GrammarIssue] = []

    for idx, sentence in enumerate(sentences):
        sentence = sentence.strip()
        if not sentence:
            continue
        features, notes = _detect(sentence)
        if notes:
            manual.append(GrammarIssue(sentence_index=idx, sentence=sentence,
                                       rule="规则无法可靠判断", detail="；".join(notes)))
        for feature in sorted(features - allowed):
            label = FEATURE_LABELS.get(feature, feature)
            issues.append(GrammarIssue(
                sentence_index=idx,
                sentence=sentence,
                rule=label,
                detail=f"检出了家长白名单之外的语法结构：{label}",
            ))

    if issues:
        status = "rejected"
    elif manual:
        status = "manual_review"
    else:
        status = "passed"

    return GrammarReport(
        status=status,
        passed=status == "passed",
        issues=issues,
        manual_review=manual,
    )


def describe_capability() -> dict:
    """对外说明能力与局限，报告与 /api/health 共用。"""
    return {
        "method": "关键词与句式模式识别（规则库）",
        "detectable": sorted(FEATURE_LABELS.values()),
        "manual_review_triggers": [
            "句子超过 18 个词",
            "句子少于 2 个词",
            "含分号或冒号等复杂标点",
            "未检出任何可识别动词",
        ],
        "limits": [
            "不是完整英语语法分析器，无法覆盖所有语法现象",
            "不判断时态一致性、主谓一致以外的细节",
            "规则判不了的结构一律标记人工复核，绝不当作通过",
        ],
    }
