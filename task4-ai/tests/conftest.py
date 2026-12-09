"""测试脚手架：每项测试用独立临时档案，正式 data/profile.json 不被污染。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import PROFILE_PATH_ENV  # noqa: E402
from app.schemas import GrammarRule, Profile  # noqa: E402

BASE_PROFILE = {
    "student_id": "test-child-001",
    "known_vocabulary": [
        "I", "you", "he", "she", "it", "we", "they",
        "like", "have", "has", "play", "run", "see", "go",
        "apple", "book", "school", "ball", "cat", "dog", "tree", "sky",
        "red", "big", "small", "happy", "good", "my", "the", "a", "and", "is", "am", "are",
    ],
    "grammar_whitelist": [
        {"name": "一般现在时", "rule": "可以使用一般现在时表达日常行为"},
        {"name": "第三人称单数", "rule": "可以使用 he/she/it + 动词第三人称单数形式"},
        {"name": "be 动词", "rule": "可以使用 am/is/are 作系动词"},
    ],
}


@pytest.fixture()
def profile_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"profile": BASE_PROFILE, "profile_version": 1}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv(PROFILE_PATH_ENV, str(path))
    return path


@pytest.fixture()
def profile() -> Profile:
    return Profile.model_validate(BASE_PROFILE)


@pytest.fixture()
def client(profile_path: Path):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
