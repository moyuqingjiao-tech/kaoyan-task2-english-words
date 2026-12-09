"""知识档案存储：原子写入、版本号、导入导出。

档案只能由家长接口（PUT /import）修改；模型侧没有任何写入通道。
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .config import INITIAL_PROFILE_PATH, MAX_BODY_LENGTH, get_profile_path
from .schemas import Profile

VERSION_KEY = "profile_version"


class ProfileError(Exception):
    """档案层错误，路由层转成 400。"""


def _seed_profile() -> Profile:
    if INITIAL_PROFILE_PATH.exists():
        payload = json.loads(INITIAL_PROFILE_PATH.read_text(encoding="utf-8"))
        return Profile.model_validate(payload["profile"])
    return Profile(
        student_id="test-child-001",
        known_vocabulary=[
            "I", "you", "he", "she", "it", "we", "they", "like", "have", "has",
            "apple", "book", "school", "red", "big", "small", "ball", "happy", "play", "run",
        ],
        grammar_whitelist=[
            {"name": "一般现在时", "rule": "可以使用一般现在时表达日常行为"},
            {"name": "第三人称单数", "rule": "可以使用 he/she/it + 动词第三人称单数形式"},
            {"name": "be 动词", "rule": "可以使用 am/is/are 作系动词"},
        ],
    )


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".profile-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _initialized(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return isinstance(payload, dict) and isinstance(payload.get("profile"), dict)


def load_document() -> dict:
    """读取完整文档；首次运行写入种子档案（只写一次，之后即便为空也不重建）。"""
    path = get_profile_path()
    if not _initialized(path):
        profile = _seed_profile()
        doc = {"profile": profile.model_dump(), VERSION_KEY: 1}
        _atomic_write(path, json.dumps(doc, ensure_ascii=False, indent=2))
        return doc
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.setdefault(VERSION_KEY, 1)
    # 结构不完整时不静默修复，交给调用方决定
    doc["profile"] = Profile.model_validate(doc["profile"]).model_dump()
    return doc


def load_profile() -> tuple[Profile, int]:
    doc = load_document()
    return Profile.model_validate(doc["profile"]), int(doc[VERSION_KEY])


def save_profile(profile: Profile) -> int:
    """整份替换档案，版本号自增。"""
    doc = load_document()
    version = int(doc[VERSION_KEY]) + 1
    _atomic_write(
        get_profile_path(),
        json.dumps({"profile": profile.model_dump(), VERSION_KEY: version}, ensure_ascii=False, indent=2),
    )
    return version


def import_profile(payload: object) -> tuple[Profile, int]:
    """导入前先整份校验，校验失败绝不动原档案。"""
    if not isinstance(payload, dict):
        raise ProfileError("导入内容必须是 JSON 对象")
    raw_profile = payload.get("profile", payload)
    try:
        profile = Profile.model_validate(raw_profile)
    except Exception as exc:  # Pydantic 的报错细节对前端无意义，只留首条
        detail = str(exc).splitlines()[0]
        raise ProfileError(f"档案结构不合法：{detail}") from exc
    version = save_profile(profile)
    return profile, version


def export_document(profile: Profile, version: int) -> dict:
    return {"profile": profile.model_dump(), VERSION_KEY: version}
