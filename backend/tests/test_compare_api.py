def test_search_highlights_lowest(client):
    r = client.get("/api/compare/search", params={"q": "amul milk"})
    assert r.status_code == 200
    milk = next(p for p in r.json()["results"] if p["quantity_label"] == "500 ml")
    assert milk["lowest_platform"] == "Zepto" and milk["lowest_price"] == "32.00"
    lowest = [o for o in milk["offers"] if o["is_lowest"]]
    assert [o["platform_slug"] for o in lowest] == ["zepto"]
    assert milk["savings"] == "2.00" and milk["last_updated"]


def test_sample_table_prices(client):
    expected = {"Tata Salt": ("28.00", "26.00"), "Aashirvaad": ("265.00", "259.00"),
                "Fortune": ("145.00", "149.00"), "Maggi": ("14.00", "15.00")}
    for q, (bk, zp) in expected.items():
        res = client.get("/api/compare/search", params={"q": q}).json()["results"][0]
        prices = {o["platform_slug"]: o["price"] for o in res["offers"]}
        assert (prices["blinkit"], prices["zepto"]) == (bk, zp), q


def test_out_of_stock_never_lowest(client):
    oil = client.get("/api/compare/search", params={"q": "fortune"}).json()["results"][0]
    im = next(o for o in oil["offers"] if o["platform_slug"] == "instamart")
    assert im["in_stock"] is False and im["is_lowest"] is False
    assert oil["lowest_platform"] == "Blinkit"


def test_platform_filter_and_sort(client):
    r = client.get("/api/compare/search", params={"platforms": "blinkit", "sort": "price_desc"}).json()
    assert all(o["platform_slug"] == "blinkit" for p in r["results"] for o in p["offers"])
    prices = [float(p["lowest_price"]) for p in r["results"]]
    assert prices == sorted(prices, reverse=True)


def test_price_range_filter(client):
    r = client.get("/api/compare/search", params={"min_price": 50, "max_price": 150}).json()
    assert r["count"] > 0 and all(50 <= float(p["lowest_price"]) <= 150 for p in r["results"])


def test_typo_tolerant_search(client):
    r = client.get("/api/compare/search", params={"q": "ashirvad ata"}).json()
    assert r["fuzzy"] is True and "Aashirvaad" in r["results"][0]["name"]


def test_history_and_admin_scrape(client, admin):
    pid = client.get("/api/compare/search", params={"q": "maggi"}).json()["results"][0]["id"]
    assert len(client.get(f"/api/compare/products/{pid}/history").json()) == 3
    assert client.post("/api/admin/scrape/run", headers=admin).status_code == 200
    runs = client.get("/api/admin/scrape/runs", headers=admin).json()
    assert runs[0]["status"] == "ok"


def test_live_adapters_are_gated(client, monkeypatch):
    from app.config import get_settings
    from app.scraper.pipeline import run_pipeline
    monkeypatch.setattr(get_settings(), "allow_live_scraping", False)
    res = run_pipeline(adapter_names=["blinkit"], queries=["milk"])
    assert res[0]["status"] == "skipped"
