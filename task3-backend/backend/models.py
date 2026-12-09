"""单词记录模型（数据库行的只读映射）。"""
from dataclasses import dataclass
import sqlite3


@dataclass
class Word:
    id: int
    word: str
    meaning: str
    part_of_speech: str
    example: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Word":
        return cls(
            id=row["id"],
            word=row["word"],
            meaning=row["meaning"],
            part_of_speech=row["part_of_speech"],
            example=row["example"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
