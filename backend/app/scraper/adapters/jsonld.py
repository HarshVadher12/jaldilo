"""requests + BeautifulSoup adapter for server-rendered stores.

Many grocery sites (and quick-commerce product *detail* pages) embed
schema.org Product data as JSON-LD for SEO. That's the most stable thing to
parse: it is a public, documented format the site *wants* machines to read.
Fallback: CSS selectors, configured per site.
"""
import json
from decimal import Decimal
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from ..base import PlatformAdapter, RawListing
from ..extract import to_money
from ..http import PoliteSession


def parse_jsonld_products(html: str, base_url: str = "") -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for node in nodes:
            if isinstance(node, dict) and node.get("@type") == "ItemList":
                nodes.extend(el.get("item", el) for el in node.get("itemListElement", []))
                continue
            if not isinstance(node, dict) or node.get("@type") != "Product":
                continue
            offer = node.get("offers") or {}
            if isinstance(offer, list):
                offer = offer[0] if offer else {}
            price = to_money(offer.get("price") or offer.get("lowPrice"))
            if price is None:
                continue
            brand = node.get("brand")
            weight = node.get("weight")
            qty = node.get("size") or (weight.get("value") if isinstance(weight, dict) else weight)
            out.append({
                "sku": str(node.get("sku") or node.get("productID") or node.get("name")),
                "name": node.get("name"),
                "brand": brand.get("name") if isinstance(brand, dict) else brand,
                "price": price,
                "in_stock": "InStock" in str(offer.get("availability", "InStock")),
                "image_url": node["image"][0] if isinstance(node.get("image"), list) else node.get("image"),
                "url": urljoin(base_url, node.get("url") or offer.get("url") or ""),
                "quantity_label": str(qty) if qty else None,
            })
    return out


def parse_product_cards(html: str, selectors: dict[str, str], base_url: str = "") -> list[dict]:
    """Fallback DOM parsing, e.g. selectors={"card": "div.product", "name": "h3", "price": ".price"}."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for card in soup.select(selectors["card"]):
        name_el, price_el = card.select_one(selectors["name"]), card.select_one(selectors["price"])
        if not name_el or not price_el:
            continue
        price = to_money(price_el.get_text(strip=True))
        if price is None:
            continue
        link = card.select_one("a[href]")
        mrp_el = card.select_one(selectors["mrp"]) if selectors.get("mrp") else None
        out.append({
            "sku": card.get("data-sku") or name_el.get_text(strip=True),
            "name": name_el.get_text(strip=True),
            "price": price,
            "mrp": to_money(mrp_el.get_text(strip=True)) if mrp_el else None,
            "in_stock": not card.select_one(selectors.get("oos", ".out-of-stock")),
            "url": urljoin(base_url, link["href"]) if link else None,
        })
    return out


class JsonLdSearchAdapter(PlatformAdapter):
    """Generic paginated HTML search: /search?q=...&page=N until a page is empty."""

    def __init__(self, slug: str, name: str, base_url: str, search_path: str, rpm: int = 20):
        self.slug, self.name, self.base_url, self.search_path = slug, name, base_url, search_path
        self.http = PoliteSession(requests_per_minute=rpm)

    def search(self, query: str, max_pages: int = 3) -> list[RawListing]:
        results: dict[str, RawListing] = {}
        for page in range(1, max_pages + 1):
            url = urljoin(self.base_url, self.search_path.format(q=quote_plus(query), page=page))
            recs = parse_jsonld_products(self.http.get(url).text, self.base_url)
            new = [r for r in recs if r["sku"] not in results]
            if not new:
                break  # empty or repeated page => end of pagination
            for r in new:
                results[r["sku"]] = RawListing(
                    platform=self.slug, platform_sku=r["sku"], name=r["name"], brand=r.get("brand"),
                    quantity_label=r.get("quantity_label"), price=Decimal(r["price"]),
                    in_stock=r["in_stock"], image_url=r.get("image_url"), product_url=r.get("url"),
                )
        return list(results.values())
