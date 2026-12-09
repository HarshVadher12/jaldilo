import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from .config import get_settings
from .database import Base, engine
from .routers import admin, auth, catalog, compare, orders, vendor
from .scraper.scheduler import start_scheduler, stop_scheduler

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Dev convenience. In production run migrations (Alembic) instead of create_all.
    Base.metadata.create_all(bind=engine)
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="QuickKart API",
    description="Quick-commerce price comparison + multi-vendor marketplace",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth.router, compare.router, catalog.router, orders.router, vendor.router, admin.router):
    app.include_router(r)


# ---------------------------------------------------------------- error handling
@app.exception_handler(IntegrityError)
async def integrity_error(_: Request, exc: IntegrityError):
    # DB constraint hit (duplicate, FK, CHECK). Don't leak SQL to the client.
    logging.getLogger("quickkart").warning("IntegrityError: %s", exc.orig)
    return JSONResponse(status_code=409, content={"detail": "Request conflicts with existing data"})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})


@app.get("/api/health", tags=["meta"])
def health():
    adapters = [a.strip() for a in settings.scrape_adapters.split(",") if a.strip()]
    return {
        "status": "ok",
        "environment": settings.environment,
        "data_source": "demo" if adapters == ["mock"] else "live",
        "adapters": adapters,
        "scheduler_minutes": settings.scrape_interval_minutes,
    }


# ---------------------------------------------------------------- serve built frontend (single-service deploy)
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = DIST / full_path
        if full_path and f.is_file() and DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
