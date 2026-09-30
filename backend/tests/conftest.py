import os

os.environ.setdefault("TMDB_ACCESS_TOKEN", "test-token")
os.environ.setdefault("DYNAMODB_TABLE_NAME", "test-table")

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import cache


@pytest.fixture(autouse=True)
def mock_cache(monkeypatch):
    store: dict[str, dict] = {}

    def fake_get_cached(key):
        return store.get(key)

    def fake_put_cached(key, payload, ttl_seconds):
        store[key] = payload

    monkeypatch.setattr(cache, "get_cached", fake_get_cached)
    monkeypatch.setattr(cache, "put_cached", fake_put_cached)
    monkeypatch.setattr(cache, "ensure_table_exists", lambda: None)
    return store


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
