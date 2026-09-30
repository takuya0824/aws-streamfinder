from pydantic import BaseModel


class Provider(BaseModel):
    provider_id: int
    provider_name: str
    logo_path: str | None = None


class SearchResultItem(BaseModel):
    id: int
    media_type: str
    title: str
    poster_path: str | None = None
    release_date: str | None = None
    providers: list[Provider] = []


class SearchResponse(BaseModel):
    query: str
    region: str
    results: list[SearchResultItem]
