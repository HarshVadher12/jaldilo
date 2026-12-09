"""Application settings, loaded from environment variables / .env file.

Every secret or deploy-specific value lives here so nothing is hard-coded
in the codebase (see .env.example at the repo root).
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "QuickKart"
    environment: str = "development"

    # SQLite for zero-setup local runs; set to a postgres URL in production, e.g.
    # postgresql+psycopg://user:pass@localhost:5432/quickkart (or a Supabase URL)
    database_url: str = "sqlite:///./quickkart.db"

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 12

    cors_origins: str = "http://localhost:5173"

    # Marketplace economics
    default_commission_rate: float = 0.10  # 10 % platform commission
    free_delivery_threshold: float = 199.0
    delivery_fee: float = 25.0

    # Price-comparison pipeline
    scrape_interval_minutes: int = 0  # 0 = scheduler disabled; e.g. 30 in prod
    scrape_adapters: str = "mock"  # comma list: mock,blinkit,zepto
    allow_live_scraping: bool = False  # must be explicitly enabled (ToS / robots review)
    mock_price_jitter: bool = False  # simulate minute-by-minute price movement in demos
    scrape_location_lat: float = 12.9716  # Bengaluru – quick-commerce prices are location-specific
    scrape_location_lon: float = 77.5946
    scrape_requests_per_minute: int = 20

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
