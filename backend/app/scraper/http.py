"""Polite HTTP layer shared by request-based adapters.

* robots.txt is checked before the first request to a host
* a token-bucket rate limiter caps requests per host
* retries with exponential backoff + jitter on timeouts / 5xx / 429,
  honouring the server's Retry-After header
* 403 / challenge pages raise BlockedError instead of being retried
"""
import random
import threading
import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

from .base import AdapterError, BlockedError, NotPermittedError

USER_AGENT = "QuickKartPriceBot/1.0 (+https://github.com/HarshVadher12/quickkart; contact via repo)"
CHALLENGE_MARKERS = ("cf-challenge", "captcha", "challenge-platform", "are you a robot", "access denied")


class RateLimiter:
    """Token bucket: `rate` requests per `per` seconds, thread-safe."""

    def __init__(self, rate: int, per: float = 60.0):
        self.capacity = max(1, rate)
        self.tokens = float(self.capacity)
        self.fill_rate = self.capacity / per
        self.updated = time.monotonic()
        self.lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.fill_rate)
                self.updated = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait = (1 - self.tokens) / self.fill_rate
            time.sleep(wait)


class RobotsCache:
    def __init__(self, user_agent: str = USER_AGENT):
        self.ua = user_agent
        self._parsers: dict[str, urllib.robotparser.RobotFileParser] = {}

    def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._parsers:
            rp = urllib.robotparser.RobotFileParser()
            try:
                resp = requests.get(f"{root}/robots.txt", timeout=10, headers={"User-Agent": self.ua})
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except requests.RequestException:
                rp.parse([])  # unreachable robots.txt -> treat as no rules, but rate limits still apply
            self._parsers[root] = rp
        return self._parsers[root].can_fetch(self.ua, url)


class PoliteSession:
    def __init__(self, requests_per_minute: int = 20, max_retries: int = 4, timeout: float = 15.0):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"})
        self.limiter = RateLimiter(requests_per_minute)
        self.robots = RobotsCache()
        self.max_retries = max_retries
        self.timeout = timeout

    def get(self, url: str, **kwargs) -> requests.Response:
        if not self.robots.allowed(url):
            raise NotPermittedError(f"robots.txt disallows {url}")
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self.limiter.acquire()
            try:
                resp = self.session.get(url, timeout=self.timeout, **kwargs)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
            else:
                body_head = resp.text[:3000].lower() if "text/html" in resp.headers.get("content-type", "") else ""
                if resp.status_code == 403 or any(m in body_head for m in CHALLENGE_MARKERS):
                    raise BlockedError(f"{urlparse(url).netloc} returned a bot challenge (HTTP {resp.status_code})")
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = resp.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else None
                    last_exc = AdapterError(f"HTTP {resp.status_code}")
                    if attempt < self.max_retries:
                        time.sleep(delay or backoff(attempt))
                    continue
                if resp.status_code >= 400:
                    raise AdapterError(f"HTTP {resp.status_code} for {url}")
                return resp
            if attempt < self.max_retries:
                time.sleep(backoff(attempt))
        raise AdapterError(f"Giving up on {url} after {self.max_retries + 1} attempts: {last_exc}")


def backoff(attempt: int, base: float = 1.0, cap: float = 30.0) -> float:
    """Exponential backoff with full jitter: 0..min(cap, base*2^attempt)."""
    return random.uniform(0, min(cap, base * (2 ** attempt)))
