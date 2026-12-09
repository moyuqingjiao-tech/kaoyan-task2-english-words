"""B 组：知识档案测试 8-14。"""
from __future__ import annotations


def test_08_query_profile(client):
    """8. 查询档案。"""
    r = client.get("/api/profile")
    assert r.status_code == 200
    data = r.json()
    assert data["version"] >= 1
    assert "school" in data["profile"]["known_vocabulary"]
    assert len(data["profile"]["grammar_whitelist"]) == 3


def test_09_add_known_word(client):
    """9. 添加已掌握单词。"""
    data = client.get("/api/profile").json()
    profile = data["profile"]
    profile["known_vocabulary"].append("orange")
    r = client.put("/api/profile", json=profile)
    assert r.status_code == 200
    assert r.json()["version"] == data["version"] + 1
    assert "orange" in client.get("/api/profile").json()["profile"]["known_vocabulary"]


def test_10_remove_known_word(client):
    """10. 删除单词。"""
    data = client.get("/api/profile").json()
    profile = data["profile"]
    profile["known_vocabulary"] = [w for w in profile["known_vocabulary"] if w.lower() != "dog"]
    client.put("/api/profile", json=profile)
    assert "dog" not in [w.lower() for w in client.get("/api/profile").json()["profile"]["known_vocabulary"]]


def test_11_add_grammar_rule(client):
    """11. 添加语法规则。"""
    data = client.get("/api/profile").json()
    profile = data["profile"]
    profile["grammar_whitelist"].append({"name": "现在进行时", "rule": "可以使用 be + doing"})
    r = client.put("/api/profile", json=profile)
    assert r.status_code == 200
    names = [g["name"] for g in client.get("/api/profile").json()["profile"]["grammar_whitelist"]]
    assert "现在进行时" in names


def test_12_export_profile(client):
    """12. 导出档案。"""
    r = client.get("/api/profile/export")
    assert r.status_code == 200
    body = r.json()
    assert "profile" in body and "profile_version" in body


def test_13_import_valid_profile(client):
    """13. 导入合法档案。"""
    payload = {
        "profile": {
            "student_id": "test-child-002",
            "known_vocabulary": ["I", "like", "apple"],
            "grammar_whitelist": [{"name": "一般现在时", "rule": ""}],
        }
    }
    r = client.post("/api/profile/import", json=payload)
    assert r.status_code == 200
    assert r.json()["profile"]["student_id"] == "test-child-002"
    assert client.get("/api/profile").json()["profile"]["known_vocabulary"] == ["I", "like", "apple"]


def test_14_import_illegal_keeps_original(client):
    """14. 非法档案被拒且原档案不变。"""
    before = client.get("/api/profile").json()
    bad = {"profile": {"student_id": "x", "known_vocabulary": "不是数组", "grammar_whitelist": []}}
    r = client.post("/api/profile/import", json=bad)
    assert r.status_code == 400
    after = client.get("/api/profile").json()
    assert after["profile"] == before["profile"]
    assert after["version"] == before["version"]
