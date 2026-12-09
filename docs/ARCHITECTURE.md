# Architecture (Task 3)

## System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[React SPA<br/>Compare · Shop · Vendor · Admin]
  end
  subgraph API[FastAPI]
    AUTH[auth router<br/>JWT + roles]
    CMP[compare router]
    CAT[catalog / orders /<br/>vendor / admin routers]
    SVC[services/orders.py<br/>split · commission · settlement]
  end
  subgraph Pipeline[Price pipeline]
    SCH[APScheduler<br/>every N min] --> PIPE[pipeline.py]
    PIPE --> AD1[Mock adapter]
    PIPE --> AD2[Blinkit / Zepto / Instamart<br/>Playwright adapters]
    PIPE --> AD3[JSON-LD + BeautifulSoup<br/>adapter]
    PIPE --> MATCH[matching.py]
  end
  DB[(PostgreSQL / SQLite)]
  UI -- /api --> AUTH & CMP & CAT
  CAT --> SVC --> DB
  CMP --> DB
  MATCH --> DB
```

One FastAPI service serves both the API and the built React app, so the
whole thing deploys as a single container. The price pipeline runs inside the
same process for simplicity; with more than one API replica it moves to its own
worker (see "Scaling" in `DATA_EXTRACTION.md`).

## Entity–relationship diagram

```mermaid
erDiagram
  users ||--o| vendors : "owns (role=vendor)"
  vendors ||--o{ products : lists
  categories ||--o{ products : groups
  categories ||--o{ categories : parent
  products ||--o| inventory : "stock"
  users ||--o{ orders : places
  orders ||--o{ orders : "parent -> vendor sub-orders"
  vendors ||--o{ orders : fulfils
  orders ||--o{ order_items : contains
  products ||--o{ order_items : "snapshot of"
  orders ||--o{ payments : "paid by"
  orders ||--o| commissions : "1 per sub-order"
  vendors ||--o{ commissions : earns
  platforms ||--o{ product_prices : offers
  products ||--o{ product_prices : "priced on"
  products ||--o{ price_history : tracks
  platforms ||--o{ scrape_runs : logs

  users { int id PK; string email UK; string password_hash; enum role; bool is_active }
  vendors { int id PK; int user_id FK,UK; string store_name UK; enum status; decimal commission_rate }
  categories { int id PK; string name UK; string slug UK; int parent_id FK }
  products { int id PK; int vendor_id FK "NULL = canonical comparison item"; int category_id FK; string name; string quantity_label; string match_key; decimal price; decimal mrp }
  inventory { int id PK; int product_id FK,UK; int quantity "CHECK >= 0"; int low_stock_threshold }
  orders { int id PK; string order_number UK; int customer_id FK; int parent_id FK; int vendor_id FK; enum status; decimal subtotal; decimal delivery_fee; decimal total }
  order_items { int id PK; int order_id FK; int product_id FK; string product_name; decimal unit_price; int quantity; decimal line_total }
  payments { int id PK; int order_id FK; decimal amount; string method; enum status; string provider_ref }
  commissions { int id PK; int order_id FK,UK; int vendor_id FK; decimal gross_amount; decimal rate; decimal commission_amount; decimal vendor_payout; enum status; string settlement_ref }
  platforms { int id PK; string slug UK; string name; datetime last_success_at; string last_error }
  product_prices { int id PK; int product_id FK; int platform_id FK; string platform_sku; decimal price; decimal mrp; bool in_stock; int delivery_eta_minutes; datetime scraped_at }
  price_history { int id PK; int product_id FK; int platform_id FK; decimal price; bool in_stock; datetime observed_at }
  scrape_runs { int id PK; string platform_slug; string status; int listings_seen; int prices_updated; string error }
```

### Design decisions worth explaining

| Decision | Why |
|---|---|
| **`products.vendor_id` nullable** | One product table for both domains. `NULL` = canonical item used for cross-platform comparison ("Amul Taaza 500 ml"); set = a vendor's marketplace listing. Avoids two near-identical tables and lets a future feature say "this vendor sells it cheaper than Blinkit". |
| **`inventory` separate from `products`** | Stock changes on every order; product details rarely change. Separate rows mean the checkout's `SELECT … FOR UPDATE` locks only the stock row, and stock rules (CHECK ≥ 0, low-stock threshold) live together. |
| **Two-level orders (`parent_id`)** | The customer pays once (parent order + one payment). Each vendor gets a sub-order with its own status, items and commission. Vendors query `WHERE vendor_id = me` and can never see another vendor's lines. Parent status is derived from the slowest sub-order. |
| **`order_items` stores name and price** | Snapshot at purchase time. If the vendor edits or deletes the product later, old orders and invoices don't change (`product_id` becomes NULL via `ON DELETE SET NULL`). |
| **`commissions` row per sub-order** | Rate is copied at order time (admin may change a vendor's rate later). Status machine `pending → payable (delivered) → settled`, or `void` on cancel, gives an auditable ledger. |
| **`product_prices` (latest) vs `price_history` (append-only)** | Search reads one row per product×platform – fast. History is only written when price or stock *changes*, so a 15-minute schedule doesn't create 96 identical rows a day. |
| **`Numeric(12,2)` + Python `Decimal`** | Never floats for money. Rounding is half-up at each line. |
| **Unique `(product_id, platform_id)`** | Enforces "one current offer per platform" in the DB, not just in code. |

## REST API

Interactive docs at **`/docs`** (Swagger) when the server is running.

| Area | Method & path | Auth |
|---|---|---|
| Auth | `POST /api/auth/register` · `POST /api/auth/register-vendor` · `POST /api/auth/login` · `POST /api/auth/token` (Swagger form) · `GET /api/auth/me` | – / bearer |
| Compare | `GET /api/compare/search?q=&platforms=&category=&min_price=&max_price=&in_stock=&sort=` | public |
| | `GET /api/compare/platforms` · `GET /api/compare/products/{id}` · `GET /api/compare/products/{id}/history` | public |
| Catalog | `GET /api/products?q=&category=&min_price=&max_price=&in_stock=&sort=&page=` · `GET /api/products/{id}` · `GET /api/categories` | public |
| Customer | `POST /api/orders/checkout` · `GET /api/orders` · `GET /api/orders/{id}` · `POST /api/orders/{id}/cancel` | customer |
| Vendor | `GET /api/vendor/profile` · `GET/POST /api/vendor/products` · `PATCH/DELETE /api/vendor/products/{id}` | vendor (approved) |
| | `GET /api/vendor/orders?status=` · `PATCH /api/vendor/orders/{id}/status` · `GET /api/vendor/earnings` | vendor (approved) |
| Admin | `GET /api/admin/stats` · `GET /api/admin/vendors?status=` · `POST /api/admin/vendors/{id}/decision` | admin |
| | `POST/PUT/DELETE /api/admin/categories` · `GET /api/admin/products` · `PATCH /api/admin/products/{id}/active` · `DELETE /api/admin/products/{id}` | admin |
| | `GET /api/admin/orders` · `GET /api/admin/commissions` · `POST /api/admin/settlements/run?dry_run=` | admin |
| | `POST /api/admin/scrape/run?platform=` · `GET /api/admin/scrape/runs` | admin |

### Authentication & role-based access

* Passwords hashed with **bcrypt** (passlib). Login returns a **JWT** (`sub` = user id, `role`, `exp`).
* `require_roles(Role.admin)` is a FastAPI dependency; the admin router applies it to every route at once.
* The role is re-read from the DB on every request (not trusted from the token), so deactivating a user takes effect immediately.
* Vendors additionally pass `get_approved_vendor` – a pending/rejected vendor can log in and see their status, but every product/order endpoint returns 403.
* Ownership is enforced in the query (`WHERE vendor_id = :me`), and other users' records return **404, not 403**, so IDs can't be probed.

### Validation & errors

* Pydantic schemas validate every body: email format, password strength, Indian mobile (`^[6-9]\d{9}$`), GSTIN pattern, price > 0, MRP ≥ price, quantity 1–50, etc.
* Validation errors return `422 {"detail": "Validation failed", "errors": [{field, message}]}`.
* Business-rule conflicts return `409` with a readable message (out of stock, invalid status transition, duplicate email).
* DB constraint violations are caught globally and returned as `409` without leaking SQL.

## Order splitting, commission and settlement (bonus)

```mermaid
sequenceDiagram
  participant C as Customer
  participant API
  participant DB
  C->>API: POST /orders/checkout (cart: FreshMart×2 items, GreenBasket×1)
  API->>DB: lock inventory rows (SELECT … FOR UPDATE)
  API->>API: validate stock / active / approved vendor
  API->>DB: parent order QK-… (customer total + delivery fee)
  API->>DB: sub-order QV-… FreshMart  + items + commission(10%)
  API->>DB: sub-order QV-… GreenBasket + items + commission(12%)
  API->>DB: decrement stock, payment (captured | COD pending)
  Note over API,DB: one transaction – all or nothing
  participant V as Vendor
  V->>API: PATCH sub-order status confirmed→packed→shipped→delivered
  API->>DB: commission pending → payable
  participant A as Admin
  A->>API: POST /admin/settlements/run
  API->>DB: all payable → settled, one STL-… reference, totals per vendor
```

**Formula** (per sub-order): `commission = round(item_subtotal × vendor.rate, 2)`, `vendor_payout = item_subtotal − commission`. Delivery fees stay with the platform. Cancelling a sub-order releases its stock and voids its commission.

**Production version:** the mock payment becomes Razorpay (Orders API + verified webhook) and settlement becomes **Razorpay Route** transfers (or Stripe Connect) — one transfer per vendor per cycle, with the `settlement_ref` stored on each commission row. Refunds and returns would add negative commission adjustments rather than editing settled rows.
