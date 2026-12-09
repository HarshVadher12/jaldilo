"""Administrator API: vendor approval, categories, all products, all orders,
commissions/settlement, and price-scraper control."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import (
    Category, Commission, Order, OrderStatus, Product, Role, ScrapeRun, SettlementStatus, User, Vendor,
    VendorStatus,
)
from ..schemas import (
    CategoryIn, CategoryOut, CommissionOut, OrderOut, ProductOut, ScrapeRunOut, SettlementOut,
    VendorDecisionIn, VendorOut,
)
from ..security import require_roles
from ..services.catalog import product_out, slugify
from ..services.orders import run_settlement

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_roles(Role.admin))])


# ------------------------------------------------------------- dashboard
@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    gmv = db.query(func.coalesce(func.sum(Order.total), 0)).filter(
        Order.parent_id.is_(None), Order.status != OrderStatus.cancelled).scalar()
    commission = db.query(func.coalesce(func.sum(Commission.commission_amount), 0)).filter(
        Commission.status != SettlementStatus.void).scalar()
    return {
        "vendors": dict(db.query(Vendor.status, func.count()).group_by(Vendor.status).all()),
        "customers": db.query(User).filter(User.role == Role.customer).count(),
        "products": db.query(Product).filter(Product.vendor_id.isnot(None)).count(),
        "orders": db.query(Order).filter(Order.parent_id.is_(None)).count(),
        "gmv": gmv,
        "commission_earned": commission,
    }


# ------------------------------------------------------------- vendors
@router.get("/vendors", response_model=list[VendorOut])
def vendors(status: VendorStatus | None = None, db: Session = Depends(get_db)):
    q = db.query(Vendor).options(joinedload(Vendor.user), selectinload(Vendor.products))
    if status:
        q = q.filter(Vendor.status == status)
    out = []
    for v in q.order_by(Vendor.created_at.desc()).all():
        row = VendorOut.model_validate(v)
        row.owner_email, row.owner_name, row.product_count = v.user.email, v.user.full_name, len(v.products)
        out.append(row)
    return out


@router.post("/vendors/{vendor_id}/decision", response_model=VendorOut)
def decide_vendor(vendor_id: int, data: VendorDecisionIn, db: Session = Depends(get_db)):
    v = db.get(Vendor, vendor_id)
    if not v:
        raise HTTPException(404, "Vendor not found")
    if not data.approve and not data.reason:
        raise HTTPException(422, "A reason is required when rejecting a vendor")
    v.status = VendorStatus.approved if data.approve else VendorStatus.rejected
    v.rejection_reason = None if data.approve else data.reason
    if data.commission_rate is not None:
        v.commission_rate = data.commission_rate
    db.commit()
    row = VendorOut.model_validate(v)
    row.owner_email, row.owner_name, row.product_count = v.user.email, v.user.full_name, len(v.products)
    return row


# ------------------------------------------------------------- categories
@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, db: Session = Depends(get_db)):
    slug = slugify(data.name)
    if db.query(Category).filter((Category.slug == slug) | (Category.name == data.name)).first():
        raise HTTPException(409, "Category already exists")
    c = Category(name=data.name, slug=slug, parent_id=data.parent_id)
    db.add(c)
    db.commit()
    return c


@router.put("/categories/{category_id}", response_model=CategoryOut)
def rename_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c:
        raise HTTPException(404, "Category not found")
    c.name, c.slug, c.parent_id = data.name, slugify(data.name), data.parent_id
    db.commit()
    return c


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c:
        raise HTTPException(404, "Category not found")
    db.delete(c)  # products keep existing with category_id = NULL
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------- products
@router.get("/products", response_model=list[ProductOut])
def all_products(db: Session = Depends(get_db)):
    rows = (db.query(Product).options(joinedload(Product.inventory), joinedload(Product.category),
                                      joinedload(Product.vendor))
            .filter(Product.vendor_id.isnot(None)).order_by(Product.created_at.desc()).all())
    return [product_out(p) for p in rows]


@router.patch("/products/{product_id}/active", response_model=ProductOut)
def toggle_product(product_id: int, active: bool, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p or p.vendor_id is None:
        raise HTTPException(404, "Product not found")
    p.is_active = active
    db.commit()
    db.refresh(p)
    return product_out(p)


@router.delete("/products/{product_id}", status_code=204)
def remove_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p or p.vendor_id is None:
        raise HTTPException(404, "Product not found")
    db.delete(p)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------- orders & money
@router.get("/orders", response_model=list[OrderOut])
def all_orders(status: OrderStatus | None = None, db: Session = Depends(get_db)):
    q = db.query(Order).options(
        selectinload(Order.sub_orders).selectinload(Order.items),
        selectinload(Order.sub_orders).selectinload(Order.vendor),
        selectinload(Order.payments),
    ).filter(Order.parent_id.is_(None))
    if status:
        q = q.filter(Order.status == status)
    return q.order_by(Order.created_at.desc()).all()


@router.get("/commissions", response_model=list[CommissionOut])
def commissions(status: SettlementStatus | None = None, db: Session = Depends(get_db)):
    q = db.query(Commission)
    if status:
        q = q.filter(Commission.status == status)
    return q.order_by(Commission.created_at.desc()).all()


@router.post("/settlements/run", response_model=SettlementOut)
def settle(dry_run: bool = False, db: Session = Depends(get_db)):
    """Pay out all delivered-but-unsettled vendor earnings. `dry_run=true` previews."""
    return run_settlement(db, dry_run=dry_run)


# ------------------------------------------------------------- price scraper
@router.post("/scrape/run")
def trigger_scrape(background: BackgroundTasks, platform: str | None = None):
    from ..scraper.pipeline import run_pipeline
    background.add_task(run_pipeline, only=[platform] if platform else None)
    return {"message": "Scrape started in background", "platform": platform or "all configured"}


@router.get("/scrape/runs", response_model=list[ScrapeRunOut])
def scrape_runs(limit: int = 20, db: Session = Depends(get_db)):
    return db.query(ScrapeRun).order_by(ScrapeRun.id.desc()).limit(min(limit, 100)).all()
