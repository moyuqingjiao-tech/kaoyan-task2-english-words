"""FastAPI 入口：API + 静态前端 + 统一错误处理。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR
from .providers.base import ProviderError
from .routers import health, profile, reading
from .store import ProfileError, load_document

LOG_PATH = None  # 预留：本关不写外部日志文件，避免误记密钥


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.ready = True
    try:
        load_document()  # 首次运行写入种子档案；已有档案绝不重建
    except Exception as exc:
        app.state.ready = False
        app.state.error = str(exc)
    yield


app = FastAPI(
    title="英语伴学 · AI 教学引擎",
    description="第四关：大模型接入、词汇与语法边界控制、有限次修复",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(ProviderError)
async def provider_error_handler(request: Request, exc: ProviderError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(ProfileError)
async def profile_error_handler(request: Request, exc: ProfileError):
    return JSONResponse(status_code=400, content={"detail": str(exc), "code": "invalid_profile"})


app.include_router(health.router)
app.include_router(profile.router)
app.include_router(reading.router)

app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
