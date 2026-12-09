"""请求 / 响应模型：字段空白统一转为 422 校验错误。"""
from pydantic import BaseModel, ConfigDict, field_validator


class WordFields(BaseModel):
    word: str
    meaning: str
    part_of_speech: str
    example: str

    @field_validator("word", "meaning", "part_of_speech", "example")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("字段不能为空")
        return value.strip()


class WordCreate(WordFields):
    pass


class WordUpdate(WordFields):
    pass


class WordOut(WordFields):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: str
    updated_at: str
