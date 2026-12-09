# ⚡ JaldiLo

**A quick-commerce price comparison platform and multi-vendor marketplace.**

JaldiLo is a platform that allows users to compare grocery prices across Blinkit, Zepto and Swiggy Instamart. Along with price comparison, it also provides the option to purchase products from independent local sellers. The platform supports three different roles: customers, vendors and administrators, each with their own set of features and responsibilities.

`FastAPI` · `SQLAlchemy 2` · `PostgreSQL / SQLite` · `React 18 + Vite` · `Playwright` · `BeautifulSoup` · `rapidfuzz` · `APScheduler` · `pytest` · `Docker`

---

## What's included

| Assessment task | Implementation |
|---|---|
| **1 · Price comparison** – Users can search for products, view images, compare prices across different platforms, check discounts, stock availability and delivery estimates. The lowest price is highlighted, along with the last updated time. Users can also filter by platform, set a price range, sort results and switch between card and table views. | `frontend/src/pages/Compare.jsx`, `backend/app/routers/compare.py` |
| **1 · Data extraction** – Each platform has its own adapter for extracting product information. The implementation uses Playwright JSON interception, BeautifulSoup and JSON-LD, along with pagination, rate limits, retries and scheduled data refreshes. It also matches similar products across different platforms. | `backend/app/scraper/`, [`docs/DATA_EXTRACTION.md`](docs/DATA_EXTRACTION.md) |
| **2 · Marketplace** – Customers can browse products, search by category, add items to the cart, checkout, view order history and cancel orders. Vendors can register, manage products, update prices and stock, process orders and check their earnings. Administrators can approve or reject vendors and products, manage categories and view all orders. | `frontend/src/pages/`, `backend/app/routers/` |
| **2 · Additional features** – Orders are separated according to the vendors involved, with commission calculation and payout settlement also included. | `backend/app/services/orders.py` |
| **3 · Backend and database** – Includes the 11 required entities, along with price history and scraping records. The backend provides REST APIs, CRUD operations, database relationships and constraints, JWT authentication, role-based access, validation and error handling. | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| **4 · AI and GitHub** – Covers the AI-assisted development workflow, issues identified in AI-generated code, environment management, CI, Docker and deployment. | [`docs/AI_DEVELOPMENT.md`](docs/AI_DEVELOPMENT.md) |
| **5 · Explanation** – Includes a walkthrough script and notes covering questions that may be asked during the project explanation. | [`docs/EXPLANATION_NOTES.md`](docs/EXPLANATION_NOTES.md) |

The demo data includes three vendors (two approved and one pending), 10 marketplace products and 12 products for price comparison across three platforms. It also includes the sample prices for Blinkit and Zepto mentioned in the assignment, along with two orders. One of these orders is split between both vendors and is partly delivered.

## Quick start (approximately 2 minutes)

The project requires Python 3.11 or later and Node 18 or later.

```bash
# 1. Start the API
cd backend
python -m venv .venv && source .venv/bin/activate
# Windows: .venv\Scripts\activate

pip install -r requirements.txt
cp ../.env.example .env
# Optional - the default settings already work

python -m app.seed
# Creates and populates the SQLite database

uvicorn app.main:app --reload
# API documentation: http://localhost:8000/docs

# 2. Start the frontend in a new terminal
cd frontend
npm install
npm run dev
# Frontend: http://localhost:5173
```

Alternatively, the entire application can be started in a single container with PostgreSQL:

```bash
docker compose up --build
```

The application will be available at `http://localhost:8000`.

### Demo accounts

| Role | Email | Password |
|---|---|---|
| Customer | `priya@example.com` | `Customer@123` |
| Vendor (approved) | `ravi@freshmart.in` | `Vendor@123` |
| Vendor (approved) | `anita@greenbasket.in` | `Vendor@123` |
| Vendor (pending – requires admin approval) | `suresh@desikirana.in` | `Vendor@123` |
| Admin | `admin@jaldilo.dev` | `Admin@123` |

