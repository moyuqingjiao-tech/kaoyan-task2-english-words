"""C 组：词汇边界测试 15-21。"""
from __future__ import annotations

from app.vocab import check_vocabulary

WHITELIST = {
    "i", "you", "he", "she", "it", "we", "they", "like", "have", "has", "play", "run",
    "see", "go", "apple", "book", "school", "ball", "cat", "dog", "tree", "sky",
    "red", "big", "small", "happy", "good", "my", "the", "a", "and", "is", "am", "are",
}


def test_15_all_whitelisted_passes():
    """15. 全部使用白名单单词，检查通过。"""
    report = check_vocabulary("I like my school. The school is big.", WHITELIST)
    assert report.passed is True
    assert report.out_of_scope == []
    assert report.checked_words >= 8


def test_16_beautiful_rejected():
    """16. 出现 beautiful，检查失败。"""
    report = check_vocabulary("My school is beautiful.", WHITELIST)
    assert report.passed is False
    assert [i.word for i in report.out_of_scope] == ["beautiful"]


def test_17_because_rejected():
    """17. 出现 because，检查失败。"""
    report = check_vocabulary("I like my school because it is big.", WHITELIST)
    assert report.passed is False
    assert "because" in [i.word.lower() for i in report.out_of_scope]


def test_18_inflections_allowed():
    """18. like/likes、play/plays 的词形变化符合规则。"""
    for text in ["He likes my book.", "The cat plays.", "She plays and runs.", "The books are big."]:
        report = check_vocabulary(text, WHITELIST)
        assert report.out_of_scope == [], f"{text} -> {[i.word for i in report.out_of_scope]}"


def test_19_unknown_plural_rejected():
    """19. 不在白名单的复数形式不能无条件放行。"""
    report = check_vocabulary("I see elephants.", WHITELIST)
    assert report.passed is False
    assert "elephants" in [i.word.lower() for i in report.out_of_scope]


def test_20_punctuation_and_case_not_misjudged():
    """20. 标点、大小写不会导致误判。"""
    report = check_vocabulary("The CAT is big! Is the cat happy?", WHITELIST)
    assert report.out_of_scope == []
    assert report.manual_review == []


def test_21_model_lie_does_not_bypass():
    """21. 模型谎报 vocabulary_used 时，独立校验仍能发现超纲词。

    这里直接对正文取词，不读模型自述字段，验证校验逻辑不依赖模型声明。
    """
    content = "My school is wonderful. I like it."
    report = check_vocabulary(content, WHITELIST)
    assert "wonderful" in [i.word.lower() for i in report.out_of_scope]
    # 同时确认：即使模型声称只用白名单词，也拦得住
    from app.engine import evaluate_material
    from app.schemas import Profile

    profile = Profile.model_validate({
        "student_id": "t",
        "known_vocabulary": sorted(WHITELIST),
        "grammar_whitelist": [{"name": "一般现在时", "rule": ""}],
    })
    vocab, _, status = evaluate_material(
        title="My School", sentences=["My school is wonderful.", "I like it."],
        content=content, profile=profile,
    )
    assert status == "rejected"
    assert "wonderful" in [i.word.lower() for i in vocab.out_of_scope]


def test_36_topic_exempt_only_in_title():
    """36. 标题照抄家长主题词可豁免，但正文出现同样的词照样算超纲。"""
    from app.engine import evaluate_material
    from app.schemas import Profile

    profile = Profile.model_validate({
        "student_id": "t",
        "known_vocabulary": ["i", "like", "the", "cat", "is", "it", "small", "good", "my", "and"],
        "grammar_whitelist": [{"name": "一般现在时", "rule": ""}, {"name": "be 动词", "rule": ""}, {"name": "第三人称单数", "rule": ""}],
    })

    # 标题 = 主题原文（Animal 不在白名单）→ 豁免，正文全在白名单 → 通过
    vocab, grammar, status = evaluate_material(
        title="My Favorite Animal",
        sentences=["I like the cat.", "It is small and good."],
        content="I like the cat. It is small and good.",
        profile=profile,
        topic="My Favorite Animal",
    )
    assert status == "passed", (vocab.model_dump(), grammar.model_dump())

    # 同一个词跑进正文，就不再豁免
    vocab2, _, status2 = evaluate_material(
        title="My Favorite Animal",
        sentences=["The animal is small."],
        content="The animal is small.",
        profile=profile,
        topic="My Favorite Animal",
    )
    assert status2 == "rejected"
    assert "animal" in [i.word.lower() for i in vocab2.out_of_scope]
