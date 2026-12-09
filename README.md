# ⚡ QuickKart

**Quick-commerce price comparison + multi-vendor marketplace.**
Compare grocery prices across Blinkit, Zepto and Swiggy Instamart, and shop from
independent local sellers – with customer, vendor and admin roles.

`FastAPI` · `SQLAlchemy 2` · `PostgreSQL / SQLite` · `React 18 + Vite` · `Playwright` · `BeautifulSoup` · `rapidfuzz` · `APScheduler` · `pytest` · `Docker`

---

## What's inside

| Assessment task | Where |
|---|---|
| **1 · Price comparison** – search, images, per-platform price, discount, stock, delivery ETA, lowest price highlighted, last-updated time, platform filter, price range, sort, card & table views | `frontend/src/pages/Compare.jsx`, `backend/app/routers/compare.py` |
| **1 · Data extraction** – adapter per platform, Playwright JSON interception, BeautifulSoup/JSON-LD, pagination, rate limits, retries, scheduled refresh, cross-platform matching | `backend/app/scraper/`, [`docs/DATA_EXTRACTION.md`](docs/DATA_EXTRACTION.md) |
| **2 · Marketplace** – customer (browse, search, categories, cart, checkout, order history, cancel), vendor (registration, product CRUD, price & stock, orders, status updates, earnings), admin (approve/reject vendors, products, categories, all orders) | `frontend/src/pages/`, `backend/app/routers/` |
| **2 · Bonus** – vendor-wise order splitting, commission calculation, payout settlement | `backend/app/services/orders.py` |
| **3 · Backend & DB** – 11 required entities (+ price history, scrape runs), REST + CRUD, relationships & constraints, JWT + role-based access, validation, error handling | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| **4 · AI & GitHub** – AI workflow, bugs found in AI code, env management, CI, Docker, deployment | [`docs/AI_DEVELOPMENT.md`](docs/AI_DEVELOPMENT.md) |
| **5 · Explanation** – walkthrough script + likely questions | [`docs/EXPLANATION_NOTES.md`](docs/EXPLANATION_NOTES.md) |

Demo data: 3 vendors (2 approved, 1 pending), 10 marketplace products, 12 compared
products across 3 platforms (the brief's sample prices for Blinkit/Zepto), and two
orders – one split across both vendors and partly delivered.

## Quick start (≈2 minutes)

Requires Python 3.11+ and Node 18+.

```bash
# 1. API
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env                                 # optional – defaults work
python -m app.seed                                      # create + seed SQLite DB
uvicorn app.main:app --reload                           # http://localhost:8000/docs

# 2. Web app (new terminal)
cd frontend
npm install
npm run dev                                             # http://localhost:5173
```

Or as one container with Postgres: `docker compose up --build` → http://localhost:8000

### Demo accounts

| Role | Email | Password |
|---|---|---|
| Customer | `priya@example.com` | `Customer@123` |
| Vendor (approved) | `ravi@freshmart.in` | `Vendor@123` |
| Vendor (approved) | `anita@greenbasket.in` | `Vendor@123` |
| Vendor (pending – approve it as admin) | `suresh@desikirana.in` | `Vendor@123` |
| Admin | `admin@quickkart.dev` | `Admin@123` |

The login page has one-click buttons for these.

### Suggested demo path

1. **Compare** – search "amul": Zepto ₹32 is highlighted as lowest. Switch to *Table* view. Filter to Blinkit only, sort by price, try a typo like "ashirvad ata".
2. **Customer** – add items from both sellers → cart shows the split → pay → *My orders* shows one order with two tracked parts.
3. **Vendor** (Ravi) – mark the new order packed → shipped → delivered; add/edit a product; check *Earnings*.
4. **Admin** – approve *Desi Kirana Store*; *Payouts* → preview → run settlement; *Scraper* → run price refresh.

## Tests

```bash
cd backend && pytest -q        # 25 tests: matching, parsers, auth/RBAC, checkout split, commission, settlement
```

## Price pipeline

```bash
python -m app.scraper                                   # refresh all configured adapters
python -m app.scraper --platform zepto --query "amul milk" --dry-run   # print parsed listings only
```

`SCRAPE_ADAPTERS=mock` (default) feeds demo data through the real pipeline.
Live Playwright adapters (`blinkit,zepto,instamart`) also require
`ALLOW_LIVE_SCRAPING=true` and `playwright install chromium`; they respect
robots.txt and rate limits and stop on bot challenges rather than bypassing them.
See [`docs/DATA_EXTRACTION.md`](docs/DATA_EXTRACTION.md).

## Project structure

```
backend/
  app/
    main.py            FastAPI app, CORS, error handlers, serves built frontend
    config.py          settings from env (.env)
    models.py          SQLAlchemy models (13 tables)
    schemas.py         Pydantic request/response + validation
    security.py        bcrypt, JWT, role dependencies
    routers/           auth · compare · catalog · orders · vendor · admin
    services/          orders (split/commission/settlement) · catalog helpers
    scraper/
      base.py          adapter contract, RawListing, error types
      http.py          polite requests session: robots, rate limit, retries
      extract.py       schema-tolerant JSON product extraction
      matching.py      unit normalisation + fuzzy cross-platform matching
      pipeline.py      fetch → match → upsert → history → run log
      scheduler.py     APScheduler periodic refresh
      adapters/        mock · browser (Playwright base) · platforms · jsonld (BeautifulSoup)
      fixtures/        mock feed + API-shape samples for tests
    seed.py            demo data
  tests/               pytest suite
frontend/src/
  pages/               Compare · Shop · Orders(Cart) · Auth · Vendor · Admin
  state.jsx            auth + cart context
  api.js               fetch wrapper
docs/                  architecture · data extraction · AI log · explanation notes
```

## Configuration

All settings are environment variables – see [`.env.example`](.env.example).
`.env` is git-ignored. For production set at least `JWT_SECRET`, `DATABASE_URL`
(Postgres/Supabase) and `CORS_ORIGINS`.

## Screenshots

| Price comparison | Table view |
|---|---|
| ![compare](docs/screenshots/1_compare.png) | ![table](docs/screenshots/2_table.png) |
| **Cart split by seller** | **Order tracking per seller** |
| ![cart](docs/screenshots/4_cart.png) | ![orders](docs/screenshots/5_orders.png) |
| **Vendor orders** | **Admin payouts** |
| ![vendor](docs/screenshots/7_vendor_orders.png) | ![payouts](docs/screenshots/9_admin_payouts.png) |
