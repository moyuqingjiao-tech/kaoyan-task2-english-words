"""FastAPI 入口：挂载语音 API、TTS 音频目录与跟读页面。"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routers.speech import router as speech_router

app = FastAPI(
    title="英语伴学 · 第五关语音系统",
    description=(
        "TTS / ASR / 发音评测三项能力分别接入、分别测试。\n\n"
        "- TTS：edge-tts（免密钥，47 个英语声音）\n"
        "- ASR：faster-whisper tiny.en（本地离线，带词级时间戳）\n"
        "- 发音评测：local_rule（自建可解释评分，音素级仅覆盖最小对立对）\n\n"
        "详细能力边界见 /api/health 与 test-report.md。"
    ),
    version="5.0.0",
)
app.include_router(speech_router)


@app.get("/", include_in_schema=False)
async def index():
    page = settings.frontend_dir / "index.html"
    if page.is_file():
        return FileResponse(page, media_type="text/html")
    return RedirectResponse("/docs")


if (settings.frontend_dir / "static").is_dir():
    app.mount("/static", StaticFiles(directory=settings.frontend_dir / "static"), name="static")


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
