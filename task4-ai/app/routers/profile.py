"""知识档案接口：只有家长侧可以读写；模型永远没有写通道。"""
from __future__ import annotations

from fastapi import APIRouter

from ..schemas import Profile
from ..store import export_document, import_profile, load_profile, save_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile():
    profile, version = load_profile()
    return {"profile": profile.model_dump(), "version": version}


@router.put("")
def put_profile(payload: Profile):
    version = save_profile(payload)
    return {"profile": payload.model_dump(), "version": version, "message": "档案已更新"}


@router.get("/export")
def export_profile():
    profile, version = load_profile()
    return export_document(profile, version)


@router.post("/import")
def import_profile_route(payload: dict):
    # 校验失败抛 ProfileError，由全局处理器转 400；此时原档案不会被写入
    profile, version = import_profile(payload)
    return {"profile": profile.model_dump(), "version": version, "message": "档案已导入"}
