"""Cross-platform product matching.

The same item is titled differently on every app:

    Blinkit : "Amul Taaza Toned Fresh Milk"         + "500 ml"
    Zepto   : "Amul Taaza Toned Milk Pouch 500ml"
    Instamart: "Amul Taaza Homogenised Toned Milk (0.5 L)"

Strategy (cheap -> expensive):
1. SKU memory  – once (platform, platform_sku) is matched we store it in
                 product_prices and never re-match it (done in pipeline.py).
2. Hard filter – quantity must be identical after unit normalisation
                 (500 ml == 0.5 L, 1 kg == 1000 g). Different pack sizes are
                 different products, however similar the names.
3. Brand filter– if both sides have a brand, they must agree.
4. Fuzzy score – rapidfuzz token_set_ratio on normalised names; >= threshold wins.
5. Otherwise   – create a new canonical product (flagged for review in prod).
"""
import re
from dataclasses import dataclass

from rapidfuzz import fuzz

UNIT_FACTORS = {
    "g": ("g", 1), "gm": ("g", 1), "gms": ("g", 1), "gram": ("g", 1), "grams": ("g", 1),
    "kg": ("g", 1000), "kgs": ("g", 1000),
    "ml": ("ml", 1), "l": ("ml", 1000), "ltr": ("ml", 1000), "litre": ("ml", 1000), "liter": ("ml", 1000),
    "pc": ("pc", 1), "pcs": ("pc", 1), "piece": ("pc", 1), "pieces": ("pc", 1), "units": ("pc", 1),
}
_QTY_RE = re.compile(
    r"(?:(\d+)\s*[x×]\s*)?(\d+(?:\.\d+)?)\s*(kgs?|gms?|grams?|g|ml|ltr|litre|liter|l|pcs?|pieces?|units)\b",
    re.IGNORECASE,
)
NOISE_WORDS = {
    "pouch", "pack", "packet", "bottle", "jar", "box", "of", "the", "and", "with", "new", "fresh",
    "homogenised", "homogenized", "combo", "value", "refill", "free", "offer", "tetra", "can",
}
BRAND_ALIASES = {"aashirvad": "aashirvaad", "ashirvaad": "aashirvaad", "tata sampann": "tata"}


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    def __str__(self) -> str:
        v = int(self.value) if self.value == int(self.value) else self.value
        return f"{v}{self.unit}"


def parse_quantity(*texts: str | None) -> Quantity | None:
    """Find the first quantity in any of the texts; normalise to g / ml / pc."""
    for text in texts:
        if not text:
            continue
        m = _QTY_RE.search(text)
        if m:
            multiplier = int(m.group(1)) if m.group(1) else 1
            unit, factor = UNIT_FACTORS[m.group(3).lower()]
            return Quantity(round(float(m.group(2)) * factor * multiplier, 3), unit)
    return None


def normalize_brand(brand: str | None) -> str | None:
    if not brand:
        return None
    b = re.sub(r"[^a-z0-9 ]", "", brand.lower()).strip()
    return BRAND_ALIASES.get(b, b) or None


def normalize_name(name: str) -> str:
    text = _QTY_RE.sub(" ", name.lower())
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    for alias, canon in BRAND_ALIASES.items():
        text = re.sub(rf"\b{alias}\b", canon, text)
    tokens = [t for t in text.split() if t not in NOISE_WORDS]
    return " ".join(tokens)


def match_key(name: str, brand: str | None, quantity_label: str | None) -> str:
    """Deterministic key stored on canonical products for exact lookups/debugging."""
    qty = parse_quantity(quantity_label, name)
    tokens = sorted(set(normalize_name(name).split()))
    return f"{normalize_brand(brand) or ''}|{' '.join(tokens)}|{qty or ''}"


@dataclass
class Candidate:
    id: int
    name: str
    brand: str | None
    quantity_label: str | None


def best_match(name: str, brand: str | None, quantity_label: str | None,
               candidates: list[Candidate], threshold: int = 82) -> tuple[Candidate | None, float]:
    qty = parse_quantity(quantity_label, name)
    b = normalize_brand(brand)
    norm = normalize_name(f"{brand or ''} {name}")
    best, best_score = None, 0.0
    for c in candidates:
        c_qty = parse_quantity(c.quantity_label, c.name)
        if qty and c_qty and qty != c_qty:
            continue
        if bool(qty) != bool(c_qty):  # one side has a size and the other doesn't: too risky
            continue
        cb = normalize_brand(c.brand)
        if b and cb and b != cb and not (b in cb or cb in b):
            continue
        score = fuzz.token_set_ratio(norm, normalize_name(f"{c.brand or ''} {c.name}"))
        if score > best_score:
            best, best_score = c, score
    if best_score >= threshold:
        return best, best_score
    return None, best_score
