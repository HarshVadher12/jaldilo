import json
from decimal import Decimal
from pathlib import Path

from app.scraper.adapters.jsonld import parse_jsonld_products, parse_product_cards
from app.scraper.extract import extract_products
from app.scraper.http import RateLimiter, backoff
from app.scraper.matching import Candidate, Quantity, best_match, parse_quantity

FIX = Path(__file__).resolve().parents[1] / "app" / "scraper" / "fixtures"


def test_parse_quantity_normalises_units():
    assert parse_quantity("500 ml") == Quantity(500, "ml")
    assert parse_quantity("0.5 L") == Quantity(500, "ml")
    assert parse_quantity("Aashirvaad Atta 5kg") == Quantity(5000, "g")
    assert parse_quantity("2 x 500 ml") == Quantity(1000, "ml")
    assert parse_quantity("6 pieces") == Quantity(6, "pc")
    assert parse_quantity("no size here") is None


def test_match_requires_same_pack_size():
    cands = [Candidate(1, "Amul Taaza Toned Milk", "Amul", "500 ml")]
    hit, _ = best_match("Amul Taaza Homogenised Toned Milk", "Amul", "0.5 L", cands)
    assert hit and hit.id == 1
    miss, _ = best_match("Amul Taaza Toned Milk", "Amul", "1 L", cands)
    assert miss is None  # same name, different size => different product


def test_match_rejects_other_brand():
    cands = [Candidate(1, "Tata Salt Iodised", "Tata", "1 kg")]
    hit, _ = best_match("Catch Iodised Salt", "Catch", "1 kg", cands)
    assert hit is None


def test_extract_blinkit_shape():
    recs = extract_products(json.loads((FIX / "blinkit_search_sample.json").read_text()))
    by_name = {r["name"]: r for r in recs}
    milk = by_name["Amul Taaza Toned Fresh Milk"]
    assert milk["price"] == Decimal("34.00") and milk["in_stock"] and milk["quantity_label"] == "500 ml"
    oil = by_name["Fortune Sunlite Refined Sunflower Oil"]
    assert oil["price"] == Decimal("145.00") and oil["mrp"] == Decimal("190.00") and not oil["in_stock"]
    assert "Fresh deals" not in by_name  # banner without price is ignored


def test_extract_zepto_shape_paise_and_split_objects():
    recs = extract_products(json.loads((FIX / "zepto_search_sample.json").read_text()), price_divisor=100)
    by_name = {r["name"]: r for r in recs}
    assert by_name["Amul Taaza Toned Milk Pouch"]["price"] == Decimal("32.00")
    assert by_name["Amul Taaza Toned Milk Pouch"]["quantity_label"] == "500 ml"
    assert by_name["Tata Salt Iodised"]["in_stock"] is False


def test_jsonld_and_css_fallback():
    html = """<html><script type="application/ld+json">
      {"@context":"https://schema.org","@type":"ItemList","itemListElement":[
        {"@type":"ListItem","item":{"@type":"Product","name":"Tata Salt","sku":"T1","brand":{"name":"Tata"},
          "offers":{"@type":"Offer","price":"28.00","availability":"https://schema.org/OutOfStock"}}}]}
    </script>
    <div class="card" data-sku="M1"><h3>Maggi 70 g</h3><span class="price">₹14</span></div></html>"""
    ld = parse_jsonld_products(html)
    assert ld[0]["name"] == "Tata Salt" and ld[0]["price"] == Decimal("28.00") and ld[0]["in_stock"] is False
    cards = parse_product_cards(html, {"card": "div.card", "name": "h3", "price": ".price"})
    assert cards == [{"sku": "M1", "name": "Maggi 70 g", "price": Decimal("14.00"), "mrp": None,
                      "in_stock": True, "url": None}]


def test_backoff_bounded_and_rate_limiter():
    assert all(0 <= backoff(a) <= 30 for a in range(10))
    rl = RateLimiter(rate=5, per=60)
    for _ in range(5):
        rl.acquire()  # burst up to capacity without blocking
    assert rl.tokens < 1
