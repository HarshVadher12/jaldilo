"""Vendor dashboard API: own products, inventory, sub-orders, earnings.

Every query is scoped by `vendor_id == current vendor` so a vendor can never
read or change another vendor's data (checked in tests).
"""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import Category, Commission, Inventory, Order, OrderStatus, Product, SettlementStatus, Vendor
from ..schemas import ProductIn, ProductOut, ProductUpdate, StatusUpdateIn, VendorOrderOut, VendorOut
from ..security import get_any_vendor, get_approved_vendor
from ..services.catalog import product_out
from ..services.orders import update_sub_order_status

router = APIRouter(prefix="/api/vendor", tags=["vendor"])


@router.get("/profile", response_model=VendorOut)
def profile(vendor: Vendor = Depends(get_any_vendor)):
    out = VendorOut.model_validate(vendor)
    out.owner_email, out.owner_name, out.product_count = vendor.user.email, vendor.user.full_name, len(vendor.products)
    return out


def _own_product(db: Session, vendor: Vendor, product_id: int) -> Product:
    p = (db.query(Product).options(joinedload(Product.inventory))
         .filter(Product.id == product_id, Product.vendor_id == vendor.id).first())
    if not p:
        raise HTTPException(404, "Product not found")
    return p


def _check_category(db: Session, category_id: int | None):
    if category_id is not None and not db.get(Category, category_id):
        raise HTTPException(422, "Unknown category_id")


@router.get("/products", response_model=list[ProductOut])
def my_products(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    rows = (db.query(Product).options(joinedload(Product.inventory), joinedload(Product.category),
                                      joinedload(Product.vendor))
            .filter(Product.vendor_id == vendor.id).order_by(Product.created_at.desc()).all())
    return [product_out(p) for p in rows]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(data: ProductIn, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    _check_category(db, data.category_id)
    fields = data.model_dump(exclude={"stock"})
    p = Product(vendor_id=vendor.id, **fields)
    p.inventory = Inventory(quantity=data.stock)
    db.add(p)
    db.commit()
    db.refresh(p)
    return product_out(p)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductUpdate, vendor: Vendor = Depends(get_approved_vendor),
                   db: Session = Depends(get_db)):
    p = _own_product(db, vendor, product_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _check_category(db, changes["category_id"])
    stock = changes.pop("stock", None)
    for k, v in changes.items():
        setattr(p, k, v)
    if p.mrp is not None and p.price is not None and p.mrp < p.price:
        raise HTTPException(422, "MRP cannot be lower than the selling price")
    if stock is not None:
        if p.inventory is None:
            p.inventory = Inventory(quantity=stock)
        else:
            p.inventory.quantity = stock
    db.commit()
    db.refresh(p)
    return product_out(p)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    p = _own_product(db, vendor, product_id)
    db.delete(p)  # order_items keep a name/price snapshot; their product_id becomes NULL
    db.commit()
    return Response(status_code=204)


@router.get("/orders", response_model=list[VendorOrderOut])
def my_orders(status: OrderStatus | None = None, vendor: Vendor = Depends(get_approved_vendor),
              db: Session = Depends(get_db)):
    q = (db.query(Order)
         .options(selectinload(Order.items), joinedload(Order.customer), joinedload(Order.commission),
                  joinedload(Order.vendor))
         .filter(Order.vendor_id == vendor.id))
    if status:
        q = q.filter(Order.status == status)
    out = []
    for o in q.order_by(Order.created_at.desc()).all():
        row = VendorOrderOut.model_validate(o, from_attributes=True)
        row.customer_name = o.shipping_name or o.customer.full_name
        out.append(row)
    return out


@router.patch("/orders/{order_id}/status", response_model=VendorOrderOut)
def set_status(order_id: int, data: StatusUpdateIn, vendor: Vendor = Depends(get_approved_vendor),
               db: Session = Depends(get_db)):
    sub = db.query(Order).filter(Order.id == order_id, Order.vendor_id == vendor.id).first()
    if not sub:
        raise HTTPException(404, "Order not found")
    sub = update_sub_order_status(db, sub, data.status)
    row = VendorOrderOut.model_validate(sub, from_attributes=True)
    row.customer_name = sub.shipping_name or sub.customer.full_name
    return row


@router.get("/earnings")
def earnings(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    rows = (db.query(Commission.status, func.count(), func.sum(Commission.gross_amount),
                     func.sum(Commission.commission_amount), func.sum(Commission.vendor_payout))
            .filter(Commission.vendor_id == vendor.id).group_by(Commission.status).all())
    summary = {s.value: {"orders": 0, "gross": Decimal("0"), "commission": Decimal("0"), "payout": Decimal("0")}
               for s in SettlementStatus}
    for status_, n, gross, comm, payout in rows:
        summary[status_.value] = {"orders": n, "gross": gross or 0, "commission": comm or 0, "payout": payout or 0}
    low_stock = (db.query(Product.id, Product.name, Inventory.quantity)
                 .join(Inventory).filter(Product.vendor_id == vendor.id,
                                         Inventory.quantity <= Inventory.low_stock_threshold).all())
    return {
        "commission_rate": vendor.commission_rate,
        "by_status": summary,
        "low_stock": [{"product_id": i, "name": n, "quantity": q} for i, n, q in low_stock],
    }
