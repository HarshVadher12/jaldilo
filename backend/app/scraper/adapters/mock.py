"""Mock adapter: serves fixtures/mock_feed.json as if it came from each platform.

It goes through exactly the same pipeline (matching, upsert, history) as the
live adapters, so the demo exercises the real code path. Set
MOCK_PRICE_JITTER=true to simulate prices/stock moving between refreshes.
"""
import json
import random
from decimal import Decimal
from pathlib import Path

from ..base import PlatformAdapter, RawListing

FEED = Path(__file__).resolve().parent.parent / "fixtures" / "mock_feed.json"


class MockAdapter(PlatformAdapter):
    requires_live_access = False

    def __init__(self, slug: str, jitter: bool = False):
        feed = json.loads(FEED.read_text(encoding="utf-8"))
        meta = feed["platforms"][slug]
        self.slug, self.name, self.base_url, self.brand_color = slug, meta["name"], meta["base_url"], meta["color"]
        self.items = feed["listings"][slug]
        self.jitter = jitter

    def search(self, query: str, max_pages: int = 3) -> list[RawListing]:
        tokens = query.lower().split()
        out = []
        for it in self.items:
            haystack = f"{it.get('brand', '')} {it['name']} {it.get('category', '')}".lower()
            if tokens and not all(t in haystack for t in tokens):
                continue
            price = Decimal(str(it["price"]))
            in_stock = it.get("in_stock", True)
            if self.jitter:
                price = max(Decimal("1"), price + random.choice([-2, -1, 0, 0, 0, 1, 2]))
                in_stock = in_stock if random.random() > 0.05 else not in_stock
            out.append(RawListing(
                platform=self.slug, platform_sku=it["sku"], name=it["name"], brand=it.get("brand"),
                quantity_label=it.get("unit"), price=price,
                mrp=Decimal(str(it["mrp"])) if it.get("mrp") else None, in_stock=in_stock,
                image_url=it.get("image_url"), product_url=f"{self.base_url}/prn/{it['sku']}",
                delivery_eta_minutes=it.get("eta"), category=it.get("category"), raw=it,
            ))
        return out
