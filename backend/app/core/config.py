from functools import lru_cache

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Shortest Route Planner API"
    app_version: str = "0.1.0"
    environment: str = "development"
    valhalla_url: HttpUrl = HttpUrl("http://valhalla:8002")
    valhalla_connect_timeout_seconds: float = Field(default=2.0, gt=0)
    valhalla_read_timeout_seconds: float = Field(default=15.0, gt=0)
    valhalla_request_timeout_seconds: float = Field(default=20.0, gt=0)
    valhalla_max_snap_distance_meters: float = Field(default=1000.0, gt=0)
    valhalla_max_distance_disable_hierarchy_culling_meters: int = Field(
        default=500_000, gt=0
    )
    routing_dataset_identifier: str | None = None
    readiness_cache_seconds: float = Field(default=30.0, gt=0)
    matrix_max_destinations: int = Field(default=15, ge=1, le=15)
    matrix_max_concurrency: int = Field(default=4, ge=1, le=16)
    matrix_request_timeout_seconds: float = Field(default=60.0, gt=0)
    matrix_cache_max_entries: int = Field(default=256, ge=1)
    matrix_cache_ttl_seconds: float = Field(default=300.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
