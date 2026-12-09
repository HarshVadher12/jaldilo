"""Order lifecycle: checkout with vendor-wise splitting, status machine,
commission calculation and vendor payout settlement.

Money is always Decimal, rounded half-up to 2 places at each line, never float.
"""
import secrets
from collections import defaultdict
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    Commission, Inventory, Order, OrderItem, OrderStatus, Payment, PaymentStatus, Product,
    SettlementStatus, User, Vendor, VendorStatus,
)
from ..schemas import CheckoutIn

settings = get_settings()
TWO = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


def _order_number(prefix: str = "QK") -> str:
    return f"{prefix}-{datetime.now(timezone.utc):%y%m%d}-{secrets.token_hex(4).upper()}"


# Which transitions a vendor may make. Anything else is rejected with 409.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.pending: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.packed, OrderStatus.cancelled},
    OrderStatus.packed: {OrderStatus.shipped, OrderStatus.cancelled},
    OrderStatus.shipped: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}


def compute_commission(gross: Decimal, rate: Decimal) -> tuple[Decimal, Decimal]:
    """Return (platform_commission, vendor_payout). Commission is charged on the
    item subtotal only; delivery fees belong to the platform's logistics budget."""
    commission = money(gross * rate)
    return commission, money(gross - commission)


def checkout(db: Session, customer: User, data: CheckoutIn) -> Order:
    # 1. merge duplicate lines, load products + lock inventory rows
    qty_by_product: dict[int, int] = defaultdict(int)
    for line in data.items:
        qty_by_product[line.product_id] += line.quantity

    products = (
        db.query(Product)
        .filter(Product.id.in_(qty_by_product.keys()))
        .all()
    )
    found = {p.id: p for p in products}
    missing = set(qty_by_product) - set(found)
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Products not found: {sorted(missing)}")

    inventories = {
        inv.product_id: inv
        for inv in db.query(Inventory)
        .filter(Inventory.product_id.in_(qty_by_product.keys()))
        .with_for_update()  # row lock on Postgres: prevents two checkouts overselling
        .all()
    }

    errors = []
    for pid, qty in qty_by_product.items():
        p = found[pid]
        if p.vendor_id is None or not p.is_active or p.price is None:
            errors.append(f"'{p.name}' is not available for sale")
            continue
        if p.vendor.status != VendorStatus.approved:
            errors.append(f"'{p.name}' seller is not active")
            continue
        inv = inventories.get(pid)
        if not inv or inv.quantity < qty:
            errors.append(f"Only {inv.quantity if inv else 0} left of '{p.name}'")
    if errors:
        raise HTTPException(status.HTTP_409_CONFLICT, {"message": "Cart validation failed", "errors": errors})

    # 2. group by vendor -> one sub-order each
    by_vendor: dict[int, list[tuple[Product, int]]] = defaultdict(list)
    for pid, qty in qty_by_product.items():
        by_vendor[found[pid].vendor_id].append((found[pid], qty))

    parent = Order(
        order_number=_order_number(),
        customer_id=customer.id,
        shipping_name=data.shipping_name,
        shipping_address=data.shipping_address,
        shipping_phone=data.shipping_phone,
        status=OrderStatus.pending,
    )
    db.add(parent)

    grand_subtotal = Decimal("0")
    for vendor_id, lines in by_vendor.items():
        vendor: Vendor = lines[0][0].vendor
        sub = Order(
            order_number=_order_number("QV"),
            customer_id=customer.id,
            vendor_id=vendor_id,
            parent=parent,
            shipping_name=data.shipping_name,
            shipping_address=data.shipping_address,
            shipping_phone=data.shipping_phone,
            status=OrderStatus.pending,
        )
        sub_total = Decimal("0")
        for product, qty in lines:
            unit = money(product.price)
            line_total = money(unit * qty)
            sub.items.append(OrderItem(
                product_id=product.id, product_name=product.name,
                unit_price=unit, quantity=qty, line_total=line_total,
            ))
            inventories[product.id].quantity -= qty  # reserve stock
            sub_total += line_total
        sub.subtotal = money(sub_total)
        sub.total = sub.subtotal
        commission_amt, payout = compute_commission(sub.subtotal, Decimal(vendor.commission_rate))
        sub.commission = Commission(
            vendor_id=vendor_id, gross_amount=sub.subtotal, rate=vendor.commission_rate,
            commission_amount=commission_amt, vendor_payout=payout, status=SettlementStatus.pending,
        )
        db.add(sub)
        grand_subtotal += sub.subtotal

    parent.subtotal = money(grand_subtotal)
    parent.delivery_fee = (
        Decimal("0") if grand_subtotal >= Decimal(str(settings.free_delivery_threshold))
        else money(settings.delivery_fee)
    )
    parent.total = money(parent.subtotal + parent.delivery_fee)

    # 3. payment (mock gateway). In production: create a Razorpay/Stripe order here,
    #    return its id to the client, and capture via a verified webhook.
    payment = Payment(
        order=parent, amount=parent.total, method=data.payment_method,
        status=PaymentStatus.pending if data.payment_method == "cod" else PaymentStatus.captured,
        provider="mockpay", provider_ref=f"pay_{secrets.token_hex(8)}",
    )
    db.add(payment)
    if payment.status == PaymentStatus.captured:
        parent.status = OrderStatus.confirmed
        for sub in parent.sub_orders:
            sub.status = OrderStatus.confirmed

    db.commit()
    db.refresh(parent)
    return parent


