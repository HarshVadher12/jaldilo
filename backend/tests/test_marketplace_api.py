from decimal import Decimal

ADDR = {"shipping_name": "Priya", "shipping_address": "12, 4th Cross, Indiranagar, Bengaluru",
        "shipping_phone": "9876501234"}


def _products(client):
    return client.get("/api/products", params={"page_size": 100}).json()["items"]


def test_auth_and_validation(client):
    bad = client.post("/api/auth/register", json={"email": "x@y.com", "password": "short", "full_name": "X"})
    assert bad.status_code == 422 and bad.json()["errors"]
    ok = client.post("/api/auth/register", json={"email": "new@y.com", "password": "secret123",
                                                 "full_name": "New User"})
    assert ok.status_code == 201
    dup = client.post("/api/auth/register", json={"email": "new@y.com", "password": "secret123",
                                                  "full_name": "New User"})
    assert dup.status_code == 409
    assert client.post("/api/auth/login", json={"email": "new@y.com", "password": "wrong123"}).status_code == 401


def test_role_based_access(client, customer, vendor1):
    assert client.get("/api/admin/vendors").status_code == 401
    assert client.get("/api/admin/vendors", headers=customer).status_code == 403
    assert client.get("/api/vendor/products", headers=customer).status_code == 403
    assert client.post("/api/orders/checkout", headers=vendor1,
                       json={"items": [{"product_id": 1, "quantity": 1}], **ADDR}).status_code == 403


def test_catalog_only_shows_approved_active(client):
    items = _products(client)
    assert len(items) == 10
    assert {p["vendor"]["store_name"] for p in items} == {"FreshMart Superstore", "Green Basket Organics"}
    r = client.get("/api/products", params={"category": "staples", "sort": "price_asc"}).json()["items"]
    assert [float(p["price"]) for p in r] == sorted(float(p["price"]) for p in r)


def test_vendor_registration_and_approval(client, admin):
    reg = client.post("/api/auth/register-vendor", json={
        "email": "new@shop.in", "password": "shop1234", "full_name": "Neha", "store_name": "Neha Dairy"})
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    prod = {"name": "Paneer", "price": "90", "mrp": "100", "stock": 5}
    assert client.post("/api/vendor/products", headers=h, json=prod).status_code == 403  # pending

    vid = next(v["id"] for v in client.get("/api/admin/vendors", headers=admin).json()
               if v["store_name"] == "Neha Dairy")
    assert client.post(f"/api/admin/vendors/{vid}/decision", headers=admin,
                       json={"approve": False}).status_code == 422  # reason required
    assert client.post(f"/api/admin/vendors/{vid}/decision", headers=admin,
                       json={"approve": True}).json()["status"] == "approved"
    created = client.post("/api/vendor/products", headers=h, json=prod)
    assert created.status_code == 201 and created.json()["discount_pct"] == 10


def test_vendor_crud_is_scoped(client, vendor1, vendor2):
    mine = client.get("/api/vendor/products", headers=vendor1).json()
    pid = mine[0]["id"]
    assert client.patch(f"/api/vendor/products/{pid}", headers=vendor2, json={"price": "1"}).status_code == 404
    assert client.patch(f"/api/vendor/products/{pid}", headers=vendor1,
                        json={"price": "999", "mrp": "10"}).status_code == 422  # mrp < price
    upd = client.patch(f"/api/vendor/products/{pid}", headers=vendor1, json={"price": "50", "stock": 7})
    assert upd.json()["price"] == "50.00" and upd.json()["stock"] == 7
    assert client.delete(f"/api/vendor/products/{pid}", headers=vendor2).status_code == 404
    assert client.delete(f"/api/vendor/products/{pid}", headers=vendor1).status_code == 204


