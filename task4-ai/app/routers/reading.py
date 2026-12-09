"""阅读材料接口：生成与独立检查。"""
from __future__ import annotations

from fastapi import APIRouter, Request

from .. import engine
from ..schemas import GenerateRequest, GenerateResponse, ValidateRequest, ValidateResponse
from ..store import load_profile

router = APIRouter(prefix="/api/reading", tags=["reading"])


@router.post("/generate", response_model=GenerateResponse)
def generate(request: GenerateRequest, http_request: Request):
    profile, version = load_profile()
    # 允许测试或运维通过 app.state.provider 注入 Provider，业务逻辑保持不变
    provider = getattr(http_request.app.state, "provider", None)
    return engine.generate(request, profile, version, provider)


@router.post("/validate", response_model=ValidateResponse)
def validate(request: ValidateRequest):
    profile, _ = load_profile()
    return engine.validate_existing(title=request.title, content=request.content, profile=profile)