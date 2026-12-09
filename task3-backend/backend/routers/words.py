"""单词 API 路由。"""
from fastapi import APIRouter, Query, Request, Response, status

from .. import crud
from ..schemas import WordCreate, WordUpdate

router = APIRouter(prefix="/api", tags=["words"])


@router.get("/health")
def health(request: Request):
    ready = bool(getattr(request.app.state, "db_ready", False))
    return {
        "status": "ok" if ready else "degraded",
        "database": "ready" if ready else "unavailable",
        "message": "服务与数据库均正常" if ready else "服务存活，但数据库初始化失败",
    }


@router.get("/words")
def list_words(q: str | None = Query(default=None, description="英文或中文关键词")):
    words = crud.list_words(q)
    return {"words": words, "count": len(words)}


@router.get("/words/{word_id}")
def get_word(word_id: int):
    return crud.get_word(word_id)


@router.post("/words", status_code=status.HTTP_201_CREATED)
def create_word(payload: WordCreate):
    return crud.create_word(payload.model_dump())


@router.put("/words/{word_id}")
def update_word(word_id: int, payload: WordUpdate):
    return crud.update_word(word_id, payload.model_dump())


@router.delete("/words/{word_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_word(word_id: int):
    crud.delete_word(word_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
