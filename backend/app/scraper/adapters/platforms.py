"""Concrete live adapters.

The URL patterns below are what the investigation step produces: open the
site in Chrome DevTools > Network > Fetch/XHR, search for "milk", and note
which request returns the product JSON. They are kept in one place because
they are the part that changes when a platform redeploys. Verify them before
enabling ALLOW_LIVE_SCRAPING.
"""
import re

from .browser import BrowserSearchAdapter


class BlinkitAdapter(BrowserSearchAdapter):
    slug, name = "blinkit", "Blinkit"
    base_url = "https://blinkit.com"
    brand_color = "#0C831F"
    search_url = "https://blinkit.com/s/?q={q}"
    api_pattern = re.compile(r"blinkit\.com/v\d+/(layout/)?search", re.I)
    product_url_template = "https://blinkit.com/prn/{}"


class ZeptoAdapter(BrowserSearchAdapter):
    slug, name = "zepto", "Zepto"
    base_url = "https://www.zeptonow.com"
    brand_color = "#5E1AD5"
    search_url = "https://www.zeptonow.com/search?query={q}"
    api_pattern = re.compile(r"(zeptonow|zepto)\.\w+/.*search", re.I)
    price_divisor = 100  # Zepto's API has reported amounts in paise (3200 -> ₹32.00)
    product_url_template = "https://www.zeptonow.com/pn/{}"


class InstamartAdapter(BrowserSearchAdapter):
    slug, name = "instamart", "Swiggy Instamart"
    base_url = "https://www.swiggy.com/instamart"
    brand_color = "#FC8019"
    search_url = "https://www.swiggy.com/instamart/search?custom_back=true&query={q}"
    api_pattern = re.compile(r"swiggy\.com/api/instamart/search", re.I)
    price_divisor = 1
