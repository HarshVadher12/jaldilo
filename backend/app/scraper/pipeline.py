"""Scrape -> match -> upsert pipeline.

    for each enabled platform adapter:
        for each query in the watch-list:
            listings = adapter.search(query)            # fetch + parse (platform specific)
        for each listing:
            product = sku_memory or best_match or new   # cross-platform matching
            upsert product_prices (latest snapshot)
            append price_history only if price/stock changed
        record a scrape_runs row (ok / partial / blocked / failed)

Failures are isolated per platform: Zepto being blocked never stops Blinkit
from refreshing, and the old Zepto prices stay visible with their timestamp.
"""
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal
from ..models import Category, Platform, PriceHistory, Product, ProductPrice, ScrapeRun
from .base import AdapterError, BlockedError, NotPermittedError, PlatformAdapter, RawListing
from .matching import Candidate, best_match, match_key

log = logging.getLogger("quickkart.scraper")
_run_lock = threading.Lock()  # never run two pipelines at once (scheduler + manual trigger)

DISCOVERY_QUERIES = ["milk", "atta", "salt", "oil", "noodles", "butter", "bread", "biscuits",
                     "detergent", "soft drink", "eggs"]


def build_adapters(names: list[str] | None = None) -> list[PlatformAdapter]:
    s = get_settings()
    wanted = names or [n.strip() for n in s.scrape_adapters.split(",") if n.strip()]
    adapters: list[PlatformAdapter] = []
    for name in wanted:
        if name == "mock":
            from .adapters.mock import MockAdapter
            adapters += [MockAdapter(slug, jitter=s.mock_price_jitter) for slug in ("blinkit", "zepto", "instamart")]
        elif name in ("blinkit", "zepto", "instamart"):
            from .adapters.platforms import BlinkitAdapter, InstamartAdapter, ZeptoAdapter
            cls = {"blinkit": BlinkitAdapter, "zepto": ZeptoAdapter, "instamart": InstamartAdapter}[name]
            adapters.append(cls(s.scrape_location_lat, s.scrape_location_lon, s.scrape_requests_per_minute))
        else:
            log.warning("Unknown adapter %r ignored", name)
    return adapters


def _platform(db: Session, a: PlatformAdapter) -> Platform:
    p = db.query(Platform).filter(Platform.slug == a.slug).first()
    if not p:
        p = Platform(slug=a.slug, name=a.name, base_url=a.base_url, brand_color=a.brand_color)
        db.add(p)
        db.flush()
    return p


def _queries(db: Session) -> list[str]:
    """Watch-list = every canonical product we track + broad discovery terms."""
    tracked = [f"{p.brand} {p.name}" if p.brand and p.brand.lower() not in p.name.lower() else p.name
               for p in db.query(Product).filter(Product.vendor_id.is_(None), Product.is_active.is_(True))]
    seen, out = set(), []
    for q in DISCOVERY_QUERIES + tracked:
        if q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out


def upsert_listings(db: Session, platform: Platform, listings: list[RawListing]) -> tuple[int, int]:
    """Returns (prices_updated, products_created)."""
    now = datetime.now(timezone.utc)
    canon = db.query(Product).filter(Product.vendor_id.is_(None)).all()
    candidates = [Candidate(p.id, p.name, p.brand, p.quantity_label) for p in canon]
    sku_map = {pp.platform_sku: pp for pp in
               db.query(ProductPrice).filter(ProductPrice.platform_id == platform.id).all()}
    categories = {c.slug: c for c in db.query(Category).all()}
    updated = created = 0

    for li in listings:
        existing = sku_map.get(li.platform_sku)
        score = existing.match_score if existing else None
        if existing:
            product_id = existing.product_id  # 1. SKU memory
        else:
            cand, score = best_match(li.name, li.brand, li.quantity_label, candidates)  # 2-4
            if cand:
                product_id = cand.id
            else:  # 5. unseen product -> new canonical entry
                cat = next((c for slug, c in categories.items() if li.category and slug in li.category), None)
                prod = Product(name=li.name, brand=li.brand, quantity_label=li.quantity_label,
                               image_url=li.image_url, category_id=cat.id if cat else None,
                               match_key=match_key(li.name, li.brand, li.quantity_label))
                db.add(prod)
                db.flush()
                candidates.append(Candidate(prod.id, prod.name, prod.brand, prod.quantity_label))
                product_id, score, created = prod.id, 100.0, created + 1

        pp = existing or db.query(ProductPrice).filter_by(product_id=product_id, platform_id=platform.id).first()
        changed = pp is None or pp.price != li.price or pp.in_stock != li.in_stock
        if pp is None:
            pp = ProductPrice(product_id=product_id, platform_id=platform.id)
            db.add(pp)
        pp.platform_sku, pp.platform_name = li.platform_sku, li.name
        pp.price, pp.mrp, pp.in_stock = li.price, li.mrp, li.in_stock
        pp.delivery_eta_minutes, pp.product_url = li.delivery_eta_minutes, li.product_url
        pp.match_score, pp.scraped_at = score, now
        sku_map[li.platform_sku] = pp
        if changed:  # history only on change: keeps the table small at 1 run / 15 min
            db.add(PriceHistory(product_id=product_id, platform_id=platform.id,
                                price=li.price, in_stock=li.in_stock, observed_at=now))
        # fill a missing canonical image from any platform
        prod = db.get(Product, product_id)
        if prod and not prod.image_url and li.image_url:
            prod.image_url = li.image_url
        updated += 1
    return updated, created


