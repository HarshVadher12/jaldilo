"""Reset and seed the database with demo data.

    python -m app.seed

Creates: 1 admin, 2 customers, 3 vendors (2 approved, 1 pending), 10 marketplace
products, the canonical price-comparison catalog, a full mock price refresh,
and two orders (one split across both vendors, partly delivered).
"""
from decimal import Decimal

from .config import get_settings
from .database import Base, SessionLocal, engine
from .models import (
    Category, Inventory, Order, OrderStatus, Platform, Product, Role, User, Vendor, VendorStatus,
)
from .schemas import CartLine, CheckoutIn
from .scraper.matching import match_key
from .scraper.pipeline import run_pipeline
from .security import hash_password
from .services.catalog import slugify
from .services.orders import checkout, update_sub_order_status

CATEGORIES = ["Dairy", "Staples", "Snacks", "Bakery", "Household", "Beverages", "Fruits & Vegetables",
              "Personal Care"]

PLATFORMS = [("Blinkit", "blinkit", "https://blinkit.com", "#0C831F"),
             ("Zepto", "zepto", "https://www.zeptonow.com", "#5E1AD5"),
             ("Swiggy Instamart", "instamart", "https://www.swiggy.com/instamart", "#FC8019")]

# Canonical comparison catalog: clean names that platform listings get matched onto.
CANONICAL = [
    ("Amul Taaza Toned Milk", "Amul", "500 ml", "dairy"),
    ("Tata Salt Iodised", "Tata", "1 kg", "staples"),
    ("Aashirvaad Shudh Chakki Atta", "Aashirvaad", "5 kg", "staples"),
    ("Fortune Sunlite Refined Sunflower Oil", "Fortune", "1 L", "staples"),
    ("Maggi 2-Minute Masala Noodles", "Maggi", "70 g", "snacks"),
    ("Amul Butter", "Amul", "100 g", "dairy"),
    ("Britannia Whole Wheat Brown Bread", "Britannia", "400 g", "bakery"),
    ("Parle-G Gold Biscuits", "Parle", "1 kg", "snacks"),
    ("Surf Excel Easy Wash Detergent Powder", "Surf Excel", "1 kg", "household"),
    ("Coca-Cola Soft Drink", "Coca-Cola", "750 ml", "beverages"),
]

VENDOR_PRODUCTS = {
    "FreshMart Superstore": [
        ("Farm Fresh Bananas (Robusta)", None, "1 dozen", "fruits-vegetables", "59", "70", 40,
         "Ripe Robusta bananas sourced daily from Hosur farms."),
        ("Amul Taaza Toned Milk", "Amul", "500 ml", "dairy", "33", "34", 120, "Pasteurised toned milk pouch."),
        ("Aashirvaad Shudh Chakki Atta", "Aashirvaad", "5 kg", "staples", "255", "310", 25,
         "100% whole wheat atta, stone-ground."),
        ("Tata Salt Iodised", "Tata", "1 kg", "staples", "27", "28", 80, "Vacuum evaporated iodised salt."),
        ("Maggi 2-Minute Masala Noodles", "Maggi", "70 g", "snacks", "14", None, 3,
         "Classic masala instant noodles."),
    ],
    "Green Basket Organics": [
        ("Organic Tomatoes", None, "500 g", "fruits-vegetables", "45", "55", 30, "Pesticide-free desi tomatoes."),
        ("Organic Cold-Pressed Groundnut Oil", "Green Basket", "1 L", "staples", "289", "340", 15,
         "Wood-pressed (kachi ghani) groundnut oil."),
        ("Millet Mix Cookies", "Green Basket", "200 g", "snacks", "99", "120", 50,
         "Ragi, jowar and bajra cookies sweetened with jaggery."),
        ("A2 Desi Cow Ghee", "Green Basket", "500 ml", "dairy", "649", "750", 10, "Bilona-method A2 ghee."),
        ("Herbal Neem Soap (Pack of 3)", "Green Basket", "3 x 100 g", "personal-care", "149", "180", 0,
         "Handmade neem and tulsi soap."),
    ],
}


