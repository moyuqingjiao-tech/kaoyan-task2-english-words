"""D 组：语法边界测试 22-25。"""
from __future__ import annotations

from app.grammar import check_grammar

BASE_RULES = {"一般现在时", "第三人称单数", "be 动词"}


def test_22_simple_present_passes():
    """22. 白名单内的简单句通过。"""
    report = check_grammar(["I like my school.", "The school is big.", "He likes the ball."], BASE_RULES)
    assert report.status == "passed"
    assert report.issues == []


def test_23_out_of_scope_structure_detected():
    """23. 明显超出白名单的结构被识别。"""
    cases = [
        ("I will go to school.", "一般将来时"),
        ("I went to school.", "一般过去时"),
        ("The cat is sleeping.", "现在进行时"),
        ("I have seen the cat.", "现在完成时"),
        ("The ball is played by him.", "被动语态"),
    ]
    for sentence, expected in cases:
        report = check_grammar([sentence], BASE_RULES)
        rules = [i.rule for i in report.issues]
        assert report.status == "rejected", f"{sentence} -> {report.status}"
        assert expected in rules, f"{sentence} -> {rules}"


def test_24_uncertain_goes_to_manual_review():
    """24. 无法可靠判断的结构进入人工复核，不假装通过。"""
    long_sentence = "I like my school and my school is big and the tree is big and the sky is blue and I am happy."
    report = check_grammar([long_sentence], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False
    assert report.manual_review


def test_25_model_grammar_claim_not_trusted():
    """25. 模型返回的 grammar_used 与实际内容不一致时不能直接通过。

    校验只看正文句子，不接收模型的语法声明。
    """
    from app.engine import evaluate_material
    from app.schemas import Profile

    profile = Profile.model_validate({
        "student_id": "t",
        "known_vocabulary": ["i", "go", "to", "school", "the", "cat", "is", "sleeping", "my", "big"],
        "grammar_whitelist": [{"name": "一般现在时", "rule": ""}],
    })
    # 模型可能声称 grammar_used = ["一般现在时"]，但句子实际是进行时
    _, grammar, status = evaluate_material(
        title="My Cat",
        sentences=["The cat is sleeping."],
        content="The cat is sleeping.",
        profile=profile,
    )
    assert status == "rejected"
    assert any(i.rule == "现在进行时" for i in grammar.issues)
