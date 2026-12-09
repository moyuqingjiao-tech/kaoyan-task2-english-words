"""第三关 API 自动化测试：18 项，全部真实运行。"""
import sqlite3

from backend.config import DB_ENV_VAR, get_db_path
from backend.main import app
from fastapi.testclient import TestClient

APPLE = {"word": "apple", "meaning": "苹果", "part_of_speech": "名词", "example": "I like apples."}
BOOK = {"word": "BOOK", "meaning": "书", "part_of_speech": "名词", "example": "This is a book."}


def test_01_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_02_initial_words(client):
    r = client.get("/api/words")
    assert r.status_code == 200
    assert r.json()["count"] == 5
    assert len(r.json()["words"]) == 5


def test_03_create_apple(client):
    r = client.post("/api/words", json=APPLE)
    assert r.status_code == 201
    assert r.json()["word"] == "apple"
    assert r.json()["id"] > 0


def test_04_get_apple(client):
    client.post("/api/words", json=APPLE)
    words = client.get("/api/words?q=apple").json()["words"]
    assert len(words) == 1
    r = client.get("/api/words/" + str(words[0]["id"]))
    assert r.status_code == 200
    assert r.json()["meaning"] == "苹果"


def test_05_create_book_uppercase(client):
    r = client.post("/api/words", json=BOOK)
    assert r.status_code == 201
    assert r.json()["word"] == "BOOK"


def test_06_duplicate_book_rejected(client):
    client.post("/api/words", json=BOOK)
    r = client.post("/api/words", json={"word": "book", "meaning": "书", "part_of_speech": "名词", "example": "x"})
    assert r.status_code == 409


def test_07_empty_word_rejected(client):
    payload = dict(APPLE, word="   ")
    r = client.post("/api/words", json=payload)
    assert r.status_code == 422


def test_08_missing_field_rejected(client):
    payload = {"word": "apple", "meaning": "苹果"}
    r = client.post("/api/words", json=payload)
    assert r.status_code == 422


def test_09_update_meaning(client):
    client.post("/api/words", json=APPLE)
    wid = client.get("/api/words?q=apple").json()["words"][0]["id"]
    r = client.put("/api/words/" + str(wid), json=dict(APPLE, meaning="苹果（已修改）"))
    assert r.status_code == 200
    assert r.json()["meaning"] == "苹果（已修改）"
    assert r.json()["updated_at"]


def test_10_update_to_existing_word_rejected(client):
    client.post("/api/words", json=APPLE)
    client.post("/api/words", json=BOOK)
    wid = client.get("/api/words?q=apple").json()["words"][0]["id"]
    r = client.put("/api/words/" + str(wid), json=dict(APPLE, word="bOoK"))
    assert r.status_code == 409


def test_11_delete_apple(client):
    client.post("/api/words", json=APPLE)
    wid = client.get("/api/words?q=apple").json()["words"][0]["id"]
    r = client.delete("/api/words/" + str(wid))
    assert r.status_code == 204


def test_12_deleted_word_gone(client):
    client.post("/api/words", json=APPLE)
    wid = client.get("/api/words?q=apple").json()["words"][0]["id"]
    client.delete("/api/words/" + str(wid))
    assert client.get("/api/words/" + str(wid)).status_code == 404
    assert client.get("/api/words?q=apple").json()["count"] == 0


def test_13_get_missing_id_404(client):
    assert client.get("/api/words/99999").status_code == 404


def test_14_update_missing_id_404(client):
    assert client.put("/api/words/99999", json=APPLE).status_code == 404


def test_15_delete_missing_id_404(client):
    assert client.delete("/api/words/99999").status_code == 404


def test_16_search_english_and_chinese(client):
    client.post("/api/words", json=APPLE)
    assert client.get("/api/words?q=APPLE").json()["count"] == 1
    assert client.get("/api/words?q=苹果").json()["count"] == 1


def test_17_new_connection_reads_persisted_data(client):
    client.post("/api/words", json=APPLE)
    path = get_db_path()
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute("SELECT word, meaning FROM words WHERE lower(word) = 'apple'").fetchall()
    finally:
        conn.close()
    assert rows == [("apple", "苹果")]


