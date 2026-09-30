from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    tmdb_access_token: str
    tmdb_region: str = "JP"
    tmdb_language: str = "ja-JP"
    aws_region: str = "ap-northeast-1"
    dynamodb_table_name: str = "aws-streamfinder-cache"
    dynamodb_endpoint_url: str | None = None
    cache_ttl_seconds: int = 60 * 60 * 24

    class Config:
        env_file = ".env"


settings = Settings()
