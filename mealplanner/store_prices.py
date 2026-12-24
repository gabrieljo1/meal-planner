"""
Asda / Sainsbury's prices for shopping-list items, for store_split.py.

Where the prices come from (tested 2026-09-24 — see README "Store split"):
  a. Asda direct (requests + BeautifulSoup): every search/product URL
     returns HTTP 403 with a Cloudflare "Just a moment..." page. No HTML,
     no prices. Not usable.
  b. Asda via browser automation (Playwright, system Edge): headless is
     blocked (Cloudflare 403). A visible browser window got ONE search page
     with real prices and no postcode gate, then the very next search was
     blocked (403 "Attention Required"). Not reliable for a ~70-item list
     without evading bot detection, which this project won't do.
  c. trolley.co.uk (price-comparison aggregator) — USED HERE. Its product
     pages carry per-store rows (store, pack price, unit price) for Asda and
     Sainsbury's in plain HTML. robots.txt disallows /search/ for all bots,
     so this never searches: each item maps to one of trolley's own
     /explore/<category> pages (allowed), whose top product page is read.
  d. manual_prices.json — a table you maintain yourself, used only for
     items tier c has no data for. Starts empty; never pre-filled with
     made-up numbers.

Prices are cached per item in store_prices.json and refreshed when older
than CACHE_DAYS, only for items actually on this week's list — a weekly
plan refreshes ~20-30 items, 2 polite requests each.

    python -m mealplanner prices refresh    # refresh every mapped item now
    python -m mealplanner prices            # what's cached, and how old
"""
import json
import os
import re
import sys
import time
from datetime import date

from .paths import DATA_DIR

HERE = DATA_DIR
CACHE_PATH = os.path.join(HERE, "store_prices.json")
MANUAL_PATH = os.path.join(HERE, "manual_prices.json")

TROLLEY = "https://www.trolley.co.uk"
HEADERS = {"User-Agent": "Mozilla/5.0 (meal-planner-engine/0.1)"}  # same honest UA as recipe fetching
DELAY_S = 1.5
CACHE_DAYS = 7
STORES = {"asda": "-asda", "sainsburys": "-sainsburys"}

# canonical ingredient (nutrition_db.resolve_name) -> trolley /explore/ slug,
# or (slug, regex the top product's name must match). Slugs are trolley's
# own category pages; one that 404s, or whose top product fails the regex
# (the "tomatoes" category led to *chopped* tomatoes; "squash" to Ribena),
# is recorded as an error by refresh() rather than priced wrongly. Items
# with no working category (butternut squash, spinach) are left unmapped.
CATEGORY_SLUGS = {
    # meat / fish
    "chicken breast, raw": "chicken-breasts",
    "chicken thigh, skinless, raw": "chicken-thighs",
    "beef mince, 20% fat, raw": "minced-meats",
    "beef mince, 5% fat, raw": "minced-meats",
    "pork mince, raw": "pork-mince",
    "pork sausage": "pork-sausages",
    "streaky bacon": "streaky-bacon",
    "bacon, streaky, raw": "streaky-bacon",
    "chuck beef": "diced-beef",
    "tuna, canned in water, drained": "tinned-tuna",
    "salmon, raw": "salmon-fillets",
    # dairy / eggs
    "eggs": "eggs",
    "whole milk": "whole-milk",
    "semi-skimmed milk": "semi-skimmed-milk",
    "butter": "salted-butter",
    "cheddar-style cheese, shredded": "cheddar-cheese",
    "mozzarella, shredded": "grated-mozzarella",
    "mozzarella cheese": "grated-mozzarella",
    "parmesan": "parmesan",
    "ricotta": "ricotta",
    "greek yoghurt, low fat": ("greek-yoghurts", r"(?i)greek"),
    "greek yoghurt, full fat": ("greek-yoghurts", r"(?i)greek"),
    "natural yoghurt": ("natural-yogurts", r"(?i)natural"),
    "cottage cheese": ("cottage-cheeses", r"(?i)cottage"),
    "double cream": ("double-creams", r"(?i)double cream"),
    # fresh veg / fruit
    "onion": "onions",
    "garlic": "garlic",
    "carrot, raw": "carrots",
    "celery": "celery",
    "white potato, boiled": "potatoes",
    "broccoli, raw": "broccoli",
    "kale, raw": "kale",
    "red capsicum (bell pepper)": "red-peppers",
    "tomato, raw": ("cherry-tomatoes", r"(?i)^(?!.*chopped).*tomato"),
    "courgette (zucchini), raw": "courgettes",
    "lemon": "lemons",
    "lime": "fresh-limes",
    "avocado": "avocados",
    "apple": "apples",
    "banana": "bananas",
    "parsley": "parsley",
    # cupboard
    "white rice, cooked": "long-grain-rices",
    "white pasta, dry": "spaghetti",
    "lasagna": "lasagne-sheets",
    "pappardelle": "tagliatelle",   # no pappardelle category; nearest egg pasta
    "oats, dry": "porridge-oats",
    "lentils, cooked": "lentils",
    "chickpeas, canned, drained": "chickpeas",
    "black beans, canned, drained": "black-beans",
    "tinned chopped tomatoes": ("chopped-tomatoes", r"(?i)chopped"),
    "tomato passata": "passata",
    "tomato puree": "tomato-puree",
    "olive oil": "olive-oils",
    "flour": "plain-flour",
    "sugar, white": "caster-sugar",
    "honey": "honey",
    "chicken stock": "stock-cubes",
    "beef bouillon cube": "stock-cubes",
    "flour tortilla, 20cm": "tortilla-wraps",
    "wholemeal bread": "wholemeal-bread",
    "almonds": "almonds",
    "red wine": "red-wine",
    "peas, frozen": "frozen-peas",
    "edamame, cooked": "edamame",
}


