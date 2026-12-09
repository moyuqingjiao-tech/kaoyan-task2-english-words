"""pytest 公共夹具：每个测试使用独立的临时 SQLite 文件，绝不污染正式库。"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import DB_ENV_VAR  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv(DB_ENV_VAR, str(tmp_path / "test_words.db"))
    with TestClient(app) as test_client:
        yield test_client
