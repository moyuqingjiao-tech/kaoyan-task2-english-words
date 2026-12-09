"""D 组：语法边界测试 22-25。
G 组：无谓语动词短语的误判修复（37-46），对应 GPT 第四关复验意见。
"""
from __future__ import annotations

from app.grammar import check_grammar, predicate_verbs, _detect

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


# ---------------------------------------------------------------------------
# 37-46：没有谓语动词的短语不能被判成一般现在时（GPT 第四关复验意见）
# 规则位置：grammar.py 的 predicate_verbs() 与 present_evidence 判定
# ---------------------------------------------------------------------------

def test_37_red_ball_manual_review():
    """A. The red ball. 没有谓语动词 → manual_review，不得 passed。"""
    report = check_grammar(["The red ball."], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False
    assert "一般现在时" not in [i.rule for i in report.issues]


def test_38_big_cat_manual_review():
    """B. A big cat. 没有谓语动词 → manual_review。"""
    report = check_grammar(["A big cat."], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False


def test_39_happy_family_manual_review():
    """C. My happy family. 没有谓语动词 → manual_review。"""
    report = check_grammar(["My happy family."], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False


def test_40_be_verb_sentence_passes():
    """D. The ball is red. 命中 be 动词白名单 → passed。"""
    features, notes = _detect("The ball is red.")
    assert "be_verb" in features
    assert notes == []
    report = check_grammar(["The ball is red."], BASE_RULES)
    assert report.status == "passed"


def test_41_present_simple_recognised():
    """E. I like apples. 命中一般现在时白名单 → passed，且确实检出一般现在时。"""
    features, _ = _detect("I like apples.")
    assert "present_simple" in features
    assert check_grammar(["I like apples."], BASE_RULES).status == "passed"


def test_42_third_person_singular_recognised():
    """F. He likes apples. → 一般现在时 + 第三人称单数都命中。"""
    features, _ = _detect("He likes apples.")
    assert {"present_simple", "third_person"} <= features
    assert check_grammar(["He likes apples."], BASE_RULES).status == "passed"


def test_43_past_still_detected_not_present():
    """G. I went to school. → 仍然识别一般过去时，且不得再被判成一般现在时。"""
    features, _ = _detect("I went to school.")
    assert "past" in features
    assert "present_simple" not in features
    assert check_grammar(["I went to school."], BASE_RULES).status == "rejected"


def test_44_continuous_still_detected():
    """H. The cat is sleeping. → 仍然识别现在进行时。"""
    features, _ = _detect("The cat is sleeping.")
    assert "continuous" in features
    assert check_grammar(["The cat is sleeping."], BASE_RULES).status == "rejected"


def test_45_modal_still_detected():
    """I. I can play. → 仍然识别情态动词结构，且不额外误判一般现在时。"""
    features, _ = _detect("I can play.")
    assert "modal" in features
    assert "present_simple" not in features
    rules = [i.rule for i in check_grammar(["I can play."], BASE_RULES).issues]
    assert "情态动词" in rules


def test_46_unknown_verb_goes_to_manual_review():
    """J. 认不出谓语动词的句子必须 manual_review；认得出才允许继续判断。"""
    # 词表里没有的"动词"不当证据
    assert predicate_verbs(["the", "zorp", "ball"]) == set()
    report = check_grammar(["The zorp ball."], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False
    # 认得出的才放行判断
    assert predicate_verbs(["i", "like", "it"]) == {"like"}
    assert check_grammar(["I like it."], BASE_RULES).status == "passed"


# ---------------------------------------------------------------------------
# 47-56：动词形式分栏——过去分词不得被当成一般现在时（GPT 第二次复验意见）
# 结构保证：VERB_PRESENT_FORMS 只由「原形 + 三单」组成，不从其他形式反推
# ---------------------------------------------------------------------------

def test_47_present_simple_passes():
    """A. I like apples. → 一般现在时，passed。"""
    features, _ = _detect("I like apples.")
    assert "present_simple" in features
    assert check_grammar(["I like apples."], BASE_RULES).status == "passed"


def test_48_third_person_passes():
    """B. He likes apples. → 一般现在时 + 三单，passed。"""
    features, _ = _detect("He likes apples.")
    assert {"present_simple", "third_person"} <= features
    assert check_grammar(["He likes apples."], BASE_RULES).status == "passed"


def test_49_gone_not_present_simple():
    """C. Gone home. → 不是一般现在时，manual_review。"""
    features, notes = _detect("Gone home.")
    assert "present_simple" not in features
    assert notes
    report = check_grammar(["Gone home."], BASE_RULES)
    assert report.status == "manual_review"
    assert report.passed is False


def test_50_eaten_not_present_simple():
    """D. The food eaten. → 不是一般现在时，manual_review。"""
    features, _ = _detect("The food eaten.")
    assert "present_simple" not in features
    assert check_grammar(["The food eaten."], BASE_RULES).status == "manual_review"


def test_51_written_not_present_simple():
    """E. The book written. → 不是一般现在时，manual_review。"""
    features, _ = _detect("The book written.")
    assert "present_simple" not in features
    assert check_grammar(["The book written."], BASE_RULES).status == "manual_review"


def test_52_perfect_without_present_simple():
    """F. I have eaten. → 现在完成时，不附带一般现在时。"""
    features, _ = _detect("I have eaten.")
    assert "perfect" in features
    assert "present_simple" not in features
    rules = [i.rule for i in check_grammar(["I have eaten."], BASE_RULES).issues]
    assert rules == ["现在完成时"]


def test_53_past_without_present_simple():
    """G. I saw a cat. → 一般过去时，不附带一般现在时。"""
    features, _ = _detect("I saw a cat.")
    assert "past" in features
    assert "present_simple" not in features
    rules = [i.rule for i in check_grammar(["I saw a cat."], BASE_RULES).issues]
    assert rules == ["一般过去时"]


def test_54_continuous_still_detected():
    """H. The cat is sleeping. → 现在进行时。"""
    features, _ = _detect("The cat is sleeping.")
    assert "continuous" in features
    assert check_grammar(["The cat is sleeping."], BASE_RULES).status == "rejected"


def test_55_modal_without_present_simple():
    """I. I can play. → 情态动词，不附带一般现在时。"""
    features, _ = _detect("I can play.")
    assert "modal" in features
    assert "present_simple" not in features


def test_56_present_forms_only_base_and_third_person():
    """J. 一般现在时词表只允许「原形 + 三单」；所有不规则过去分词都被排除。"""
    from app import grammar as g

    # 结构保证：不是"排除法"推导出来的
    assert g.VERB_PRESENT_FORMS == g.BASE_FORMS | g.THIRD_PERSON_FORMS

    # 逐项检查：词表里的过去分词，只要与原形不同，就不得出现在一般现在时证据里
    irregular = {"gone", "seen", "eaten", "taken", "written", "given", "drawn", "flown",
                 "fallen", "begun", "sung", "swum", "known", "broken"}
    changed = g.PARTICIPLE_FORMS - g.BASE_FORMS
    assert changed, "过去分词集合不应为空"
    assert not (changed & g.VERB_PRESENT_FORMS), "过去分词混进了一般现在时证据"
    for word in irregular & g.PARTICIPLE_FORMS:
        assert word not in g.VERB_PRESENT_FORMS
    for word in ("gone", "seen", "eaten", "taken", "written", "given"):
        assert word in g.PARTICIPLE_FORMS
        assert word not in g.VERB_PRESENT_FORMS

    # 词表外的 broken 走"未检出谓语"分支，同样不会放行
    assert check_grammar(["The book broken."], BASE_RULES).status == "manual_review"
