"""单词 API 路由。"""
from fastapi import APIRouter, Query, Response, status

from .. import crud
from ..schemas import WordCreate, WordUpdate

router = APIRouter(prefix="/api", tags=["words"])


@router.get("/health")
def health():
    return {"status": "ok", "message": "服务运行正常"}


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
