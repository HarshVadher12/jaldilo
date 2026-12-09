"""Shared helpers for product serialisation and slugs."""
import re
from decimal import Decimal

from ..models import Product
from ..schemas import ProductOut


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def discount_pct(price: Decimal | None, mrp: Decimal | None) -> int | None:
    if price is None or mrp is None or mrp <= 0 or price >= mrp:
        return None
    return int(round((mrp - price) / mrp * 100))


def product_out(p: Product) -> ProductOut:
    out = ProductOut.model_validate(p)
    out.discount_pct = discount_pct(p.price, p.mrp)
    out.stock = p.inventory.quantity if p.inventory else 0
    return out