def test_checkout_splits_by_vendor_with_commission(client, customer):
    items = _products(client)
    fm = next(p for p in items if p["vendor"]["store_name"] == "FreshMart Superstore" and p["stock"] > 10)
    gb = next(p for p in items if p["vendor"]["store_name"] == "Green Basket Organics" and p["stock"] > 10)
    r = client.post("/api/orders/checkout", headers=customer, json={
        "items": [{"product_id": fm["id"], "quantity": 2}, {"product_id": gb["id"], "quantity": 1},
                  {"product_id": fm["id"], "quantity": 1}], "payment_method": "upi", **ADDR})
    assert r.status_code == 201, r.text
    order = r.json()
    assert len(order["sub_orders"]) == 2 and order["status"] == "confirmed"
    fm_sub = next(s for s in order["sub_orders"] if s["vendor"]["id"] == fm["vendor"]["id"])
    assert fm_sub["items"][0]["quantity"] == 3  # duplicate lines merged
    expected_sub = Decimal(fm["price"]) * 3 + Decimal(gb["price"])
    assert Decimal(order["subtotal"]) == expected_sub
    assert Decimal(order["total"]) == expected_sub + Decimal(order["delivery_fee"])
    assert order["payments"][0]["status"] == "captured"
    after = client.get(f"/api/products/{fm['id']}").json()
    assert after["stock"] == fm["stock"] - 3


def test_oversell_rejected(client, customer):
    low = next(p for p in _products(client) if p["stock"] == 3)
    r = client.post("/api/orders/checkout", headers=customer,
                    json={"items": [{"product_id": low["id"], "quantity": 4}], **ADDR})
    assert r.status_code == 409 and "Only 3 left" in str(r.json())


def test_status_flow_commission_and_settlement(client, customer, vendor2, admin):
    orders = client.get("/api/vendor/orders", headers=vendor2).json()
    sub = next(o for o in orders if o["status"] == "confirmed")
    bad = client.patch(f"/api/vendor/orders/{sub['id']}/status", headers=vendor2, json={"status": "delivered"})
    assert bad.status_code == 409  # can't skip packed/shipped
    for st in ("packed", "shipped", "delivered"):
        r = client.patch(f"/api/vendor/orders/{sub['id']}/status", headers=vendor2, json={"status": st})
        assert r.status_code == 200, r.text
    c = r.json()["commission"]
    assert c["status"] == "payable"
    assert Decimal(c["commission_amount"]) == (Decimal(c["gross_amount"]) * Decimal("0.12")).quantize(Decimal("0.01"))
    assert Decimal(c["commission_amount"]) + Decimal(c["vendor_payout"]) == Decimal(c["gross_amount"])

    preview = client.post("/api/admin/settlements/run?dry_run=true", headers=admin).json()
    assert preview["settlement_ref"] is None and len(preview["vendors"]) == 2  # both vendors have deliveries
    done = client.post("/api/admin/settlements/run", headers=admin).json()
    assert done["settlement_ref"].startswith("STL-")
    assert client.post("/api/admin/settlements/run", headers=admin).json()["vendors"] == []  # idempotent


def test_customer_cancel_restores_stock(client, customer):
    p = next(p for p in _products(client) if p["stock"] > 10)
    order = client.post("/api/orders/checkout", headers=customer,
                        json={"items": [{"product_id": p["id"], "quantity": 2}], **ADDR}).json()
    r = client.post(f"/api/orders/{order['id']}/cancel", headers=customer)
    assert r.json()["status"] == "cancelled"
    assert client.get(f"/api/products/{p['id']}").json()["stock"] == p["stock"]


def test_admin_categories_and_orders(client, admin):
    c = client.post("/api/admin/categories", headers=admin, json={"name": "Frozen Foods"})
    assert c.status_code == 201 and c.json()["slug"] == "frozen-foods"
    assert client.post("/api/admin/categories", headers=admin, json={"name": "Frozen Foods"}).status_code == 409
    assert len(client.get("/api/admin/orders", headers=admin).json()) == 2
    stats = client.get("/api/admin/stats", headers=admin).json()
    assert stats["orders"] == 2 and Decimal(str(stats["commission_earned"])) > 0
