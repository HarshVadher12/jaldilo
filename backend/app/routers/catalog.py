"""Public marketplace catalog: product listing, details, categories."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Category, Product, Vendor, VendorStatus
from ..schemas import CategoryOut, ProductOut
from ..services.catalog import product_out

router = APIRouter(prefix="/api", tags=["catalog"])


def _public_products(db: Session):
    """Only active listings from approved vendors are visible to customers."""
    return (
        db.query(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .filter(Product.is_active.is_(True), Vendor.status == VendorStatus.approved)
        .options(joinedload(Product.inventory), joinedload(Product.category), joinedload(Product.vendor))
    )


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).order_by(Category.name).all()


@router.get("/products")
def list_products(
    q: str | None = Query(None, max_length=100),
    category: str | None = Query(None, description="category slug"),
    vendor_id: int | None = None,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    in_stock: bool = False,
    sort: Literal["relevance", "price_asc", "price_desc", "newest", "name"] = "relevance",
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = _public_products(db)
    if q:
        for token in q.split():
            like = f"%{token}%"
            query = query.filter(or_(Product.name.ilike(like), Product.brand.ilike(like)))
    if category:
        query = query.join(Category, Product.category_id == Category.id).filter(Category.slug == category)
    if vendor_id:
        query = query.filter(Product.vendor_id == vendor_id)
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)
    if in_stock:
        from ..models import Inventory
        query = query.join(Inventory, Inventory.product_id == Product.id).filter(Inventory.quantity > 0)

    order = {
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "newest": Product.created_at.desc(),
        "name": func.lower(Product.name).asc(),
        "relevance": Product.id.asc(),
    }[sort]
    total = query.order_by(None).count()
    rows = query.order_by(order).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [product_out(p) for p in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = _public_products(db).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(404, "Product not found")
    return product_out(p)


@router.get("/vendors/{vendor_id}")
def vendor_storefront(vendor_id: int, db: Session = Depends(get_db)):
    v = db.get(Vendor, vendor_id)
    if not v or v.status != VendorStatus.approved:
        raise HTTPException(404, "Store not found")
    return {"id": v.id, "store_name": v.store_name, "description": v.description}