def run() -> None:
    settings = get_settings()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    cats = {}
    for name in CATEGORIES:
        c = Category(name=name, slug=slugify(name))
        db.add(c)
        cats[c.slug] = c
    for name, slug, url, color in PLATFORMS:
        db.add(Platform(name=name, slug=slug, base_url=url, brand_color=color))

    db.add(User(email="admin@quickkart.dev", full_name="Platform Admin",
                password_hash=hash_password("Admin@123"), role=Role.admin))
    priya = User(email="priya@example.com", full_name="Priya Sharma",
                 password_hash=hash_password("Customer@123"), role=Role.customer)
    db.add_all([priya, User(email="arjun@example.com", full_name="Arjun Mehta",
                            password_hash=hash_password("Customer@123"), role=Role.customer)])

    vendors = {}
    for store, email, owner, status, rate in [
        ("FreshMart Superstore", "ravi@freshmart.in", "Ravi Kumar", VendorStatus.approved, "0.10"),
        ("Green Basket Organics", "anita@greenbasket.in", "Anita Rao", VendorStatus.approved, "0.12"),
        ("Desi Kirana Store", "suresh@desikirana.in", "Suresh Patel", VendorStatus.pending, "0.10"),
    ]:
        u = User(email=email, full_name=owner, password_hash=hash_password("Vendor@123"), role=Role.vendor)
        u.vendor = Vendor(store_name=store, status=status, commission_rate=Decimal(rate),
                          description=f"{store} – demo vendor", phone="9876543210")
        db.add(u)
        vendors[store] = u.vendor
    db.flush()

    for store, items in VENDOR_PRODUCTS.items():
        for name, brand, qty, cat, price, mrp, stock, desc in items:
            p = Product(vendor_id=vendors[store].id, name=name, brand=brand, quantity_label=qty,
                        category_id=cats[cat].id, price=Decimal(price), mrp=Decimal(mrp) if mrp else None,
                        description=desc)
            p.inventory = Inventory(quantity=stock)
            db.add(p)

    for name, brand, qty, cat in CANONICAL:
        db.add(Product(name=name, brand=brand, quantity_label=qty, category_id=cats[cat].id,
                       match_key=match_key(name, brand, qty)))
    db.commit()

    # Prices: run the real pipeline with the mock adapters
    results = run_pipeline(adapter_names=["mock"], wait=True)
    if not results:
        raise RuntimeError("Price refresh did not run (pipeline busy) – seed aborted")
    for r in results:
        print(f"  price refresh {r['platform']:10} {r['status']:7} listings={r['listings']} "
              f"updated={r['updated']} new_products={r['created']}")

    # Demo orders
    fm, gb = (db.query(Product).filter(Product.vendor_id == vendors[s].id).order_by(Product.id).all()
              for s in ("FreshMart Superstore", "Green Basket Organics"))
    addr = dict(shipping_name="Priya Sharma", shipping_address="12, 4th Cross, Indiranagar, Bengaluru 560038",
                shipping_phone="9876501234")
    o1 = checkout(db, priya, CheckoutIn(items=[CartLine(product_id=fm[0].id, quantity=2),
                                               CartLine(product_id=fm[2].id, quantity=1),
                                               CartLine(product_id=gb[1].id, quantity=1)],
                                        payment_method="upi", **addr))
    for sub in o1.sub_orders:  # FreshMart part delivered -> commission becomes payable
        if sub.vendor_id == vendors["FreshMart Superstore"].id:
            for st in (OrderStatus.packed, OrderStatus.shipped, OrderStatus.delivered):
                update_sub_order_status(db, sub, st)
    checkout(db, priya, CheckoutIn(items=[CartLine(product_id=gb[2].id, quantity=3)],
                                   payment_method="cod", **addr))
    print(f"  orders: {db.query(Order).filter(Order.parent_id.is_(None)).count()} "
          f"(db: {settings.database_url})")
    db.close()
    print("Seed complete. Logins: admin@quickkart.dev/Admin@123 · priya@example.com/Customer@123 · "
          "ravi@freshmart.in/Vendor@123 · anita@greenbasket.in/Vendor@123 · suresh@desikirana.in/Vendor@123 (pending)")


if __name__ == "__main__":
    run()
