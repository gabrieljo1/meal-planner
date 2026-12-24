"""
Given a listing/category page (e.g. a site's "Mexican recipes" or "Dinner
Tonight" page), finds individual recipe links on it and runs each one
through web_scraper.py automatically — no picking URLs by hand.

HONESTY NOTE, same as web_scraper.py: this sandbox can't reach real
sites, so the link-finding heuristic below has never run against a real
listing page either. It's a reasonable heuristic (same-domain links,
excluding obvious non-recipe paths like /category/, /tag/, /page/), not
a guarantee — expect to tune EXCLUDE_PATH_HINTS after the first run on a
site whose URL structure doesn't match what's assumed here.

Politeness: this fetches multiple pages from someone else's server in a
loop. Defaults are deliberately conservative (limit=10, 1.5s delay
between requests) — turning these down further is reasonable, turning
them up on someone else's site without checking their robots.txt/ToS
isn't something this script should make casually easy, so it stays a
manual argument change, not a default.

Requires: pip install requests beautifulsoup4  (same as web_scraper.py)
"""
import argparse
import json
import os
import time
from urllib.parse import urljoin, urlparse

from .engine import apply_substitutions
from .fork_and_shop import propose_fork_variants
from .recipe_log_bridge import to_recipe_log_dict
from .web_scraper import fetch_recipe_from_url

EXCLUDE_PATH_HINTS = [
    "/category/", "/tag/", "/page/", "/author/", "/about", "/contact",
    "/privacy", "/cookbooks", "/collections/", "#", "mailto:", "/wp-",
    ".jpg", ".png", ".pdf", "/comment", "/feed",
    # RecipeTin Eats-specific: fixed site pages that appear on every
    # listing page's header/footer/sidebar alongside the actual recipe
    # grid, so they show up as false positives on every category page —
    # found via a real diagnostic run against the breakfast category
    "/recipes/", "/nagi-recipetin-eats", "/dozer-the-golden-retriever-dog",
    "/tonight-cookbook", "/dinner-cookbook", "/free-recipe-books",
    "/policy-use-of-recipes-images", "/categories/", "/recipetin-meals",
    "/chicken-mince-recipes-ground-chicken",  # sitewide nav subcategory link,
                                                # not an actual recipe page
]


def find_recipe_links(listing_url: str, limit: int = 20) -> list[str]:
    import requests
    from bs4 import BeautifulSoup

    resp = requests.get(listing_url, headers={"User-Agent": "Mozilla/5.0 (meal-planner-engine/0.1)"}, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    domain = urlparse(listing_url).netloc
    listing_path = urlparse(listing_url).path.rstrip("/")
    seen = set()
    links = []
    # scan every link on the page BEFORE applying `limit` — nav/logo links
    # (which land near the top of the HTML) would otherwise fill the quota
    # before any real recipe link is even seen
    for a in soup.find_all("a", href=True):
        href = urljoin(listing_url, a["href"])
        parsed = urlparse(href)
        if parsed.netloc != domain:
            continue
        if parsed.path in ("", "/"):
            continue  # homepage / logo link
        if any(hint in href.lower() for hint in EXCLUDE_PATH_HINTS):
            continue
        if parsed.path.rstrip("/") == listing_path:
            continue  # the listing page linking to itself (pagination, breadcrumb)
        if href in seen:
            continue
        seen.add(href)
        links.append(href)
    return links[:limit]


def run_discovery(listing_url: str, limit: int = 10, require_batch_suitable: bool = True,
                   delay_s: float = 1.5, out_dir: str = "discovered", critical: list[str] | None = None,
                   exclude_urls: set | None = None) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    critical = critical or []
    critical_lower = {c.lower() for c in critical}
    exclude_urls = exclude_urls or set()

    print(f"Finding recipe links on {listing_url} ...")
    # scan the page generously (200) regardless of how many new recipes we
    # actually want — the real "how many do we need" filtering happens
    # below, against exclude_urls. Coupling the page-scan limit to `limit`
    # itself (as an earlier version did) meant a small per-run limit like 1
    # made find_recipe_links stop after the first 1-3 links on the page —
    # which are sitewide nav items (e.g. a "Chicken mince" subcategory
    # link), not the actual recipe grid further down.
    all_candidates = find_recipe_links(listing_url, limit=200)
    candidates = [u for u in all_candidates if u not in exclude_urls][:limit]
    print(f"Found {len(all_candidates)} links, {len(candidates)} new (not already fetched before). "
          f"Fetching each ({delay_s}s delay between requests)...\n")

    kept, skipped, failed, attempted = [], [], [], []

    for i, url in enumerate(candidates, 1):
        print(f"[{i}/{len(candidates)}] {url}")
        attempted.append(url)
        try:
            recipe = fetch_recipe_from_url(url)
        except Exception as e:
            print(f"    FAILED to parse: {e}")
            failed.append((url, str(e)))
            time.sleep(delay_s)
            continue

        for ing in recipe.ingredients:
            if ing.name.lower() in critical_lower:
                ing.flavour_critical = True

        report = apply_substitutions(recipe)
        c = report["classification"]

        if require_batch_suitable and not c["batch_suitable"]:
            print(f"    skipped — not batch-suitable ({recipe.title})")
            skipped.append(url)
            time.sleep(delay_s)
            continue

        variants = propose_fork_variants(recipe)
        doc = to_recipe_log_dict(recipe, report, variants)
        doc["source"] = url
        out_path = os.path.join(out_dir, f"{doc['_id']}.json")
        with open(out_path, "w") as f:
            json.dump(doc, f, indent=2)

        print(f"    kept: {recipe.title}  (batch_suitable={c['batch_suitable']}, "
              f"forkable={c['forkable']})  -> {out_path}")
        kept.append(doc)
        time.sleep(delay_s)

    print(f"\nDone. {len(kept)} kept, {len(skipped)} skipped (not batch-suitable), "
          f"{len(failed)} failed to parse.")
    if failed:
        print("\nFailed URLs (probably no JSON-LD Recipe, or a different site structure):")
        for url, err in failed:
            print(f"  {url}\n    {err}")
    return {"kept": kept, "skipped": skipped, "failed": failed, "attempted": attempted}


def main():
    ap = argparse.ArgumentParser(prog="mealplanner discover", description="Discover and fetch recipes from a listing page, unattended.")
    ap.add_argument("listing_url", help="a category/listing page URL to pull recipe links from")
    ap.add_argument("--limit", type=int, default=10, help="max recipes to fetch (default 10)")
    ap.add_argument("--all", action="store_true", help="keep every recipe, not just batch-suitable ones")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between requests (default 1.5)")
    ap.add_argument("--out-dir", default="discovered", help="folder to write recipe JSON files to")
    ap.add_argument("--critical", action="append", default=[],
                     help="ingredient name to always mark flavour-critical, across every recipe found; repeatable")
    args = ap.parse_args()

    run_discovery(
        args.listing_url,
        limit=args.limit,
        require_batch_suitable=not args.all,
        delay_s=args.delay,
        out_dir=args.out_dir,
        critical=args.critical,
    )


if __name__ == "__main__":
    main()
