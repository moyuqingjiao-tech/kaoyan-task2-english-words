"""SQLite 连接与建表。路径只从 config.get_db_path() 读取。"""
import json
import sqlite3

from .config import get_db_path, INITIAL_WORDS_PATH

INIT_MARKER = "initial_words_imported"

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_meta (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL
);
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
    """首次初始化导入初始词；已初始化的数据库即使为空也绝不重新导入。

    通过 app_meta 中的初始化标记区分「第一次建库」与「用户主动删空后重启」。
    标记与初始词在同一事务中提交，避免只导入词却没写标记。
    """
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN")
        try:
            marker = conn.execute(
                "SELECT value FROM app_meta WHERE key = ?", (INIT_MARKER,)
            ).fetchone()
            if marker is None:
                # 仅首次初始化 / 旧库升级时检查现有记录：
                # 旧库已有数据 → 只补标记，不重复导入；全新空库 → 导入初始词。
                count = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
                if count == 0 and INITIAL_WORDS_PATH.exists():
                    payload = json.loads(INITIAL_WORDS_PATH.read_text(encoding="utf-8"))
                    for item in payload["words"]:
                        conn.execute(
                            "INSERT INTO words (word, meaning, part_of_speech, example) VALUES (?, ?, ?, ?)",
                            (item["word"], item["meaning"], item["part_of_speech"], item["example"]),
                        )
                conn.execute(
                    "INSERT INTO app_meta (key, value) VALUES (?, ?)",
                    (INIT_MARKER, "1"),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()


def is_initialized() -> bool:
    """初始化标记是否存在（供健康检查读取）。"""
    conn = connect()
    try:
        return conn.execute(
            "SELECT 1 FROM app_meta WHERE key = ?", (INIT_MARKER,)
        ).fetchone() is not None
    finally:
        conn.close()
