import httpx

from app.config import settings

BASE_URL = "https://api.themoviedb.org/3"
SEARCHABLE_MEDIA_TYPES = {"movie", "tv"}


def _auth_headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.tmdb_access_token}",
        "accept": "application/json",
    }


async def search_multi(client: httpx.AsyncClient, query: str) -> list[dict]:
    """Search TMDb for movies and TV shows matching query, filtered to top results."""
    response = await client.get(
        f"{BASE_URL}/search/multi",
        headers=_auth_headers(),
        params={
            "query": query,
            "language": settings.tmdb_language,
            "include_adult": "false",
        },
    )
    response.raise_for_status()
    data = response.json()

    items = []
    for raw in data.get("results", []):
        media_type = raw.get("media_type")
        if media_type not in SEARCHABLE_MEDIA_TYPES:
            continue
        items.append(
            {
                "id": raw["id"],
                "media_type": media_type,
                "title": raw.get("title") or raw.get("name") or "",
                "poster_path": raw.get("poster_path"),
                "release_date": raw.get("release_date") or raw.get("first_air_date"),
            }
        )
    return items[:8]


async def get_watch_providers(
    client: httpx.AsyncClient, media_type: str, tmdb_id: int, region: str
) -> list[dict]:
    """Fetch flatrate (subscription-included) watch providers for a title in a region."""
    response = await client.get(
        f"{BASE_URL}/{media_type}/{tmdb_id}/watch/providers",
        headers=_auth_headers(),
    )
    response.raise_for_status()
    data = response.json()

    region_data = data.get("results", {}).get(region, {})
    flatrate = region_data.get("flatrate", [])
    return [
        {
            "provider_id": p["provider_id"],
            "provider_name": p["provider_name"],
            "logo_path": p.get("logo_path"),
        }
        for p in flatrate
    ]
