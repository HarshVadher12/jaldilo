# Technical explanation – talking points (Task 5)

A walkthrough script for the 10-minute explanation, followed by likely questions.

## 2-minute walkthrough

1. **What it is.** One FastAPI backend + React frontend with two products in one:
   a quick-commerce price comparison (Blinkit / Zepto / Instamart) and a multi-vendor
   marketplace with customer, vendor and admin roles.
2. **Price data.** Each platform has an *adapter* that only knows how to fetch and parse
   that platform. A shared pipeline does matching, storage, history and scheduling.
   The demo uses a mock adapter, but it runs through the same pipeline as the live
   Playwright adapters.
3. **Matching.** Same product, different titles. I normalise pack sizes (0.5 L = 500 ml),
   require equal size and brand, then fuzzy-match names. Matches are remembered by SKU.
4. **Marketplace.** Checkout splits the cart into one sub-order per vendor under a parent
   order, in a single transaction with row locks on stock. Each sub-order gets a commission
   row; it becomes payable on delivery and is paid out in a settlement run.
5. **Quality.** Role-based JWT auth, Pydantic validation, 25 tests, CI, Docker.

## Questions you should be ready for

**Q: Why FastAPI?**
Type hints drive validation (Pydantic) and auto-generated OpenAPI docs at `/docs`. The
dependency system makes auth reusable: `Depends(require_roles(Role.admin))`.

**Q: Walk me through a request to `/api/compare/search?q=amul milk`.**
`compare.search` → SQL: canonical products (`vendor_id IS NULL`) whose name/brand contain
every token (`ILIKE`), with prices eagerly loaded (`selectinload`) to avoid N+1 queries →
`build_compared` builds offers per platform, applies platform / stock filters, finds the
cheapest **in-stock** offer (tie → faster delivery) and flags `is_lowest` → price filter and
sort in Python → response. If nothing matches, a rapidfuzz fallback handles typos.

**Q: Why is out-of-stock never the lowest price?**
You can't buy it. It's still shown (greyed) so the user sees the platform has the item.

**Q: How do you stop two customers buying the last unit?**
Checkout runs in one transaction and reads inventory with `SELECT … FOR UPDATE`, so the
second checkout waits for the first to commit, then sees the reduced stock and gets a 409.
There's also a `CHECK (quantity >= 0)` constraint as a last line of defence. (SQLite
ignores `FOR UPDATE`; Postgres honours it.)

**Q: Why store product name and price on `order_items`?**
Orders are historical records. If a vendor changes the price or deletes the product,
past orders and invoices must not change.

**Q: How is commission calculated?**
Per vendor sub-order: `round(subtotal × rate, 2)` with Decimal half-up, payout =
subtotal − commission. The rate is copied onto the commission row at order time.
Statuses: pending → payable (delivered) → settled; void if cancelled.

**Q: How would real payments and payouts work?**
Razorpay Orders API at checkout, capture confirmed via a signature-verified webhook
(never trust the client). Payouts via Razorpay Route / Stripe Connect transfers per vendor,
storing the transfer id as `settlement_ref`.

**Q: How does role-based access work? Can a vendor edit another vendor's product?**
JWT carries the user id; each request reloads the user and checks the role. Vendor queries
always filter `vendor_id = current vendor`, so another vendor's product id simply isn't
found → 404 (tested in `test_vendor_crud_is_scoped`).

**Q: How would you actually get Blinkit/Zepto data?**
Preferred: a partner/affiliate feed or written permission. Technically: DevTools to find the
search API → Playwright with a real location → intercept the JSON responses → schema-tolerant
extractor. Polite rate limits and robots.txt. If challenged, stop and back off — I don't bypass
CAPTCHAs or bot protection. Details in `DATA_EXTRACTION.md`.

**Q: Why not just use BeautifulSoup on Blinkit?**
The HTML is rendered by JavaScript, so `requests` gets an empty shell. BeautifulSoup is used
where it fits: server-rendered pages and JSON-LD product data.

**Q: What happens when the platform changes its API?**
The extractor doesn't depend on exact paths, so renamed nesting usually still works. Renamed
keys need one alias added. Fixture tests fail loudly; the `--dry-run` CLI shows parsed output
instantly; `scrape_runs` and the platform health strip show the failure in the UI.

**Q: Why keep both `product_prices` and `price_history`?**
`product_prices` = one current row per product × platform → fast search. `price_history` =
append-only, written only on change → price charts / alerts without bloat.

**Q: How would you scale this?**
Pipeline to a worker queue; per-location prices (`location_id`); Postgres `pg_trgm` or a
search engine; Redis cache for hot searches; read replicas; Alembic migrations.

**Q: What did the AI write, and what did you change?**
See `AI_DEVELOPMENT.md` — design was mine, generation was layer by layer, and six real bugs
were found through review, tests and screenshots (e.g. the Zepto split-object extraction bug).

**Q: What would you build next for mobile?**
The API is already a clean JSON REST API with bearer tokens, so a React Native (Expo) app
can reuse it directly — same endpoints, token in SecureStore, push notifications for order
status and price-drop alerts.
