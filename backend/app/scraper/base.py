"""Adapter contract for every price source.

Each platform gets one adapter that knows how to *fetch* and *parse* that
platform. Everything after that (matching, storing, history, scheduling) is
platform-agnostic and lives in pipeline.py — so adding Swiggy Instamart or
BigBasket means writing one new adapter, nothing else.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal


class AdapterError(Exception):
    """Recoverable failure for one query (timeout, bad JSON, 5xx after retries)."""


class BlockedError(AdapterError):
    """The platform answered with a bot challenge / 403 / CAPTCHA.

    We deliberately do NOT try to defeat these. The pipeline stops querying that
    platform for this run, marks it degraded, keeps serving the last known
    prices (with their timestamp), and retries on the next schedule.
    """


class NotPermittedError(AdapterError):
    """Live scraping is not enabled, or robots.txt disallows the path."""


@dataclass
class RawListing:
    """One product as seen on one platform, before matching."""
    platform: str
    platform_sku: str
    name: str
    price: Decimal
    mrp: Decimal | None = None
    brand: str | None = None
    quantity_label: str | None = None
    in_stock: bool = True
    image_url: str | None = None
    product_url: str | None = None
    delivery_eta_minutes: int | None = None
    category: str | None = None
    raw: dict = field(default_factory=dict, repr=False)


class PlatformAdapter(ABC):
    slug: str
    name: str
    base_url: str
    brand_color: str = "#666666"
    requires_live_access: bool = True  # real network access -> gated by ALLOW_LIVE_SCRAPING

    @abstractmethod
    def search(self, query: str, max_pages: int = 3) -> list[RawListing]:
        """Return all listings for a search query, following pagination."""

    def close(self) -> None:  # release browsers / sessions
        pass
