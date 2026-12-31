from functools import lru_cache

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


class SeedSettings(BaseSettings):

    model_config = SettingsConfigDict(
        env_prefix="NOVACART_SEED_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    base_url: str = "http://127.0.0.1:8001"

    admin_email: str = "admin@novacart.example"

    customers: int = Field(
        default=100,
        ge=1,
        le=1000,
    )

    products: int = Field(
        default=50,
        ge=1,
        le=1000,
    )

    orders: int = Field(
        default=300,
        ge=1,
        le=5000,
    )

    random_state: int = 42


@lru_cache
def get_seed_settings() -> SeedSettings:

    return SeedSettings()