"""FastAPI 应用入口：API + 静态前端 + 统一错误处理。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR
from .crud import ConflictError, DatabaseError, NotFoundError
from .database import init_db
from .routers import words


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_ready = True
    try:
        init_db()
    except Exception as exc:  # 数据库不可用时仍启动服务，由 API 返回清晰错误
        app.state.db_ready = False
        app.state.db_error = str(exc)
    yield


app = FastAPI(
    title="英语伴学 · 单词 API",
    description="第三关：FastAPI + SQLite 真实后端与前后端连接",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ConflictError)
async def conflict_handler(request: Request, exc: ConflictError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(DatabaseError)
async def database_handler(request: Request, exc: DatabaseError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


app.include_router(words.router)

# API 与 /docs 路由在前，静态前端挂载在后；同源请求，无需 CORS
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