def _get(url: str):
    import requests
    return requests.get(url, headers=HEADERS, timeout=20)


_UNIT_TO_BASIS = {"100g": (100, "g"), "kg": (1000, "g"), "g": (1, "g"), "100ml": (100, "g"),
                  "ml": (1, "g"), "litre": (1000, "g"), "l": (1000, "g"), "75cl": (750, "g"),
                  "70cl": (700, "g"), "each": (1, "each"), "unit": (1, "each")}


def _unit_price(text: str):
    """'£0.63 per 100g' -> (0.0063, 'g'); '£0.30 each' -> (0.30, 'each'). ml
    counts as g (the rest of the project uses the same water approximation)."""
    m = re.search(r"£\s?([\d.]+)\s*(?:per\s*)?(100\s?g|kg|100\s?ml|litre|ltr|l\b|75\s?cl|70\s?cl|each|unit)", text, re.I)
    if not m:
        return None
    unit = re.sub(r"\s", "", m.group(2).lower()).replace("ltr", "litre")
    size, basis = _UNIT_TO_BASIS.get(unit, (None, None))
    if size is None:
        return None
    return float(m.group(1)) / size, basis


def parse_product_page(html: str) -> dict:
    """Per-store rows from a trolley product page: the branded product's
    price at each store plus each store's own-brand alternatives. Returns
    {store: [{"product", "pack_price", "unit_price", "basis"}, ...]}."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.split(" - Compare")[0].strip() if soup.title and soup.title.string else "?"
    rows: dict[str, list] = {s: [] for s in STORES}
    seen = set()
    for logo in soup.select(".store-logo"):
        classes = logo.get("class", [])
        store = next((s for s, c in STORES.items() if c in classes), None)
        if store is None:
            continue
        # branded rows nest the logo deeper than own-brand rows — climb to
        # the nearest ancestor that actually contains a price
        row = logo.parent
        for _ in range(4):
            if "£" in row.get_text() or row.parent is None:
                break
            row = row.parent
        if id(row) in seen:
            continue
        seen.add(id(row))
        text = re.sub(r"\s+", " ", row.get_text(" ", strip=True))
        prices = re.findall(r"£\s?([\d.]+)", text)
        if not prices:
            continue
        up = _unit_price(text)
        # branded rows are "<Store> £3.14 £0.63 per 100g VISIT" — the product
        # is the page's own; alternative rows name their own product
        name = re.sub(r"£.*$", "", text).strip()
        name = title if name.lower().rstrip("'s") in ("asda", "sainsbury") else name
        rows[store].append({"product": name, "pack_price": float(prices[0]),
                            "unit_price": up[0] if up else None, "basis": up[1] if up else None,
                            "same_as_page": name == title})
    return {"product_title": title, "rows": rows}


def best_offer(rows: list[dict]) -> dict | None:
    """Cheapest-per-unit row for one store (falls back to cheapest pack if
    none has a unit price)."""
    if not rows:
        return None
    with_unit = [r for r in rows if r["unit_price"] is not None]
    if with_unit:
        return min(with_unit, key=lambda r: r["unit_price"])
    return min(rows, key=lambda r: r["pack_price"])


def _slug(key: str) -> tuple[str, str | None]:
    v = CATEGORY_SLUGS[key]
    return (v, None) if isinstance(v, str) else v


def fetch_item(key: str) -> dict:
    slug, must_match = _slug(key)
    r = _get(f"{TROLLEY}/explore/{slug}")
    if r.status_code != 200 or "/404" in r.url:
        return {"error": f"explore page /explore/{slug} -> HTTP {r.status_code}", "fetched": date.today().isoformat()}
    m = re.search(r'href="(/product/[^"?#]+)"', r.text)
    if not m:
        return {"error": f"no product links on /explore/{slug}", "fetched": date.today().isoformat()}
    time.sleep(DELAY_S)
    url = TROLLEY + m.group(1)
    p = _get(url)
    if p.status_code != 200:
        return {"error": f"product page -> HTTP {p.status_code}", "url": url, "fetched": date.today().isoformat()}
    parsed = parse_product_page(p.text)
    if must_match and not re.search(must_match, parsed["product_title"]):
        return {"error": f"top product {parsed['product_title']!r} doesn't look like {key!r}",
                "slug": slug, "url": url, "fetched": date.today().isoformat()}
    rows = parsed["rows"]
    if must_match:   # own-brand "alternatives" can be anything (strawberry yogurt under Greek)
        rows = {s: [r for r in rs if re.search(must_match, r["product"])] for s, rs in rows.items()}
    # like-for-like when the page's own product is sold at both stores —
    # otherwise each store's cheapest offer (often different products/sizes)
    same = {s: next((r for r in rows[s] if r["same_as_page"]), None) for s in STORES}
    like_for_like = all(same.values())
    offers = same if like_for_like else {s: best_offer(rows[s]) for s in STORES}
    return {"fetched": date.today().isoformat(), "slug": slug, "url": url,
            "product_title": parsed["product_title"], "like_for_like": like_for_like, **offers}


def _load(path: str) -> dict:
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


def refresh(keys=None, max_age_days: int = CACHE_DAYS, verbose: bool = True) -> dict:
    """Refresh tier-c prices for `keys` (default: every mapped item) whose
    cache entry is missing or older than max_age_days."""
    cache = _load(CACHE_PATH)
    todo = [k for k in (keys if keys is not None else CATEGORY_SLUGS) if k in CATEGORY_SLUGS]
    today = date.today()
    by_slug: dict[str, dict] = {}   # several items share a category page — fetch it once
    for k in todo:
        entry = cache.get(k)
        slug = _slug(k)[0]
        if (entry and entry.get("slug") == slug
                and (today - date.fromisoformat(entry["fetched"])).days < max_age_days):
            continue
        if slug in by_slug:
            cache[k] = by_slug[slug]
            continue
        try:
            cache[k] = fetch_item(k)
        except Exception as e:   # network trouble shouldn't kill the planner
            cache[k] = {"error": f"{type(e).__name__}: {e}", "fetched": today.isoformat()}
        by_slug[slug] = cache[k]
        if verbose:
            e = cache[k]
            status = e.get("error") or " | ".join(
                f"{s} £{e[s]['pack_price']:.2f}" if e.get(s) else f"{s} n/a" for s in STORES)
            print(f"  [prices] {k}: {status}")
        with open(CACHE_PATH, "w") as f:
            json.dump(cache, f, indent=2)
        time.sleep(DELAY_S)
    return cache


def prices_for(keys: list[str], refresh_stale: bool = True) -> dict:
    """{key: {"tier": "c"|"d", "asda": offer|None, "sainsburys": offer|None,
    "fetched"/"updated": date, ...}} for every key that has any price data.
    Keys with no data at either tier are simply absent."""
    cache = refresh(keys, verbose=True) if refresh_stale else _load(CACHE_PATH)
    manual = _load(MANUAL_PATH).get("items", {})
    out = {}
    for k in keys:
        c = cache.get(k)
        if c and not c.get("error") and (c.get("asda") or c.get("sainsburys")):
            out[k] = {"tier": "c", **c}
        elif k in manual:
            m = manual[k]
            out[k] = {"tier": "d", "updated": m.get("updated"),
                      **{s: ({"product": m.get("product", k), "pack_price": float(m[s]),
                              "unit_price": None, "basis": None} if m.get(s) is not None else None)
                         for s in STORES}}
    return out


def ensure_manual_template():
    if not os.path.exists(MANUAL_PATH):
        with open(MANUAL_PATH, "w") as f:
            json.dump({
                "_readme": ("Tier d prices you maintain yourself, used only for items trolley.co.uk "
                            "(tier c) has no data for. Key = the ingredient's canonical name "
                            "(as shown in store_prices.json / nutrition_db.resolve_name). Example "
                            "entry shape: \"ricotta\": {\"asda\": 1.50, \"sainsburys\": 1.75, "
                            "\"updated\": \"2026-09-24\"} — pack prices in GBP."),
                "items": {},
            }, f, indent=2)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "refresh":
        refresh(max_age_days=0)
    ensure_manual_template()
    cache = _load(CACHE_PATH)
    ok = {k: v for k, v in cache.items() if not v.get("error")}
    print(f"\n{len(ok)}/{len(cache)} cached items have prices (tier c, trolley.co.uk):")
    for k, v in sorted(cache.items()):
        if v.get("error"):
            print(f"  {k:35s} ERROR {v['error']}")
        else:
            print(f"  {k:35s} {v['fetched']}  " + " | ".join(
                f"{s} £{v[s]['pack_price']:.2f} ({v[s]['product'][:30]})" if v.get(s) else f"{s} n/a"
                for s in STORES))


if __name__ == "__main__":
    main()
