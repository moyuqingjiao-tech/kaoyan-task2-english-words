"""SQLite 连接与建表。路径只从 config.get_db_path() 读取。"""
import json
import sqlite3

from .config import get_db_path, INITIAL_WORDS_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS words (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    word            TEXT    NOT NULL,
    meaning         TEXT    NOT NULL,
    part_of_speech  TEXT    NOT NULL,
    example         TEXT    NOT NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_words_word_lower ON words(lower(word));
"""


def connect() -> sqlite3.Connection:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """首次运行时建表并导入初始词；已有数据库绝不删除重建。"""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
        if count == 0 and INITIAL_WORDS_PATH.exists():
            payload = json.loads(INITIAL_WORDS_PATH.read_text(encoding="utf-8"))
            for item in payload["words"]:
                conn.execute(
                    "INSERT INTO words (word, meaning, part_of_speech, example) VALUES (?, ?, ?, ?)",
                    (item["word"], item["meaning"], item["part_of_speech"], item["example"]),
                )
        conn.commit()
    finally:
        conn.close()