def run_platform(db: Session, adapter: PlatformAdapter, queries: list[str], max_pages: int = 3) -> ScrapeRun:
    s = get_settings()
    run = ScrapeRun(platform_slug=adapter.slug, status="running")
    db.add(run)
    platform = _platform(db, adapter)
    db.commit()

    if adapter.requires_live_access and not s.allow_live_scraping:
        run.status, run.error = "skipped", "ALLOW_LIVE_SCRAPING is false (review ToS/robots.txt first)"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        return run

    listings: dict[str, RawListing] = {}
    errors: list[str] = []
    try:
        for q in queries:
            try:
                for li in adapter.search(q, max_pages=max_pages):
                    listings.setdefault(li.platform_sku, li)
            except (BlockedError, NotPermittedError):
                raise
            except AdapterError as exc:  # one bad query shouldn't kill the run
                errors.append(f"{q!r}: {exc}")
            except Exception as exc:  # parser bug, browser crash...
                log.exception("adapter %s failed on %r", adapter.slug, q)
                errors.append(f"{q!r}: {type(exc).__name__}: {exc}")
        run.listings_seen = len(listings)
        run.prices_updated, run.products_created = upsert_listings(db, platform, list(listings.values()))
        run.status = "partial" if errors else "ok"
        run.error = "\n".join(errors[:20]) or None
        platform.last_success_at = datetime.now(timezone.utc)
        platform.last_error = run.error
    except BlockedError as exc:
        db.rollback()
        run.status, run.error, platform.last_error = "blocked", str(exc), str(exc)
    except NotPermittedError as exc:
        db.rollback()
        run.status, run.error, platform.last_error = "skipped", str(exc), str(exc)
    except Exception as exc:
        db.rollback()
        log.exception("pipeline failed for %s", adapter.slug)
        run.status, run.error, platform.last_error = "failed", f"{type(exc).__name__}: {exc}", str(exc)
    finally:
        run.finished_at = datetime.now(timezone.utc)
        db.merge(run)
        db.merge(platform)
        db.commit()
        adapter.close()
    return run


def run_pipeline(only: list[str] | None = None, queries: list[str] | None = None, max_pages: int = 3,
                 session_factory=SessionLocal, adapter_names: list[str] | None = None,
                 wait: bool = False) -> list[dict]:
    # Scheduler/manual triggers skip if a run is in progress; seed/CLI pass wait=True.
    if not _run_lock.acquire(blocking=wait, timeout=120 if wait else -1):
        log.info("pipeline already running; skipping this trigger")
        return []
    try:
        db = session_factory()
        try:
            qs = queries or _queries(db)
            results = []
            for adapter in build_adapters(adapter_names):
                if only and adapter.slug not in only:
                    continue
                run = run_platform(db, adapter, qs, max_pages)
                results.append({"platform": run.platform_slug, "status": run.status,
                                "listings": run.listings_seen, "updated": run.prices_updated,
                                "created": run.products_created, "error": run.error})
                log.info("scrape %s: %s", adapter.slug, results[-1])
            return results
        finally:
            db.close()
    finally:
        _run_lock.release()
