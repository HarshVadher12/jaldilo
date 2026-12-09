"""Customer-facing checkout and order history."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Order, OrderStatus, Role, User
from ..schemas import CheckoutIn, OrderOut
from ..security import require_roles
from ..services.orders import checkout, update_sub_order_status

router = APIRouter(prefix="/api/orders", tags=["orders (customer)"])
customer_only = require_roles(Role.customer)


def _load(db: Session):
    return db.query(Order).options(
        selectinload(Order.sub_orders).selectinload(Order.items),
        selectinload(Order.sub_orders).selectinload(Order.vendor),
        selectinload(Order.payments),
    )


@router.post("/checkout", response_model=OrderOut, status_code=201)
def place_order(data: CheckoutIn, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    parent = checkout(db, user, data)
    return _load(db).filter(Order.id == parent.id).one()


@router.get("", response_model=list[OrderOut])
def my_orders(user: User = Depends(customer_only), db: Session = Depends(get_db)):
    return (
        _load(db)
        .filter(Order.customer_id == user.id, Order.parent_id.is_(None))
        .order_by(Order.created_at.desc())
        .all()
    )


@router.get("/{order_id}", response_model=OrderOut)
def order_detail(order_id: int, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    order = _load(db).filter(Order.id == order_id, Order.parent_id.is_(None)).first()
    if not order or order.customer_id != user.id:  # 404, not 403: don't reveal other users' orders
        raise HTTPException(404, "Order not found")
    return order


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: int, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    """Customer may cancel any vendor parts that have not been shipped yet."""
    order = _load(db).filter(Order.id == order_id, Order.parent_id.is_(None)).first()
    if not order or order.customer_id != user.id:
        raise HTTPException(404, "Order not found")
    cancellable = [s for s in order.sub_orders
                   if s.status in (OrderStatus.pending, OrderStatus.confirmed, OrderStatus.packed)]
    if not cancellable:
        raise HTTPException(409, "Nothing left to cancel – all items have shipped or were cancelled")
    for sub in cancellable:
        update_sub_order_status(db, sub, OrderStatus.cancelled)
    db.refresh(order)
    return order
