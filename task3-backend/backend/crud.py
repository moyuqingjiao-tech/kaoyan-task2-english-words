"""数据库读写：全部使用参数化 SQL，重复由数据库唯一索引拦截。"""
import sqlite3

from .database import connect

SELECT_COLUMNS = "id, word, meaning, part_of_speech, example, created_at, updated_at"


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    """英文单词重复（忽略大小写），由数据库唯一索引触发。"""


class DatabaseError(Exception):
    """数据库连接、读取或写入失败。"""


def _fetch_one(word_id: int):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT " + SELECT_COLUMNS + " FROM words WHERE id = ?", (word_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_words(keyword: str | None = None) -> list[dict]:
    conn = None
    try:
        conn = connect()
        if keyword and keyword.strip():
            like = "%" + keyword.strip().lower() + "%"
            rows = conn.execute(
                "SELECT " + SELECT_COLUMNS + " FROM words "
                "WHERE lower(word) LIKE ? OR lower(meaning) LIKE ? ORDER BY id",
                (like, like),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT " + SELECT_COLUMNS + " FROM words ORDER BY id"
            ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.Error as exc:
        raise DatabaseError("数据库读取失败：" + str(exc)) from exc
    finally:
        if conn:
            conn.close()


def get_word(word_id: int) -> dict:
    try:
        row = _fetch_one(word_id)
    except sqlite3.Error as exc:
        raise DatabaseError("数据库读取失败：" + str(exc)) from exc
    if row is None:
        raise NotFoundError("ID 为 " + str(word_id) + " 的单词不存在")
    return row


def create_word(fields: dict) -> dict:
    conn = None
    try:
        conn = connect()
        cursor = conn.execute(
            "INSERT INTO words (word, meaning, part_of_speech, example) VALUES (?, ?, ?, ?)",
            (fields["word"], fields["meaning"], fields["part_of_speech"], fields["example"]),
        )
        new_id = cursor.lastrowid
        conn.commit()
    except sqlite3.IntegrityError as exc:
        if conn:
            conn.rollback()
        raise ConflictError("英文单词 “" + fields["word"] + "” 已存在（不区分大小写）") from exc
    except sqlite3.Error as exc:
        if conn:
            conn.rollback()
        raise DatabaseError("数据库写入失败：" + str(exc)) from exc
    finally:
        if conn:
            conn.close()
    return get_word(new_id)


def update_word(word_id: int, fields: dict) -> dict:
    conn = None
    try:
        conn = connect()
        cursor = conn.execute(
            "UPDATE words SET word = ?, meaning = ?, part_of_speech = ?, example = ?, "
            "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (fields["word"], fields["meaning"], fields["part_of_speech"], fields["example"], word_id),
        )
        if cursor.rowcount == 0:
            conn.rollback()
            raise NotFoundError("ID 为 " + str(word_id) + " 的单词不存在")
        conn.commit()
    except sqlite3.IntegrityError as exc:
        if conn:
            conn.rollback()
        raise ConflictError("英文单词 “" + fields["word"] + "” 已存在（不区分大小写）") from exc
    except sqlite3.Error as exc:
        if conn:
            conn.rollback()
        raise DatabaseError("数据库写入失败：" + str(exc)) from exc
    finally:
        if conn:
            conn.close()
    return get_word(word_id)


def delete_word(word_id: int) -> None:
    conn = None
    try:
        conn = connect()
        cursor = conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
        if cursor.rowcount == 0:
            conn.rollback()
            raise NotFoundError("ID 为 " + str(word_id) + " 的单词不存在")
        conn.commit()
    except sqlite3.Error as exc:
        if conn:
            conn.rollback()
        raise DatabaseError("数据库删除失败：" + str(exc)) from exc
    finally:
        if conn:
            conn.close()
