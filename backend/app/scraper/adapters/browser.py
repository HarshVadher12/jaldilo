"""Playwright adapter base for JavaScript-rendered quick-commerce sites.

Why a browser and not plain `requests`?
  Blinkit / Zepto render search results client-side from internal JSON APIs,
  need a delivery location (prices and stock differ per dark store) and set
  session cookies on first load. A real browser handles all of that.

Why *intercept JSON* instead of parsing the DOM?
  The page calls its own search API; we listen to `page.on("response")` and
  read that JSON. It is far more stable than CSS selectors (class names are
  hashed and change every deploy) and gives us SKU ids, MRP and stock flags
  the DOM does not show.

What this deliberately does NOT do:
  no CAPTCHA solving, no stealth/fingerprint spoofing, no proxy rotation to
  evade blocks. If the site challenges us we raise BlockedError, back off, and
  keep serving the last known prices. For production, the right path is an
  official/partner feed or written permission from the platform.
"""
import random
import re
from urllib.parse import quote_plus

from ..base import BlockedError, NotPermittedError, PlatformAdapter, RawListing
from ..extract import extract_products
from ..http import CHALLENGE_MARKERS, USER_AGENT, RateLimiter, RobotsCache

ETA_RE = re.compile(r"(\d{1,2})\s*(?:min|mins|minutes)\b", re.IGNORECASE)


class BrowserSearchAdapter(PlatformAdapter):
    search_url: str            # e.g. "https://blinkit.com/s/?q={q}"
    api_pattern: re.Pattern    # URL regex of the internal search API (found via DevTools > Network)
    price_divisor: int = 1     # 100 if the API reports paise
    product_url_template: str | None = None

    def __init__(self, lat: float, lon: float, requests_per_minute: int = 10, headless: bool = True):
        self.lat, self.lon, self.headless = lat, lon, headless
        self.limiter = RateLimiter(requests_per_minute)
        self.robots = RobotsCache()
        self._pw = self._browser = self._context = None

    # ---------------------------------------------------------------- lifecycle
    def _ensure_context(self):
        if self._context:
            return self._context
        from playwright.sync_api import sync_playwright  # imported lazily: optional dependency
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(
            user_agent=USER_AGENT,  # honest, identifiable UA
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            geolocation={"latitude": self.lat, "longitude": self.lon},
            permissions=["geolocation"],
            viewport={"width": 1280, "height": 900},
        )
        self._context.set_default_timeout(20_000)
        return self._context

    def close(self) -> None:
        for obj in (self._context, self._browser):
            try:
                obj and obj.close()
            except Exception:
                pass
        if self._pw:
            self._pw.stop()
        self._pw = self._browser = self._context = None

    # ---------------------------------------------------------------- hooks
    def set_location(self, page) -> None:
        """Quick-commerce needs a delivery location. Default: accept the
        browser geolocation by clicking a 'detect my location' style button."""
        btn = page.get_by_role("button", name=re.compile(r"detect|current location|use my location", re.I))
        if btn.count():
            btn.first.click()
            page.wait_for_timeout(1500)

    def read_eta(self, page) -> int | None:
        try:
            m = ETA_RE.search(page.locator("header").first.inner_text(timeout=3000))
            return int(m.group(1)) if m else None
        except Exception:
            return None

    def to_listing(self, rec: dict, eta: int | None) -> RawListing:
        url = rec["url"]
        if url and not url.startswith("http"):
            url = (self.product_url_template or self.base_url + "/{}").format(url.lstrip("/"))
        return RawListing(
            platform=self.slug, platform_sku=rec["sku"], name=rec["name"], brand=rec["brand"],
            quantity_label=rec["quantity_label"], price=rec["price"], mrp=rec["mrp"],
            in_stock=rec["in_stock"], image_url=rec["image_url"], product_url=url,
            delivery_eta_minutes=eta, raw=rec["raw"],
        )

    # ---------------------------------------------------------------- main
    def search(self, query: str, max_pages: int = 3) -> list[RawListing]:
        url = self.search_url.format(q=quote_plus(query))
        if not self.robots.allowed(url):
            raise NotPermittedError(f"robots.txt disallows {url}")

        self.limiter.acquire()
        page = self._ensure_context().new_page()
        payloads: list = []
        blocked: list[int] = []

        def on_response(resp):
            if not self.api_pattern.search(resp.url):
                return
            if resp.status in (403, 429):
                blocked.append(resp.status)
                return
            if resp.ok and "json" in (resp.headers.get("content-type") or ""):
                try:
                    payloads.append(resp.json())
                except Exception:
                    pass

        page.on("response", on_response)
        try:
            page.goto(self.base_url, wait_until="domcontentloaded")
            self._raise_if_challenge(page)
            self.set_location(page)
            page.goto(url, wait_until="domcontentloaded")
            self._raise_if_challenge(page)
            page.wait_for_load_state("networkidle", timeout=15_000)

            # Pagination = infinite scroll: each scroll triggers the next API page.
            for _ in range(max_pages - 1):
                before = len(payloads)
                page.mouse.wheel(0, 5000)
                page.wait_for_timeout(1200 + random.randint(0, 800))  # human-ish pace, not a hammer
                if len(payloads) == before:
                    break
            if blocked:
                raise BlockedError(f"{self.name} API returned HTTP {blocked[0]}")
            eta = self.read_eta(page)
        finally:
            page.close()

        listings: dict[str, RawListing] = {}
        for payload in payloads:
            for rec in extract_products(payload, self.price_divisor):
                listings.setdefault(rec["sku"], self.to_listing(rec, eta))
        return list(listings.values())

    def _raise_if_challenge(self, page) -> None:
        title = (page.title() or "").lower()
        head = page.content()[:5000].lower()
        if "just a moment" in title or any(m in head for m in CHALLENGE_MARKERS):
            raise BlockedError(f"{self.name} served a bot challenge; not attempting to bypass it")
