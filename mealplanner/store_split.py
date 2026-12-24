"""
Splits the weekly shopping list between Sainsbury's (in person, walking
distance) and Asda (online delivery).

Per item:
  1. Heuristic: fresh perishables (meat, fish, dairy, eggs, fresh veg,
     fruit, herbs, bread) -> Sainsbury's, for freshness and choosing your
     own substitutes; heavy / bulky / long-life (tins, dried goods, rice,
     pasta, oil, bottles, spices, frozen) -> Asda delivery.
  2. Price override: only when store_prices has a LIKE-FOR-LIKE price (the
     same product listed at both stores) and one store is at least
     PRICE_OVERRIDE_PCT cheaper and PRICE_OVERRIDE_MIN_GBP cheaper on this
     line. Different products at the two stores (Asda's 400g own-brand
     chopped tomatoes vs a Cirio multipack) are never compared — the real
     trolley.co.uk data showed those differences are meaningless.
  3. Basket check: Asda delivery needs a minimum spend (ASDA_MIN_BASKET,
     from Asda's help pages, 2026-09-24). If the estimated Asda basket
     doesn't reach it, the whole Asda portion moves to Sainsbury's rather
     than paying the below-minimum charge on a small order.
"""
import math

from . import simplicity
from .nutrition_db import UNIT_TO_GRAMS, resolve_name

SAINSBURYS = "sainsburys"
ASDA = "asda"
STORE_LABEL = {SAINSBURYS: "Sainsbury's (in person)", ASDA: "Asda (deliver)"}

# Asda: "For Delivery orders the minimum spend is £40" and a £4 minimum
# basket charge below it (asda.com help, checked 2026-09-24).
ASDA_MIN_BASKET = 40.00
# NOT fetched — slot prices vary by time/day. Edit to what you usually pay.
ASDA_DELIVERY_FEE_EST = 4.50
PRICE_OVERRIDE_PCT = 0.15
PRICE_OVERRIDE_MIN_GBP = 0.50
# guess for basket-size purposes only, for lines with no price data at all
UNPRICED_ITEM_GUESS_GBP = 1.25

AMBIENT_CANONICAL = {
    "white pasta, dry", "wholewheat pasta, dry", "white rice, cooked", "brown rice, cooked",
    "oats, dry", "lentils, cooked", "chickpeas, canned, drained", "black beans, canned, drained",
    "kidney beans, canned, drained", "refried beans, canned", "tinned chopped tomatoes",
    "tomato puree", "tomato passata", "corn, canned, drained", "olive oil", "vegetable oil",
    "flour", "sugar, white", "honey", "chicken stock", "beef bouillon cube", "almonds",
    "cashews", "peanut butter", "soy sauce", "peas, frozen", "edamame, cooked", "lasagna",
    "pappardelle", "red wine", "tuna, canned in water, drained", "flour tortilla, 20cm",
    "whole wheat tortilla, 20cm", "coconut milk, full fat, canned", "coconut milk, light, canned",
    "quinoa, cooked", "couscous, cooked", "raisins",
}
FRESH_CANONICAL = {
    "chicken breast, raw", "chicken thigh, skinless, raw", "beef mince, 20% fat, raw",
    "beef mince, 5% fat, raw", "pork mince, raw", "turkey mince, raw", "pancetta",
    "bacon, streaky, raw", "bacon, lean back, raw", "streaky bacon", "pork sausage",
    "chuck beef", "pork shoulder", "salmon, raw", "cod, raw", "prawns, raw", "eggs",
    "whole milk", "semi-skimmed milk", "greek yoghurt, full fat", "greek yoghurt, low fat",
    "natural yoghurt", "double cream", "single cream", "sour cream",
    "cheddar-style cheese, shredded", "mozzarella, shredded", "mozzarella cheese", "feta",
    "cottage cheese", "parmesan", "ricotta", "butter", "white bread", "wholemeal bread",
}
# checked against the raw ingredient text, ambient first ("garlic powder",
# "dried thyme", "evaporated milk" are cupboard items despite the fresh word)
AMBIENT_KEYWORDS = (
    "dried", "ground", "powder", "flakes", "tinned", "canned", " can", "cans", "jar",
    "paste", "puree", "passata", "stock", "cube", "bouillon", "sauce", "vinegar", " oil",
    "flour", "sugar", "honey", "syrup", "rice", "pasta", "spaghetti", "lasagn", "noodle",
    "couscous", "lentil", "oats", "extract", "essence", "baking", "salt", "black pepper",
    "peppercorn", "spice", "seasoning", "herb mix", "wine", "frozen", "walnut", "pine nut",
    "peanut", "hazelnut", "cashew", "raw nuts", "mixed nuts", "nutmeg", "almond",
    "raisin", "cranberr", "desiccated", "mustard", "cumin", "paprika", "cinnamon",
    "evaporated", "condensed", "long life", "uht", "water",
)
FRESH_KEYWORDS = (
    "beef", "pork", "chicken", "lamb", "bacon", "sausage", "salami", "ham", "fish",
    "salmon", "prawn", "cheese", "ricotta", "mozzarella", "parmesan", "halloumi", "feta",
    "cream", "yoghurt", "yogurt", "milk", "butter", "egg", "muffin", "bread", "fresh",
)


