"""Pydantic request/response schemas — this is where input validation lives."""
import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import OrderStatus, Role, SettlementStatus, VendorStatus


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class VendorRegisterIn(RegisterIn):
    store_name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    phone: str | None = Field(default=None, pattern=r"^[6-9]\d{9}$")
    gstin: str | None = Field(default=None, pattern=r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ------------------------------------------------------------------ catalog
class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    parent_id: int | None = None


class CategoryOut(ORM):
    id: int
    name: str
    slug: str
    parent_id: int | None


class VendorBrief(ORM):
    id: int
    store_name: str


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    brand: str | None = Field(default=None, max_length=80)
    quantity_label: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=4000)
    image_url: str | None = Field(default=None, max_length=500)
    category_id: int | None = None
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    mrp: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    stock: int = Field(default=0, ge=0, le=100000)
    is_active: bool = True

    @field_validator("mrp")
    @classmethod
    def mrp_not_below_price(cls, v, info):
        price = info.data.get("price")
        if v is not None and price is not None and v < price:
            raise ValueError("MRP cannot be lower than the selling price")
        return v


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    brand: str | None = Field(default=None, max_length=80)
    quantity_label: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=4000)
    image_url: str | None = Field(default=None, max_length=500)
    category_id: int | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    mrp: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    stock: int | None = Field(default=None, ge=0, le=100000)
    is_active: bool | None = None


class ProductOut(ORM):
    id: int
    name: str
    brand: str | None
    quantity_label: str | None
    description: str | None
    image_url: str | None
    price: Decimal | None
    mrp: Decimal | None
    discount_pct: int | None = None
    stock: int = 0
    is_active: bool
    category: CategoryOut | None
    vendor: VendorBrief | None
    updated_at: datetime


class Page(BaseModel):
    items: list
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ orders
class CartLine(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=50)


class CheckoutIn(BaseModel):
    items: list[CartLine] = Field(min_length=1, max_length=50)
    shipping_name: str = Field(min_length=2, max_length=120)
    shipping_address: str = Field(min_length=10, max_length=500)
    shipping_phone: str = Field(pattern=r"^[6-9]\d{9}$")
    payment_method: Literal["upi", "card", "cod"] = "upi"


class OrderItemOut(ORM):
    id: int
    product_id: int | None
    product_name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


class CommissionOut(ORM):
    id: int
    order_id: int
    vendor_id: int
    vendor: "VendorBrief | None" = None
    gross_amount: Decimal
    rate: Decimal
    commission_amount: Decimal
    vendor_payout: Decimal
    status: SettlementStatus
    settlement_ref: str | None
    settled_at: datetime | None


class SubOrderOut(ORM):
    id: int
    order_number: str
    status: OrderStatus
    subtotal: Decimal
    delivery_fee: Decimal
    total: Decimal
    vendor: VendorBrief | None
    items: list[OrderItemOut]
    created_at: datetime
    updated_at: datetime


class PaymentOut(ORM):
    id: int
    amount: Decimal
    method: str
    status: str
    provider: str
    provider_ref: str | None


class OrderOut(ORM):
    id: int
    order_number: str
    status: OrderStatus
    subtotal: Decimal
    delivery_fee: Decimal
    total: Decimal
    shipping_name: str | None
    shipping_address: str | None
    created_at: datetime
    sub_orders: list[SubOrderOut]
    payments: list[PaymentOut]


class VendorOrderOut(SubOrderOut):
    customer_name: str = ""
    shipping_address: str | None
    shipping_phone: str | None
    commission: CommissionOut | None


class StatusUpdateIn(BaseModel):
    status: OrderStatus


# ------------------------------------------------------------------ vendors / admin
class VendorOut(ORM):
    id: int
    store_name: str
    description: str | None
    gstin: str | None
    phone: str | None
    status: VendorStatus
    commission_rate: Decimal
    rejection_reason: str | None
    created_at: datetime
    owner_email: str | None = None
    owner_name: str | None = None
    product_count: int = 0


class VendorDecisionIn(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=255)
    commission_rate: Decimal | None = Field(default=None, ge=0, le=Decimal("0.5"))


class SettlementLine(BaseModel):
    vendor_id: int
    store_name: str
    orders: int
    gross: Decimal
    commission: Decimal
    payout: Decimal


class SettlementOut(BaseModel):
    settlement_ref: str | None
    vendors: list[SettlementLine]
    total_payout: Decimal
    total_commission: Decimal


# ------------------------------------------------------------------ price comparison
class PlatformOut(ORM):
    id: int
    name: str
    slug: str
    brand_color: str | None
    is_active: bool
    last_success_at: datetime | None
    last_error: str | None


class OfferOut(BaseModel):
    platform: str
    platform_slug: str
    brand_color: str | None
    platform_product_name: str | None
    price: Decimal
    mrp: Decimal | None
    discount_pct: int | None
    in_stock: bool
    delivery_eta_minutes: int | None
    product_url: str | None
    scraped_at: datetime
    is_lowest: bool = False


class ComparedProduct(BaseModel):
    id: int
    name: str
    brand: str | None
    quantity_label: str | None
    image_url: str | None
    category: str | None
    offers: list[OfferOut]
    lowest_price: Decimal | None
    lowest_platform: str | None
    highest_price: Decimal | None
    savings: Decimal | None  # highest in-stock price - lowest in-stock price
    last_updated: datetime | None


class CompareResponse(BaseModel):
    query: str
    count: int
    results: list[ComparedProduct]
    fuzzy: bool = False


class PricePoint(BaseModel):
    platform_slug: str
    price: Decimal
    in_stock: bool
    observed_at: datetime


class ScrapeRunOut(ORM):
    id: int
    platform_slug: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    listings_seen: int
    prices_updated: int
    products_created: int
    error: str | None