The login page also provides one-click login buttons for all the demo accounts.

### Suggested project walkthrough

1. **Price comparison:** Search for "amul" to see Zepto's ₹32 price highlighted as the lowest. Switch to the Table view, filter the results to Blinkit, sort them by price and try searching with a spelling variation such as "ashirvad ata".

2. **Customer:** Add products from both sellers to the cart and check how the order is divided between them. Complete the checkout process and open *My Orders* to see the order with two separately tracked parts.

3. **Vendor (Ravi):** Open the vendor account and update the new order's status from packed to shipped and then delivered. You can also add or edit a product and check the *Earnings* section.

4. **Admin:** Approve *Desi Kirana Store*, then open *Payouts* to preview and run the settlement process. You can also visit the *Scraper* section and trigger a price refresh.

## Tests

The backend includes 25 tests covering product matching, data parsers, authentication and role-based access control, checkout order splitting, commission calculation and payout settlement.

```bash
cd backend && pytest -q
```

## Price extraction pipeline

The price extraction process can be run using the following commands:

```bash
# Refresh all configured platform adapters
python -m app.scraper

# Run extraction for a particular platform and product
python -m app.scraper --platform zepto --query "amul milk" --dry-run
```

By default, `SCRAPE_ADAPTERS=mock` is used to provide demo data through the actual extraction pipeline.

For live extraction, the Playwright adapters for Blinkit, Zepto and Swiggy Instamart require `ALLOW_LIVE_SCRAPING=true` and `playwright install chromium`.

The live adapters also follow robots.txt rules and configured rate limits. If a bot challenge is encountered, the process stops rather than attempting to bypass it.

More details about the extraction process are available in [`docs/DATA_EXTRACTION.md`](docs/DATA_EXTRACTION.md).

## Project structure

```text
backend/
  app/
    main.py            FastAPI application, CORS, error handlers,
                       serves the built frontend
    config.py          Environment-based settings (.env)
    models.py          SQLAlchemy models (13 tables)
    schemas.py         Pydantic request/response schemas and validation
    security.py        bcrypt, JWT and role-based dependencies
    routers/           auth · compare · catalog · orders · vendor · admin
    services/          order splitting, commission, settlement
                       and catalog helpers
    scraper/
      base.py          Adapter contract, RawListing and error types
      http.py          Request handling with robots rules,
                       rate limits and retries
      extract.py       JSON product extraction
      matching.py      Unit normalisation and fuzzy product matching
      pipeline.py      Fetch → match → upsert → history → run log
      scheduler.py     Scheduled refresh using APScheduler
      adapters/        Mock, Playwright browser, platform
                       and BeautifulSoup JSON-LD adapters
      fixtures/        Mock feeds and API response samples
    seed.py            Demo data
  tests/               Pytest test suite

frontend/src/
  pages/               Compare · Shop · Orders (Cart) · Auth · Vendor · Admin
  state.jsx            Authentication and cart state
  api.js               API request wrapper

docs/                  Architecture, data extraction,
                       AI development log and explanation notes
```

## Configuration

All application settings are managed through environment variables. The available configuration options are listed in [`.env.example`](.env.example).

The `.env` file is excluded from Git. For production deployment, the main settings that need to be configured include `JWT_SECRET`, `DATABASE_URL` (PostgreSQL/Supabase) and `CORS_ORIGINS`.

## Screenshots

The following screenshots show the main sections and functionality of JaldiLo.

| Price comparison | Table view |
|---|---|
| ![compare](docs/screenshots/1_compare.png) | ![table](docs/screenshots/2_table.png) |

| **Cart split by seller** | **Order tracking for each seller** |
|---|---|
| ![cart](docs/screenshots/4_cart.png) | ![orders](docs/screenshots/5_orders.png) |

| **Vendor orders** | **Admin payouts** |
|---|---|
| ![vendor](docs/screenshots/7_vendor_orders.png) | ![payouts](docs/screenshots/9_admin_payouts.png) |
