"""Schema-tolerant extraction of product records from captured JSON.

Quick-commerce apps render search results from internal JSON APIs whose shape
changes often (widget layouts nest products several levels deep, keys get
renamed). Hard-coding `data["response"]["snippets"][i]["data"]["name"]["text"]`
breaks every few weeks.

Instead we walk the whole JSON tree and pick out any object that *looks like*
a product: it has a name-like key AND a price-like key. Each adapter can
override the alias lists, the price unit (rupees vs paise), etc. When the shape
changes, usually only an alias needs adding — and the fixture tests catch it.
"""
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation

NAME_KEYS = ("name", "product_name", "display_name", "title")
PRICE_KEYS = ("price", "selling_price", "sp", "discounted_price", "offer_price", "sellingPrice")
MRP_KEYS = ("mrp", "max_retail_price", "original_price", "marked_price", "mrpPrice")
SKU_KEYS = ("product_id", "productId", "variant_id", "sku", "prid", "id")
QTY_KEYS = ("unit", "quantity", "pack_size", "packSize", "weight", "variant_name", "formattedPacksize")
BRAND_KEYS = ("brand", "brand_name", "brandName")
IMAGE_KEYS = ("image_url", "imageUrl", "image", "images", "thumbnail")
URL_KEYS = ("product_url", "url", "deeplink", "slug")


def walk(node) -> Iterator[dict]:
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def _first(d: dict, keys: tuple[str, ...]):
    for k in keys:
        if k in d and d[k] not in (None, "", []):
            return d[k]
    return None


def _text(v) -> str | None:
    """Values are sometimes wrapped: {"text": "Amul"} or {"value": "..."}."""
    if isinstance(v, dict):
        v = v.get("text") or v.get("value") or v.get("name")
    if isinstance(v, (str, int, float)):
        return str(v).strip() or None
    return None


def to_money(v, divisor: int = 1) -> Decimal | None:
    if isinstance(v, dict):
        v = v.get("value") or v.get("amount") or v.get("text")
    if isinstance(v, str):
        v = v.replace("₹", "").replace(",", "").strip()
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if d <= 0:
        return None
    return (d / divisor).quantize(Decimal("0.01"))


def _in_stock(d: dict) -> bool:
    for k in ("in_stock", "inStock", "available", "is_available"):
        if k in d:
            return bool(d[k])
    for k in ("out_of_stock", "outOfStock", "is_sold_out", "soldOut"):
        if k in d:
            return not bool(d[k])
    for k in ("inventory", "available_quantity", "availableQuantity", "stock"):
        if isinstance(d.get(k), (int, float)):
            return d[k] > 0
    return True


def _image(v) -> str | None:
    if isinstance(v, list) and v:
        v = v[0]
    if isinstance(v, dict):
        v = v.get("url") or v.get("path") or v.get("src")
    return v if isinstance(v, str) and v.startswith(("http://", "https://")) else None


def _flatten(node: dict) -> dict:
    """APIs often split one product across sibling objects, e.g.
    {"product": {"name": ..}, "productVariant": {"id": .., "packsize": ..}, "sellingPrice": ..}.
    Merge one level of child objects into the parent (parent keys win)."""
    merged: dict = {}
    for v in node.values():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                merged.setdefault(k2, v2)
    merged.update(node)
    return merged


def extract_products(payload, price_divisor: int = 1) -> list[dict]:
    """Return normalised dicts; duplicates (same sku) are collapsed."""
    seen: dict[str, dict] = {}
    for raw_node in walk(payload):
        node = _flatten(raw_node)
        name = _text(_first(node, NAME_KEYS))
        price = to_money(_first(node, PRICE_KEYS), price_divisor)
        if not name or price is None:
            continue
        sku = _text(_first(node, SKU_KEYS)) or f"{name}|{_text(_first(node, QTY_KEYS)) or ''}"
        if sku in seen:
            continue
        seen[sku] = {
            "sku": sku,
            "name": name,
            "price": price,
            "mrp": to_money(_first(node, MRP_KEYS), price_divisor),
            "brand": _text(_first(node, BRAND_KEYS)),
            "quantity_label": _text(_first(node, QTY_KEYS)),
            "in_stock": _in_stock(node),
            "image_url": _image(_first(node, IMAGE_KEYS)),
            "url": _text(_first(node, URL_KEYS)),
            "raw": node,
        }
    return list(seen.values())
