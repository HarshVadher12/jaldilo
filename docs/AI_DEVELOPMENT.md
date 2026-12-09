# AI-assisted development log (Task 4)

An AI coding agent (Claude) was used to speed up
scaffolding, boilerplate and tests. Every module was then read, run, tested and
corrected by hand. This file records how, including the bugs found in
AI-generated code and how they were fixed.

## Workflow

1. **Design first, by hand** – entities, order splitting model, adapter interface.
   The AI is given these as constraints rather than asked to "build a marketplace".
2. **Generate one layer at a time** – models → schemas → services → routers → tests → UI.
   Small prompts with explicit requirements produce code that is easy to review.
3. **Review every diff** – check money handling, authorization scoping, transaction boundaries.
4. **Tests as the referee** – 25 pytest tests cover matching, parsing, auth/RBAC,
   checkout splitting, commission maths, status transitions and settlement.
5. **Run the real thing** – seed, start the server, click through customer → vendor → admin
   flows in a browser (Playwright screenshots were used to check every page).

### Prompt style that worked well

> "Write `services/orders.py`: checkout groups cart lines by vendor into child orders under one
> parent order. Use Decimal with ROUND_HALF_UP. Lock inventory rows with `with_for_update()`.
> Merge duplicate product lines. Return 409 with all stock errors at once. One commission row per
> sub-order using the vendor's rate at order time."

> "Write a JSON extractor that finds product-like objects anywhere in a nested API response. It must
> not depend on exact paths. Add tests using these two fixture files."

## Bugs found in AI-generated code and how they were fixed

| # | Problem | How it was caught | Fix |
|---|---|---|---|
| 1 | `VendorOrderOut.customer_name` was a required field, but it is computed *after* `model_validate(order)` – validation would fail on every vendor order call. | Code review before the first run | Gave the field a default and set it after validation. |
| 2 | Zepto-style responses split one product across sibling objects (`product.name`, `productVariant.id`, `sellingPrice`). The first extractor only found products whose name and price were in the **same** dict, so it returned nothing. | Fixture test `test_extract_zepto_shape_…` | Added `_flatten()` that merges one level of child objects into the parent before checking. |
| 3 | JSON-LD quantity expression mixed `or` and a conditional expression without brackets – Python precedence made it return the wrong value. | Code review | Rewrote as two explicit statements. |
| 4 | Matching: Instamart's "Aashirvaad Whole Wheat Atta 5 kg" didn't match "Shudh Chakki Atta 5 kg" (score < 82) and created a duplicate product. | Inspected `product_prices` after the first seed run | Kept the threshold (a false merge is worse than a duplicate) and documented the review-queue approach; fixed the fixture title. Real fix in prod: barcode/GTIN when available + admin review of low-score matches. |
| 5 | Sorting by "recently updated" used `datetime.min.timestamp()` as a fallback, which can raise `OverflowError` on some platforms. | Code review | Removed the fallback – every result has at least one offer, so `last_updated` is never `None`. |
| 6 | Table view printed "· 10m" with a leading separator when there was no discount. | Screenshot review | Build the label from a filtered list and `join(' · ')`. |

## Git practice

* Small, single-purpose commits with conventional prefixes (`feat:`, `test:`, `docs:`, `fix:`, `chore:`).
* `.env` is git-ignored; `.env.example` documents every variable.
* CI (`.github/workflows/ci.yml`) runs pytest and the frontend build on every push.

## Environment variables

All configuration comes from `app/config.py` (`pydantic-settings`), loaded from the
environment or `backend/.env`. Secrets (`JWT_SECRET`, `DATABASE_URL`) are never hard-coded
for production; the defaults exist only so the project runs locally with zero setup.

## Deployment

| Option | Steps |
|---|---|
| **Docker (one container)** | `docker build -t quickkart .` → `docker run -p 8000:8000 -e JWT_SECRET=… quickkart`. The image builds the React app and FastAPI serves it. |
| **docker compose (with Postgres)** | `docker compose up --build` → seeds Postgres and starts the app on :8000 with a 30-minute price refresh. |
| **Render / Railway + Supabase** | Create a Supabase project, copy its Postgres URL into `DATABASE_URL` (use the `postgresql+psycopg://` scheme). Deploy the repo as a Docker web service; set `JWT_SECRET`, `CORS_ORIGINS`. Run `python -m app.seed` once from the shell. |
| **Split frontend (Vercel)** | Deploy `frontend/` to Vercel with `VITE_API_URL` pointing at the API, and add the Vercel domain to the API's `CORS_ORIGINS`. |

Production hardening still to do: Alembic migrations instead of `create_all`,
refresh tokens / httpOnly cookies, rate-limiting the login endpoint, structured
logging + Sentry, real payment gateway with webhook signature verification.
