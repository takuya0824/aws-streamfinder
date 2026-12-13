import pytest

from app.services import tmdb_client


@pytest.fixture(autouse=True)
def mock_tmdb(monkeypatch):
    async def fake_search_multi(client, query):
        return [
            {
                "id": 1,
                "media_type": "movie",
                "title": "Test Movie",
                "poster_path": "/poster.jpg",
                "release_date": "2020-01-01",
            }
        ]

    async def fake_get_watch_providers(client, media_type, tmdb_id, region):
        return [{"provider_id": 8, "provider_name": "Netflix", "logo_path": "/netflix.png"}]

    monkeypatch.setattr(tmdb_client, "search_multi", fake_search_multi)
    monkeypatch.setattr(tmdb_client, "get_watch_providers", fake_get_watch_providers)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_search_returns_providers(client):
    resp = client.get("/api/search", params={"query": "Test Movie"})
    assert resp.status_code == 200

    data = resp.json()
    assert len(data["results"]) == 1

    result = data["results"][0]
    assert result["title"] == "Test Movie"
    assert result["providers"][0]["provider_name"] == "Netflix"


def test_search_caches_by_normalized_query(client, mock_cache):
    client.get("/api/search", params={"query": "Test Movie"})
    assert "search:multi:test movie" in mock_cache
    assert "providers:movie:1:JP" in mock_cache


def test_cors_not_allowed_by_default(client):
    # 本番の設定（CORS_ALLOW_ORIGINS が空）では、別オリジンに API の結果を読ませない
    resp = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in resp.headers
