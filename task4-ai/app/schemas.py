"""Pydantic 数据契约：档案、生成请求、模型输出、校验结果。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .config import (
    MAX_BODY_LENGTH,
    MAX_GRAMMAR_RULES,
    MAX_PROFILE_WORDS,
    MAX_TOPIC_LENGTH,
    MAX_WORD_LENGTH,
)

Status = Literal["passed", "rejected", "manual_review"]


class GrammarRule(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    rule: str = Field(default="", max_length=200)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("语法规则名称不能为空")
        return v


class Profile(BaseModel):
    """孩子的英语知识档案：只有家长能改，模型永远无权修改。"""

    student_id: str = Field(default="test-child-001", max_length=60)
    known_vocabulary: list[str] = Field(default_factory=list)
    grammar_whitelist: list[GrammarRule] = Field(default_factory=list)

    @field_validator("known_vocabulary")
    @classmethod
    def _clean_words(cls, words: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in words:
            word = str(raw).strip()
            if not word:
                continue
            if len(word) > MAX_WORD_LENGTH:
                raise ValueError(f"单词过长（上限 {MAX_WORD_LENGTH} 字符）：{word[:10]}…")
            key = word.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(word)
        if len(cleaned) > MAX_PROFILE_WORDS:
            raise ValueError(f"词汇白名单超出上限 {MAX_PROFILE_WORDS} 个")
        return cleaned

    @field_validator("grammar_whitelist")
    @classmethod
    def _check_rules(cls, rules: list[GrammarRule]) -> list[GrammarRule]:
        if len(rules) > MAX_GRAMMAR_RULES:
            raise ValueError(f"语法白名单超出上限 {MAX_GRAMMAR_RULES} 条")
        names: set[str] = set()
        for rule in rules:
            key = rule.name.lower()
            if key in names:
                raise ValueError(f"语法规则重复：{rule.name}")
            names.add(key)
        return rules

    def vocab_keys(self) -> set[str]:
        return {w.lower() for w in self.known_vocabulary}

    def grammar_names(self) -> set[str]:
        return {r.name for r in self.grammar_whitelist}


class GenerateRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=MAX_TOPIC_LENGTH)
    target_length: int = Field(default=5, ge=1, le=30, description="目标句子数")
    new_word_count: int = Field(default=0, ge=0, le=5, description="允许引入的新词数量")
    profile_version: int | None = Field(default=None, description="指定档案版本，空则用当前版本")

    @field_validator("topic")
    @classmethod
    def _clean_topic(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("主题不能为空")
        return v


class ValidateRequest(BaseModel):
    title: str = Field(default="", max_length=120)
    content: str = Field(min_length=1, max_length=MAX_BODY_LENGTH)


class ModelMaterial(BaseModel):
    """模型必须返回的结构化内容，字段缺失或类型不符都不能算成功。"""

    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=MAX_BODY_LENGTH)
    sentences: list[str] = Field(min_length=1)
    vocabulary_used: list[str] = Field(default_factory=list)
    grammar_used: list[str] = Field(default_factory=list)
    difficulty: str = Field(default="beginner", max_length=30)

    @field_validator("sentences")
    @classmethod
    def _check_sentences(cls, v: list[str]) -> list[str]:
        out = [s.strip() for s in v if str(s).strip()]
        if not out:
            raise ValueError("sentences 不能为空")
        return out


class WordIssue(BaseModel):
    word: str
    position: int
    sentence_index: int
    reason: str


class GrammarIssue(BaseModel):
    sentence_index: int
    sentence: str
    rule: str
    detail: str


class VocabularyReport(BaseModel):
    passed: bool
    checked_words: int
    out_of_scope: list[WordIssue]
    manual_review: list[WordIssue]
    new_words: list[str] = Field(default_factory=list)
    counts: dict[str, int]


class GrammarReport(BaseModel):
    status: Status
    passed: bool
    issues: list[GrammarIssue]
    manual_review: list[GrammarIssue]


class ValidateResponse(BaseModel):
    status: Status
    passed: bool
    vocabulary: VocabularyReport
    grammar: GrammarReport
    message: str


class GenerateResponse(ValidateResponse):
    title: str
    content: str
    sentences: list[str]
    model: str
    repair_attempts: int
    repaired: bool
    profile_version: int
    real_model: bool
