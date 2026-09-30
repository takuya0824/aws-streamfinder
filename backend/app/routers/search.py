import asyncio

import httpx
from fastapi import APIRouter, Query

from app.config import settings
from app.schemas import Provider, SearchResponse, SearchResultItem
from app.services import cache, tmdb_client

router = APIRouter()


@router.get("/search", response_model=SearchResponse)
async def search(
    query: str = Query(..., min_length=1),
    region: str | None = Query(default=None),
) -> SearchResponse:
    region = region or settings.tmdb_region
    search_key = f"search:multi:{query.strip().lower()}"

    cached_search = cache.get_cached(search_key)
    if cached_search is not None:
        items = cached_search["items"]
    else:
        async with httpx.AsyncClient(timeout=10.0) as client:
            items = await tmdb_client.search_multi(client, query)
        cache.put_cached(search_key, {"items": items}, settings.cache_ttl_seconds)

    async with httpx.AsyncClient(timeout=10.0) as client:
        results = await asyncio.gather(
            *[_with_providers(client, item, region) for item in items]
        )

    return SearchResponse(query=query, region=region, results=list(results))


async def _with_providers(
    client: httpx.AsyncClient, item: dict, region: str
) -> SearchResultItem:
    provider_key = f"providers:{item['media_type']}:{item['id']}:{region}"

    cached_providers = cache.get_cached(provider_key)
    if cached_providers is not None:
        providers = cached_providers["providers"]
    else:
        providers = await tmdb_client.get_watch_providers(
            client, item["media_type"], item["id"], region
        )
        cache.put_cached(provider_key, {"providers": providers}, settings.cache_ttl_seconds)

    return SearchResultItem(
        id=item["id"],
        media_type=item["media_type"],
        title=item["title"],
        poster_path=item.get("poster_path"),
        release_date=item.get("release_date"),
        providers=[Provider(**p) for p in providers],
    )
