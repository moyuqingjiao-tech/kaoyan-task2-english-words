"""教学引擎：生成 → 独立校验 → 有限次修复 → 明确结论。

三态出口，绝不含糊：
- passed：词汇与语法都在家长边界内
- rejected：检出明确越界，且修复次数用尽后如实拒绝
- manual_review：规则无法可靠判断，交人工，不算通过
"""
from __future__ import annotations

import re

from .config import MAX_REPAIR_ATTEMPTS
from .grammar import check_grammar
from .prompt_builder import build_generate_messages, build_repair_messages
from .providers import LLMProvider, get_provider
from .providers.base import ProviderBadOutput
from .providers.openai_compat import parse_json_content
from .schemas import (
    GenerateRequest,
    GenerateResponse,
    GrammarReport,
    ModelMaterial,
    Profile,
    ValidateResponse,
    VocabularyReport,
)
from .vocab import check_vocabulary

_TOPIC_TOKEN = re.compile(r"[A-Za-z]+")


class EngineError(Exception):
    def __init__(self, message: str, *, status_code: int = 502, code: str = "engine_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def _merge_vocab_reports(
    title_report: VocabularyReport,
    content_report: VocabularyReport,
    allowance: int,
) -> VocabularyReport:
    """标题与正文分别检查后合并：标题按 Title Case 处理，不做专名推测。"""
    out = title_report.out_of_scope + content_report.out_of_scope
    manual = title_report.manual_review + content_report.manual_review
    new_words = list(dict.fromkeys(title_report.new_words + content_report.new_words))
    within = len(new_words) <= allowance
    passed = (not out or within) and not manual
    return VocabularyReport(
        passed=passed,
        checked_words=title_report.checked_words + content_report.checked_words,
        out_of_scope=[] if within else out,
        manual_review=manual,
        new_words=new_words,
        counts={
            "checked": title_report.checked_words + content_report.checked_words,
            "out_of_scope": len(out),
            "manual_review": len(manual),
            "new_words": len(new_words),
            "allowance": allowance,
        },
    )


def evaluate_material(
    *,
    title: str,
    sentences: list[str],
    content: str,
    profile: Profile,
    new_word_allowance: int = 0,
    topic: str = "",
) -> tuple[VocabularyReport, GrammarReport, str]:
    # 标题同样纳入词汇检查（要求：标题、正文、句子都要检查）。
    # 例外：标题里照抄“家长给的主题词”不算超纲——那是家长自己输入的内容；
    # 正文不豁免，任何一句出现主题词之外的超纲词照样拒绝。
    topic_words = {w.lower() for w in _TOPIC_TOKEN.findall(topic)} if topic else set()
    title_report = check_vocabulary(
        title,
        profile.vocab_keys(),
        new_word_allowance=new_word_allowance,
        is_title=True,
        exempt_words=topic_words,
    ) if title.strip() else VocabularyReport(
        passed=True, checked_words=0, out_of_scope=[], manual_review=[],
        new_words=[], counts={"checked": 0, "out_of_scope": 0, "manual_review": 0, "new_words": 0, "allowance": new_word_allowance},
    )
    content_report = check_vocabulary(
        content, profile.vocab_keys(), new_word_allowance=new_word_allowance
    )
    vocab_report = _merge_vocab_reports(title_report, content_report, new_word_allowance)
    grammar_report = check_grammar(sentences, profile.grammar_names())

    if vocab_report.out_of_scope or grammar_report.status == "rejected":
        status = "rejected"
    elif vocab_report.manual_review or grammar_report.status == "manual_review":
        status = "manual_review"
    else:
        status = "passed"
    return vocab_report, grammar_report, status


def _compose_message(status: str, vocab: VocabularyReport, grammar: GrammarReport) -> str:
    if status == "passed":
        if vocab.new_words:
            return f"内容通过知识边界检查（含 {len(vocab.new_words)} 个额度内新词）"
        return "内容通过知识边界检查"
    if status == "manual_review":
        parts = []
        if vocab.manual_review:
            parts.append(f"{len(vocab.manual_review)} 个词需人工确认")
        if grammar.manual_review:
            parts.append(f"{len(grammar.manual_review)} 处语法需人工复核")
        return "内容未通过知识边界检查：" + "；".join(parts)
    parts = []
    if vocab.out_of_scope:
        words = "、".join(sorted({i.word for i in vocab.out_of_scope})[:10])
        parts.append(f"超纲单词 {len(vocab.out_of_scope)} 处（{words}）")
    if grammar.issues:
        rules = "、".join(sorted({i.rule for i in grammar.issues}))
        parts.append(f"越界语法 {len(grammar.issues)} 处（{rules}）")
    return "内容未通过知识边界检查：" + "；".join(parts)


def _parse_material(raw: str) -> ModelMaterial:
    obj = parse_json_content(raw)
    try:
        return ModelMaterial.model_validate(obj)
    except Exception as exc:
        detail = str(exc).splitlines()[0]
        raise ProviderBadOutput(f"模型 JSON 字段不合法：{detail}") from exc


def _repair_hints(vocab: VocabularyReport, grammar: GrammarReport) -> tuple[list[str], list[str]]:
    words = sorted({i.word for i in vocab.out_of_scope})
    grammar_hints = sorted({f"{i.rule}（第 {i.sentence_index + 1} 句）" for i in grammar.issues})
    return words, grammar_hints


def generate(
    request: GenerateRequest,
    profile: Profile,
    profile_version: int,
    provider: LLMProvider | None = None,
) -> GenerateResponse:
    llm = get_provider(provider)

    messages = build_generate_messages(
        profile=profile,
        topic=request.topic,
        target_length=request.target_length,
        new_word_count=request.new_word_count,
    )
    material = _parse_material(llm.chat(messages))

    repair_attempts = 0
    repaired = False
    while True:
        vocab, grammar, status = evaluate_material(
            title=material.title,
            sentences=material.sentences,
            content=material.content,
            profile=profile,
            new_word_allowance=request.new_word_count,
            topic=request.topic,
        )
        if status != "rejected":
            break
        if repair_attempts >= MAX_REPAIR_ATTEMPTS:
            break
        repair_attempts += 1
        words, grammar_hints = _repair_hints(vocab, grammar)
        repair_messages = build_repair_messages(
            profile=profile,
            topic=request.topic,
            target_length=request.target_length,
            new_word_count=request.new_word_count,
            previous_content=material.content,
            vocabulary_problems=words,
            grammar_problems=grammar_hints,
        )
        material = _parse_material(llm.chat(repair_messages))
        repaired = True

    message = _compose_message(status, vocab, grammar)
    return GenerateResponse(
        status=status,
        passed=status == "passed",
        vocabulary=vocab,
        grammar=grammar,
        message=message,
        title=material.title,
        content=material.content,
        sentences=material.sentences,
        model=llm.model,
        repair_attempts=repair_attempts,
        repaired=repaired,
        profile_version=profile_version,
        real_model=llm.is_real,
    )


def validate_existing(
    *,
    title: str,
    content: str,
    profile: Profile,
    new_word_allowance: int = 0,
) -> ValidateResponse:
    sentences = [s for s in _split_sentences(content)]
    vocab, grammar, status = evaluate_material(
        title=title,
        sentences=sentences,
        content=content,
        profile=profile,
        new_word_allowance=new_word_allowance,
    )
    return ValidateResponse(
        status=status,
        passed=status == "passed",
        vocabulary=vocab,
        grammar=grammar,
        message=_compose_message(status, vocab, grammar),
    )


def _split_sentences(text: str) -> list[str]:
    import re

    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]
