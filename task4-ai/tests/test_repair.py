"""E 组：超纲修复机制测试 26-30。"""
from __future__ import annotations

import json

from app.engine import generate
from app.providers.mock import MockProvider
from app.schemas import GenerateRequest

GOOD = {
    "title": "My School",
    "content": "I like my school. The school is big. I am happy.",
    "sentences": ["I like my school.", "The school is big.", "I am happy."],
    "vocabulary_used": ["I", "like", "my", "school", "the", "is", "big", "am", "happy"],
    "grammar_used": ["一般现在时", "be 动词"],
    "difficulty": "beginner",
}

BAD_BEAUTIFUL = {
    "title": "My School",
    "content": "My school is beautiful. I like it.",
    "sentences": ["My school is beautiful.", "I like it."],
    "vocabulary_used": ["my", "school", "is", "beautiful", "I", "like", "it"],
    "grammar_used": ["一般现在时"],
    "difficulty": "beginner",
}

BAD_BECAUSE = {
    "title": "My School",
    "content": "I like my school because it is big.",
    "sentences": ["I like my school because it is big."],
    "vocabulary_used": ["I", "like", "my", "school", "because", "it", "is", "big"],
    "grammar_used": ["一般现在时"],
    "difficulty": "beginner",
}


def _raw(payload) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _request() -> GenerateRequest:
    return GenerateRequest(topic="My School", target_length=5, new_word_count=0)


def test_26_first_out_of_scope_then_repaired(profile):
    """26. 第一次生成超纲，修复后通过。"""
    provider = MockProvider([_raw(BAD_BEAUTIFUL), _raw(GOOD)])
    result = generate(_request(), profile, 1, provider)
    assert result.status == "passed"
    assert result.passed is True
    assert result.repair_attempts == 1
    assert result.repaired is True


def test_27_two_failures_then_rejected(profile):
    """27. 连续两次修复仍失败，最终拒绝。"""
    provider = MockProvider([_raw(BAD_BEAUTIFUL), _raw(BAD_BECAUSE), _raw(BAD_BEAUTIFUL)])
    result = generate(_request(), profile, 1, provider)
    assert result.status == "rejected"
    assert result.passed is False
    assert result.repair_attempts == 2


def test_28_never_more_than_two_repairs(profile):
    """28. 不允许超过两次自动修复（总调用次数 = 1 + 2）。"""
    provider = MockProvider([_raw(BAD_BEAUTIFUL), _raw(BAD_BECAUSE), _raw(BAD_BEAUTIFUL)])
    generate(_request(), profile, 1, provider)
    assert len(provider.calls) == 3
    assert provider.remaining == 0


def test_29_failure_not_marked_passed(profile):
    """29. 失败结果不能标记为 passed=true，且问题清单非空。"""
    provider = MockProvider([_raw(BAD_BEAUTIFUL), _raw(BAD_BECAUSE), _raw(BAD_BEAUTIFUL)])
    result = generate(_request(), profile, 1, provider)
    assert result.passed is False
    assert result.status == "rejected"
    assert result.vocabulary.out_of_scope
    assert "未通过" in result.message


def test_30_repair_revalidates_every_time(profile):
    """30. 修复后必须重新执行词汇与语法检查（能发现新引入的问题）。

    证据链：第 1 次修复的提示里带着上一轮的 beautiful；第 2 次修复的提示里带着
    这一轮新查出的 because —— 说明每一轮都重新跑过校验，而不是沿用旧结论。
    """
    provider = MockProvider([_raw(BAD_BEAUTIFUL), _raw(BAD_BECAUSE), _raw(BAD_BEAUTIFUL)])
    result = generate(_request(), profile, 1, provider)

    first_repair_prompt = provider.calls[1][-1]["content"]
    second_repair_prompt = provider.calls[2][-1]["content"]
    assert "beautiful" in first_repair_prompt
    assert "because" in second_repair_prompt

    # 最终结论基于最后一版材料，仍如实报告超纲
    assert result.status == "rejected"
    assert "beautiful" in [i.word.lower() for i in result.vocabulary.out_of_scope]