def test_18_service_restart_keeps_data(tmp_path, monkeypatch):
    """模拟关闭并重新启动后端服务：同一数据库文件，数据不丢失。"""
    db_path = tmp_path / "restart.db"
    monkeypatch.setenv(DB_ENV_VAR, str(db_path))
    with TestClient(app) as first:
        assert first.post("/api/words", json=APPLE).status_code == 201
    with TestClient(app) as second:
        r = second.get("/api/words?q=apple")
        assert r.status_code == 200
        assert r.json()["count"] == 1
        assert r.json()["words"][0]["meaning"] == "苹果"


# ---------- 第三关最终复验新增测试 A-E ----------

def test_19_fresh_db_first_start_imports_initial(tmp_path, monkeypatch):
    """A：全新数据库第一次启动，自动导入五个初始词。"""
    monkeypatch.setenv(DB_ENV_VAR, str(tmp_path / "fresh.db"))
    with TestClient(app) as c:
        r = c.get("/api/words")
        assert r.status_code == 200
        assert r.json()["count"] == 5
        conn = sqlite3.connect(str(get_db_path()))
        marker = conn.execute("SELECT value FROM app_meta WHERE key='initial_words_imported'").fetchone()
        conn.close()
        assert marker == ("1",)


def test_20_restart_keeps_existing_data(tmp_path, monkeypatch):
    """B：新增一个单词，关闭服务再用同一数据库启动，数据保持。"""
    db = tmp_path / "restart2.db"
    monkeypatch.setenv(DB_ENV_VAR, str(db))
    with TestClient(app) as first:
        assert first.post("/api/words", json=APPLE).status_code == 201
        before = first.get("/api/words").json()["count"]
    with TestClient(app) as second:
        after = second.get("/api/words?q=apple")
        assert after.status_code == 200
        assert after.json()["count"] == 1
        assert second.get("/api/words").json()["count"] == before


def test_21_delete_all_then_restart_stays_empty(tmp_path, monkeypatch):
    """C：删除全部单词后重启，必须仍为零条，不得重新导入初始词。"""
    db = tmp_path / "emptied.db"
    monkeypatch.setenv(DB_ENV_VAR, str(db))
    with TestClient(app) as first:
        ids = [w["id"] for w in first.get("/api/words").json()["words"]]
        for wid in ids:
            assert first.delete("/api/words/" + str(wid)).status_code == 204
        assert first.get("/api/words").json()["count"] == 0
    with TestClient(app) as second:
        assert second.get("/api/words").json()["count"] == 0


def test_22_add_after_empty_then_restart(tmp_path, monkeypatch):
    """D：空库后手动新增 orange，重启只保留 orange。"""
    db = tmp_path / "empty_then_add.db"
    monkeypatch.setenv(DB_ENV_VAR, str(db))
    orange = {"word": "orange", "meaning": "橙子", "part_of_speech": "名词", "example": "I like oranges."}
    with TestClient(app) as first:
        for w in first.get("/api/words").json()["words"]:
            first.delete("/api/words/" + str(w["id"]))
        assert first.post("/api/words", json=orange).status_code == 201
    with TestClient(app) as second:
        data = second.get("/api/words").json()
        assert data["count"] == 1
        assert data["words"][0]["word"] == "orange"


def test_23_legacy_db_upgrade_keeps_rows_and_marker(tmp_path, monkeypatch):
    """E：旧数据库（无 app_meta）升级，原有记录完整保留且只补标记。"""
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE words (id INTEGER PRIMARY KEY AUTOINCREMENT, word TEXT NOT NULL, "
        "meaning TEXT NOT NULL, part_of_speech TEXT NOT NULL, example TEXT NOT NULL, "
        "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    conn.execute(
        "INSERT INTO words (word, meaning, part_of_speech, example) VALUES (?,?,?,?)",
        ("legacyword", "旧数据", "名词", "legacy example"),
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv(DB_ENV_VAR, str(db))
    with TestClient(app) as c:
        data = c.get("/api/words").json()
        assert data["count"] == 1
        assert data["words"][0]["word"] == "legacyword"
        conn = sqlite3.connect(str(db))
        marker = conn.execute("SELECT value FROM app_meta WHERE key='initial_words_imported'").fetchone()
        conn.close()
        assert marker == ("1",)
