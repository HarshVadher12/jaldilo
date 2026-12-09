# Data extraction: how prices are collected (Task 1)

## Ground rules first

Quick-commerce sites protect their data with Cloudflare, bot detection and
CAPTCHAs, and their terms of service generally restrict automated access. This
project's position:

1. **Prefer permitted sources.** Official/partner APIs or affiliate feeds, a
   written data agreement, or data the platform publishes for machines
   (schema.org JSON-LD on product pages). For a real product this is the only
   approach that survives.
2. **Where browser automation is permitted**, behave like a careful client:
   identifiable user-agent, `robots.txt` check, low request rate, no parallel
   hammering.
3. **Never defeat protections.** No CAPTCHA solving, stealth plugins,
   fingerprint spoofing or rotating residential proxies to dodge blocks. A
   challenge raises `BlockedError`; the pipeline backs off and keeps showing the
   last good price with its timestamp.

Live adapters are therefore **off by default** (`ALLOW_LIVE_SCRAPING=false`), and
the demo runs on a mock feed that goes through the exact same pipeline.

## Investigation: finding where the data really comes from

1. Open the site in Chrome, set a delivery location, open **DevTools → Network → Fetch/XHR**.
2. Search "milk". Find the request whose response contains product names and prices
   (search the response bodies for "Amul").
3. Note: URL pattern, method, required headers/cookies, how pagination works
   (offset param or infinite scroll), price units (rupees vs paise), where stock
   and delivery-ETA live.
4. Save a sample response as a **test fixture** so parser changes are caught by tests.

Findings that shape the design:

* Results are rendered client-side from internal JSON APIs → **intercept the JSON**, don't parse the DOM.
* Prices and stock depend on the dark store serving your location → the browser context sets **geolocation** (`SCRAPE_LOCATION_LAT/LON`).
* Response shapes are nested widget layouts that change often → **schema-tolerant extraction**.

## The toolbox, and when each tool is used

| Tool | Where in the code | When |
|---|---|---|
| `requests` + `PoliteSession` | `scraper/http.py` | Plain JSON APIs or server-rendered HTML. Adds robots.txt check, token-bucket rate limit, retries with backoff, `Retry-After`, challenge detection. |
| **BeautifulSoup** | `scraper/adapters/jsonld.py` | Server-rendered pages: parse `<script type="application/ld+json">` Product/ItemList data first (stable, public format), fall back to CSS selectors. Paginates `?page=N` until an empty/repeated page. |
| **Playwright** | `scraper/adapters/browser.py` | JS-heavy sites (Blinkit, Zepto, Instamart). Real Chromium, `en-IN` locale, geolocation, `page.on("response")` captures the search API JSON; infinite scroll = pagination. |
| JSON parsing | `scraper/extract.py` | Walks the whole JSON tree and picks objects that look like products (name-like key + price-like key), merging sibling objects (`product` + `productVariant` + `sellingPrice`). Per-platform `price_divisor` handles paise. |

### Why "intercept the API" beats CSS selectors

```python
def on_response(resp):
    if self.api_pattern.search(resp.url) and resp.ok:
        payloads.append(resp.json())        # SKU, price, MRP, stock flag, image – all structured
page.on("response", on_response)
page.goto("https://blinkit.com/s/?q=milk")
```

CSS class names on these sites are hashed (`.tw-1x7…`) and change with every
deploy; the JSON keys change far less often, and contain fields the DOM doesn't
show (SKU id, exact stock).

## Pagination, rate limits and errors

| Concern | Handling |
|---|---|
| Pagination | Playwright: scroll, wait, stop when no new API response arrives or `max_pages` hit. HTTP: `page=N` loop until an empty or repeated page. Results de-duplicated by SKU. |
| Rate limits | Token bucket per adapter (`SCRAPE_REQUESTS_PER_MINUTE`), random 1.2–2 s between scrolls. |
| 429 / 5xx / timeouts | Retry with exponential backoff + full jitter (`0..min(30s, 2^attempt)`), honour `Retry-After`, give up after 5 attempts → `AdapterError`. |
| 403 / CAPTCHA / "Just a moment…" | `BlockedError` → stop that platform for this run, `scrape_runs.status = blocked`, `platforms.last_error` set, UI shows the platform as degraded. Old prices remain with their "updated N min ago". |
| One bad query | Logged into `scrape_runs.error`, run marked `partial`, other queries continue. |
| One platform down | Isolated per platform — Zepto failing never stops Blinkit refreshing. |
| Overlapping runs | Process lock + APScheduler `max_instances=1, coalesce=True`. |

## Scheduled refresh

* `SCRAPE_INTERVAL_MINUTES=30` starts an in-process APScheduler job (with 60 s jitter).
* Manual: admin "Run price refresh now" button → `POST /api/admin/scrape/run`.
* CLI: `python -m app.scraper` (full run) or `python -m app.scraper --platform zepto --query "amul milk" --dry-run` to check an adapter without writing to the DB.
* Watch-list = every tracked canonical product + broad discovery terms ("milk", "atta", …).
* In production with several API replicas: run the CLI from one worker (cron / Celery beat / GitHub Actions schedule) so it executes exactly once.

## Product matching across platforms

Same item, three titles:

```
Blinkit   "Amul Taaza Toned Fresh Milk"          500 ml
Zepto     "Amul Taaza Toned Milk Pouch"          500ml
Instamart "Amul Taaza Homogenised Toned Milk"    0.5 L
```

`scraper/matching.py`, cheapest check first:

1. **SKU memory** – once `(platform, platform_sku)` is matched, it's stored in `product_prices` and never re-matched.
2. **Quantity must be equal** after normalising units (`0.5 L == 500 ml`, `1 kg == 1000 g`, `2 x 500 ml == 1 L`). Different pack sizes are different products — that's why "Amul Taaza 1 L" correctly becomes its own product.
3. **Brand must agree** (with aliases, e.g. "Aashirvad" → "Aashirvaad").
4. **Fuzzy name score** – `rapidfuzz.token_set_ratio` on names with sizes and noise words ("pouch", "fresh", "pack of") removed; ≥ 82 is a match. Score is stored in `product_prices.match_score`.
5. Otherwise create a new canonical product. In production, low-score matches and new products go to an admin review queue; barcodes (EAN/GTIN), when available, short-circuit all of this.

## Delivery time is part of the price

Every offer stores `delivery_eta_minutes` and is shown next to the price. When
two platforms tie on price, the faster one is chosen as "lowest". A natural next
step is a "best value" sort combining price, delivery fee and ETA for the whole
cart (each app has its own free-delivery threshold, so the cheapest *basket*
can differ from the cheapest individual items).

## Scaling beyond the demo

* Move the pipeline to a worker queue (Celery/RQ/Arq), one task per platform × location × query batch.
* Multiple locations: add `location_id` to `product_prices` (prices differ per dark store / pincode).
* Postgres `pg_trgm` index (or OpenSearch) for typo-tolerant search instead of in-memory rapidfuzz.
* Freshness SLO + alerting on `scrape_runs` (e.g. alert if a platform hasn't succeeded for 2 hours).
