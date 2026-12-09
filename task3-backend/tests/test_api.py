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