def classify(name: str) -> tuple[str, str]:
    """-> (store, reason) by the fresh/ambient heuristic alone."""
    key = resolve_name(name)
    raw = " " + name.lower()
    if key in AMBIENT_CANONICAL:
        return ASDA, "long-life / bulky"
    if key in FRESH_CANONICAL:
        return SAINSBURYS, "fresh"
    if any(k in raw for k in AMBIENT_KEYWORDS):
        return ASDA, "long-life / bulky"
    if any(k in raw for k in FRESH_KEYWORDS):
        return SAINSBURYS, "fresh"
    # everything else is produce/herbs, or something unidentified — both
    # are better picked in person
    return SAINSBURYS, "fresh produce / unidentified"


# Priced as one pack whatever the recipe quantity: the recipe measures
# something other than what's sold (500 ml of stock vs a box of cubes, 12
# garlic cloves vs whole bulbs) — scaling by unit price gave £6.25 of
# stock cubes and 12 bulbs of garlic on the first real run.
ONE_PACK_ITEMS = {"chicken stock", "beef bouillon cube", "garlic", "lemon", "lime", "parsley"}


def line_cost(item: dict, offer: dict | None) -> float | None:
    """Estimated spend for one shopping line at one store: whole packs of
    the priced product, enough to cover the quantity when the unit price
    allows working that out, otherwise one pack."""
    if not offer:
        return None
    pack = offer["pack_price"]
    if resolve_name(item["name"]) in ONE_PACK_ITEMS:
        return pack
    up, basis = offer.get("unit_price"), offer.get("basis")
    qty = None
    if basis == "g" and item["unit"] in UNIT_TO_GRAMS:
        qty = item["amount"] * UNIT_TO_GRAMS[item["unit"]]
    elif basis == "each" and item["unit"] == "each":
        qty = item["amount"]
    if up and qty:
        return max(1, math.ceil(qty * up / pack - 1e-9)) * pack
    return pack


def split(shopping_list: list[dict], prices: dict) -> dict:
    lines = []
    for item in shopping_list:
        key = resolve_name(item["name"])
        store, reason = classify(item["name"])
        p = prices.get(key)
        tier = p["tier"] if p else None
        costs = {s: line_cost(item, p.get(s)) if p else None for s in (ASDA, SAINSBURYS)}
        if p and p.get("like_for_like") and all(v is not None for v in costs.values()):
            cheap, dear = sorted(costs, key=costs.get)
            saving = costs[dear] - costs[cheap]
            if (cheap != store and saving >= PRICE_OVERRIDE_MIN_GBP
                    and saving / costs[dear] >= PRICE_OVERRIDE_PCT):
                reason = (f"price: {p['product_title'][:40]} £{costs[cheap]:.2f} at "
                          f"{'Asda' if cheap == ASDA else 'Sainsbury' + chr(39) + 's'} vs £{costs[dear]:.2f}")
                store = cheap
        lines.append({**item, "key": key, "store": store, "reason": reason, "tier": tier,
                      "est_cost": costs, "product": (p or {}).get("product_title")})

    asda = [l for l in lines if l["store"] == ASDA]
    priced = [l["est_cost"][ASDA] for l in asda if l["est_cost"][ASDA] is not None]
    # unpriced cupboard staples (salt, dried herbs, spices) count as £0 —
    # you almost certainly have them, and on the first real run their
    # guesses were ~£26 of a £67 "basket", enough to fake clearing the minimum
    unpriced = sum(1 for l in asda if l["est_cost"][ASDA] is None
                   and simplicity.tier(l["name"]) != simplicity.STAPLE)
    basket = sum(priced) + unpriced * UNPRICED_ITEM_GUESS_GBP
    moved = False
    if asda and basket < ASDA_MIN_BASKET:
        moved = True
        for l in asda:
            l["store"], l["reason"] = SAINSBURYS, (
                f"moved: Asda basket ~£{basket:.2f} is under the £{ASDA_MIN_BASKET:.0f} minimum")

    return {
        "lines": lines,
        "asda_basket_est": basket,
        "asda_basket_priced": sum(priced),
        "asda_basket_unpriced_lines": unpriced,
        "asda_moved_to_sainsburys": moved,
    }


def tier_summary(result: dict, prices: dict) -> str:
    lines = result["lines"]
    c = [l for l in lines if l["tier"] == "c"]
    d = [l for l in lines if l["tier"] == "d"]
    none = len(lines) - len(c) - len(d)
    lfl = sum(1 for l in c if prices.get(l["key"], {}).get("like_for_like"))
    dates = sorted({prices[l["key"]]["fetched"] for l in c if prices[l["key"]].get("fetched")})
    parts = []
    if c:
        parts.append(f"tier c (trolley.co.uk, fetched {dates[0] if len(dates) == 1 else dates[0] + '…' + dates[-1]}) "
                     f"for {len(c)}/{len(lines)} lines, {lfl} of them like-for-like")
    if d:
        parts.append(f"tier d (your manual_prices.json) for {len(d)}")
    parts.append(f"no price data for {none} — fresh/long-life heuristic only")
    return "; ".join(parts)