def refresh_parent_status(parent: Order) -> None:
    """Parent status is derived from its vendor sub-orders."""
    statuses = {s.status for s in parent.sub_orders}
    if not statuses:
        return
    if statuses == {OrderStatus.cancelled}:
        parent.status = OrderStatus.cancelled
    elif statuses <= {OrderStatus.delivered, OrderStatus.cancelled}:
        parent.status = OrderStatus.delivered
    else:
        order = [OrderStatus.pending, OrderStatus.confirmed, OrderStatus.packed, OrderStatus.shipped, OrderStatus.delivered]
        active = [s for s in statuses if s != OrderStatus.cancelled]
        parent.status = min(active, key=order.index)  # parent is as far along as its slowest part


def update_sub_order_status(db: Session, sub: Order, new_status: OrderStatus) -> Order:
    if new_status not in ALLOWED_TRANSITIONS[sub.status]:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Cannot move order from '{sub.status.value}' to '{new_status.value}'",
        )
    sub.status = new_status

    if new_status == OrderStatus.cancelled:
        for item in sub.items:  # release reserved stock
            if item.product_id:
                inv = db.query(Inventory).filter(Inventory.product_id == item.product_id).first()
                if inv:
                    inv.quantity += item.quantity
        if sub.commission:
            sub.commission.status = SettlementStatus.void
    elif new_status == OrderStatus.delivered and sub.commission:
        sub.commission.status = SettlementStatus.payable
        parent = sub.parent
        for p in parent.payments:  # COD is collected on delivery
            if p.method == "cod" and p.status == PaymentStatus.pending and all(
                s.status in (OrderStatus.delivered, OrderStatus.cancelled) for s in parent.sub_orders
            ):
                p.status = PaymentStatus.captured

    refresh_parent_status(sub.parent)
    db.commit()
    db.refresh(sub)
    return sub


def run_settlement(db: Session, dry_run: bool = False) -> dict:
    """Pay out every `payable` commission row, grouped per vendor, under one
    settlement reference (in production this becomes a Razorpay Route / Stripe
    Connect transfer per vendor)."""
    rows = db.query(Commission).filter(Commission.status == SettlementStatus.payable).all()
    ref = None if dry_run or not rows else f"STL-{datetime.now(timezone.utc):%Y%m%d%H%M}-{secrets.token_hex(2).upper()}"
    per_vendor: dict[int, dict] = {}
    for c in rows:
        v = per_vendor.setdefault(c.vendor_id, {
            "vendor_id": c.vendor_id, "store_name": c.vendor.store_name, "orders": 0,
            "gross": Decimal("0"), "commission": Decimal("0"), "payout": Decimal("0"),
        })
        v["orders"] += 1
        v["gross"] += c.gross_amount
        v["commission"] += c.commission_amount
        v["payout"] += c.vendor_payout
        if not dry_run:
            c.status = SettlementStatus.settled
            c.settlement_ref = ref
            c.settled_at = datetime.now(timezone.utc)
    if not dry_run:
        db.commit()
    vendors = list(per_vendor.values())
    return {
        "settlement_ref": ref,
        "vendors": vendors,
        "total_payout": money(sum((v["payout"] for v in vendors), Decimal("0"))),
        "total_commission": money(sum((v["commission"] for v in vendors), Decimal("0"))),
    }
