"""健康检查：说明模型服务配置是否就绪，绝不回显密钥。"""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..config import safe_config_summary
from ..grammar import describe_capability
from ..store import load_profile

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health(request: Request):
    config = safe_config_summary()
    profile_ok = True
    profile_error = ""
    try:
        profile, version = load_profile()
        word_count = len(profile.known_vocabulary)
        rule_count = len(profile.grammar_whitelist)
    except Exception as exc:
        profile_ok = False
        profile_error = str(exc)
        word_count = rule_count = 0
        version = 0

    ready = profile_ok
    return {
        "status": "ok" if ready else "degraded",
        "llm": config,
        "profile": {
            "ready": profile_ok,
            "error": profile_error,
            "version": version,
            "known_word_count": word_count,
            "grammar_rule_count": rule_count,
        },
        "grammar_capability": describe_capability(),
        "message": "服务与知识档案均正常" if ready else "服务存活，但知识档案读取失败",
    }
