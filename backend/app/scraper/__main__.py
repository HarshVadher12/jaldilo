"""CLI: `python -m app.scraper [--platform zepto] [--query "amul milk"] [--dry-run]`.

--dry-run fetches and prints parsed listings without touching the database —
the quickest way to check an adapter after a platform redesign.
"""
import argparse
import json
import logging

from .pipeline import build_adapters, run_pipeline


def main() -> None:
    ap = argparse.ArgumentParser(description="QuickKart price refresh")
    ap.add_argument("--platform", action="append", help="limit to platform slug(s)")
    ap.add_argument("--query", action="append", help="search term(s); default = watch-list")
    ap.add_argument("--pages", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.dry_run:
        for a in build_adapters():
            if args.platform and a.slug not in args.platform:
                continue
            for q in args.query or ["milk"]:
                for li in a.search(q, args.pages):
                    print(f"{a.slug:10} {li.platform_sku:10} ₹{li.price:>8}  {'in ' if li.in_stock else 'OOS'}  "
                          f"{li.name} [{li.quantity_label}]")
            a.close()
        return
    print(json.dumps(run_pipeline(only=args.platform, queries=args.query, max_pages=args.pages, wait=True), indent=2,
                     default=str))


if __name__ == "__main__":
    main()
