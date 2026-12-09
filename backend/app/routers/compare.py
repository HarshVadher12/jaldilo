"""Price-comparison API (Task 1).

Search canonical products (vendor_id IS NULL) and return every platform's
latest offer, with the lowest in-stock price flagged.
"""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from rapidfuzz import fuzz, process
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import Category, Platform, PriceHistory, Product, ProductPrice
from ..schemas import ComparedProduct, CompareResponse, OfferOut, PlatformOut, PricePoint
from ..services.catalog import discount_pct

router = APIRouter(prefix="/api/compare", tags=["price comparison"])


def _catalog(db: Session):
    return (db.query(Product)
            .filter(Product.vendor_id.is_(None), Product.is_active.is_(True))
            .options(selectinload(Product.prices).joinedload(ProductPrice.platform),
                     joinedload(Product.category)))


def build_compared(p: Product, platforms: set[str] | None, in_stock_only: bool) -> ComparedProduct | None:
    offers: list[OfferOut] = []
    for pp in p.prices:
        if not pp.platform.is_active:
            continue
        if platforms and pp.platform.slug not in platforms:
            continue
        if in_stock_only and not pp.in_stock:
            continue
        offers.append(OfferOut(
            platform=pp.platform.name, platform_slug=pp.platform.slug, brand_color=pp.platform.brand_color,
            platform_product_name=pp.platform_name, price=pp.price, mrp=pp.mrp,
            discount_pct=discount_pct(pp.price, pp.mrp), in_stock=pp.in_stock,
            delivery_eta_minutes=pp.delivery_eta_minutes, product_url=pp.product_url, scraped_at=pp.scraped_at,
        ))
    if not offers:
        return None

    # Out-of-stock offers can't be "the best price": you can't buy them.
    buyable = [o for o in offers if o.in_stock]
    lowest = highest = None
    if buyable:
        lowest = min(buyable, key=lambda o: (o.price, o.delivery_eta_minutes or 999))  # tie -> faster delivery
        highest = max(buyable, key=lambda o: o.price)
        for o in buyable:
            if o.price == lowest.price:
                o.is_lowest = True
    offers.sort(key=lambda o: (not o.in_stock, o.price))

    return ComparedProduct(
        id=p.id, name=p.name, brand=p.brand, quantity_label=p.quantity_label, image_url=p.image_url,
        category=p.category.name if p.category else None, offers=offers,
        lowest_price=lowest.price if lowest else None,
        lowest_platform=lowest.platform if lowest else None,
        highest_price=highest.price if highest else None,
        savings=(highest.price - lowest.price) if lowest else None,
        last_updated=max(o.scraped_at for o in offers),
    )


@router.get("/search", response_model=CompareResponse)
def search(
    q: str = Query("", max_length=100, description="Product name, e.g. 'amul milk'"),
    platforms: str | None = Query(None, description="comma list of platform slugs, e.g. blinkit,zepto"),
    category: str | None = Query(None, description="category slug"),
    min_price: Decimal | None = Query(None, ge=0),
    max_price: Decimal | None = Query(None, ge=0),
    in_stock: bool = False,
    sort: Literal["price_asc", "price_desc", "savings", "name", "updated"] = "price_asc",
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = _catalog(db)
    if category:
        query = query.join(Category, Product.category_id == Category.id).filter(Category.slug == category)
    base = query
    q = q.strip()
    fuzzy = False
    if q:
        for token in q.split():
            like = f"%{token}%"
            query = query.filter(or_(Product.name.ilike(like), Product.brand.ilike(like)))
    rows = query.all()

    if q and not rows:
        # Typo tolerance: "ashirvad ata" -> "Aashirvaad Atta". Fine for a catalog of
        # thousands; at larger scale use Postgres pg_trgm or a search engine.
        candidates = {p.id: f"{p.brand or ''} {p.name}" for p in base.all()}
        hits = process.extract(q, candidates, scorer=fuzz.WRatio, limit=10, score_cutoff=70)
        ids = [key for _, _, key in hits]
        rows = [p for p in base.filter(Product.id.in_(ids)).all()] if ids else []
        fuzzy = bool(rows)

    wanted = {s.strip() for s in platforms.split(",") if s.strip()} if platforms else None
    results = [c for p in rows if (c := build_compared(p, wanted, in_stock))]

    if min_price is not None:
        results = [r for r in results if r.lowest_price is not None and r.lowest_price >= min_price]
    if max_price is not None:
        results = [r for r in results if r.lowest_price is not None and r.lowest_price <= max_price]

    big = Decimal("1e9")
    sorters = {
        "price_asc": lambda r: (r.lowest_price is None, r.lowest_price or big),
        "price_desc": lambda r: (r.lowest_price is None, -(r.lowest_price or 0)),
        "savings": lambda r: -(r.savings or 0),
        "name": lambda r: r.name.lower(),
        "updated": lambda r: -r.last_updated.timestamp(),
    }
    results.sort(key=sorters[sort])
    results = results[:limit]
    return CompareResponse(query=q, count=len(results), results=results, fuzzy=fuzzy)


@router.get("/platforms", response_model=list[PlatformOut])
def platforms(db: Session = Depends(get_db)):
    return db.query(Platform).order_by(Platform.id).all()


@router.get("/products/{product_id}", response_model=ComparedProduct)
def compare_product(product_id: int, db: Session = Depends(get_db)):
    p = _catalog(db).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    out = build_compared(p, None, False)
    if not out:
        raise HTTPException(404, "No prices recorded for this product yet")
    return out


@router.get("/products/{product_id}/history", response_model=list[PricePoint])
def history(product_id: int, limit: int = Query(200, le=1000), db: Session = Depends(get_db)):
    rows = (db.query(PriceHistory, Platform.slug).join(Platform)
            .filter(PriceHistory.product_id == product_id)
            .order_by(PriceHistory.observed_at.desc()).limit(limit).all())
    return [PricePoint(platform_slug=slug, price=h.price, in_stock=h.in_stock, observed_at=h.observed_at)
            for h, slug in rows]
