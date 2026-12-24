"""
python -m mealplanner plan          (plans the next 7 days + one weekly shop)
python -m mealplanner plan --days 1  (just today)

Plans a whole week at once, so the shopping can be done in one go:
  - every slot — breakfast, lunch and dinner — is batch-repeated: the
    same recipe for a block of days (default 3, balanced over the week,
    so 7 days = 3+2+2), matching "cook 2-3x/week, eat it 2-3 days"
  - a dinner batch still in progress from a previous run fills the first
    dinner block, and isn't shopped for again
  - the day a slot starts a new block, the recipe(s) starting that day are
    picked jointly from each slot's pool for the best fit to your protein
    and fibre targets without overshooting fat; whatever gap is left
    (usually protein) is filled with simple sides from sides.py
  - one shopping list for the whole week: every recipe's ingredients
    scaled to the servings you'll actually eat (days eaten / recipe
    servings; --whole-batches buys full recipes instead), plus every
    side, merged into one line per ingredient

Each slot's pool is every recipe already fetched into discovered_<slot>/
that hasn't been eaten or planned yet (per daily_log.json); the rota only
fetches more when a pool is too small to choose from. Planned days are
logged with their dates, so next week's plan won't repeat this week's
recipes. The full plan is also written to weekly_plan.json.
"""
import argparse
import glob
import itertools
import json
import math
import os
import re
from datetime import date, timedelta

from . import config, simplicity, store_prices, store_split
from .diet_tracker import check_day, day_totals, served_titles
from .nutrition_db import UNIT_TO_GRAMS, resolve_name
from .paths import DATA_DIR
from .plant_foods import is_fermented, plant_foods_in_recipe
from .rota import run_rota
from .sides import pick_sides
from .targets import MissingWeight, daily_targets

HERE = DATA_DIR
DINNER_BATCH_STATE_PATH = os.path.join(HERE, "dinner_batch_state.json")
WEEKLY_PLAN_PATH = os.path.join(HERE, "weekly_plan.json")

SLOTS = ("breakfast", "lunch", "dinner")

# beyond the recipes a plan strictly needs, keep this many extra unplanned
# candidates per slot so there's actually a choice to make
POOL_SPARE = 3
MAX_FETCH_ROUNDS = 3

# scoring weights — see _score()
FAT_OVER_WEIGHT = 0.5
NEW_PLANT_BONUS = 0.02
NO_FERMENTED_PENALTY = 0.1
TARGET_MISS_PENALTY = 0.15


def _load_dinner_batch_state() -> dict:
    if os.path.exists(DINNER_BATCH_STATE_PATH):
        with open(DINNER_BATCH_STATE_PATH) as f:
            return json.load(f)
    return {"recipe": None, "days_remaining": 0}


def _save_dinner_batch_state(state: dict):
    with open(DINNER_BATCH_STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def _discovered_dir(slot: str) -> str:
    return os.path.join(HERE, f"discovered_{slot}")


def _unserved(slot: str, served: set[str]) -> list[dict]:
    docs, titles = [], set()
    for path in sorted(glob.glob(os.path.join(_discovered_dir(slot), "*.json"))):
        with open(path) as f:
            doc = json.load(f)
        if doc["title"] in served or doc["title"] in titles:
            continue
        titles.add(doc["title"])
        docs.append(doc)
    return docs


def candidate_pool(slot: str, served: set[str], need: int) -> list[dict]:
    """Unserved recipes for a slot, fetching more via the rota (a few rounds
    at most) until there are at least `need` of them."""
    pool = _unserved(slot, served)
    for _ in range(MAX_FETCH_ROUNDS):
        if len(pool) >= need:
            break
        short = need - len(pool)
        print(f"[{slot}] {len(pool)} unserved recipe(s) queued, want {need} — fetching more.")
        # dinner rejects non-batch-suitable recipes, so ask for extra
        run_rota(slot=slot, limit_per_cycle=max(3, 2 * short), out_dir=_discovered_dir(slot))
        pool = _unserved(slot, served)
    return pool


def _balanced_blocks(start: int, days: int, length: int) -> list[tuple[int, int]]:
    """Split `days` days from `start` into blocks of about `length` days,
    as even as possible (7 at 3 -> 3+2+2, not 3+3+1)."""
    if days <= 0:
        return []
    n = math.ceil(days / length)
    base, extra = divmod(days, n)
    blocks, d = [], start
    for i in range(n):
        size = base + (1 if i < extra else 0)
        blocks.append((d, size))
        d += size
    return blocks


def _score(meals: list[dict], weight_kg: float, targets: dict, seen_plants: set[str]) -> float:
    """Lower is better. Fraction of the protein, fibre and fat minimums
    still missing, plus (half-weighted) fraction by which fat exceeds the
    top of the 0.8-1.0 g/kg range, plus a flat penalty for no fermented food,
    minus a small bonus per plant food not yet in the plan so far.
    Estimated macros are lower bounds, so a recipe with a sparse panel is
    never favoured on the strength of an estimate."""
    t = day_totals(meals)
    protein_short = max(0.0, 1 - t.protein_g / targets["protein_g_min"])
    fibre_short = max(0.0, 1 - t.fibre_g / targets["fibre_g_min"])
    fat_short = max(0.0, 1 - t.fat_g / targets["fat_g_min"])
    fat_max = weight_kg * config.FAT_G_PER_KG_MAX
    fat_over = max(0.0, t.fat_g / fat_max - 1)
    names = [i["name"] for m in meals for i in m.get("ingredients", [])]
    new_plants = len(plant_foods_in_recipe(names) - seen_plants)
    no_fermented = not any(is_fermented(n) for n in names)
    # flat cost for missing a minimum at all, on top of by how much — so a
    # day at 97% protein doesn't look nearly as good as one at 100%
    misses = (protein_short > 0) + (fibre_short > 0) + (fat_short > 0)
    return (protein_short + fibre_short + fat_short + TARGET_MISS_PENALTY * misses
            + FAT_OVER_WEIGHT * fat_over
            + NO_FERMENTED_PENALTY * no_fermented - NEW_PLANT_BONUS * new_plants)


def make_scorer(weight_kg: float | None, seen_plants: set[str]):
    """score(meals) -> float for today's targets, or None if there's no
    bodyweight to derive targets from. `seen_plants` is read live, so the
    caller can grow it as the plan fills in."""
    weight_kg = weight_kg or config.WEIGHT_KG
    try:
        targets = daily_targets(weight_kg)
    except MissingWeight as e:
        print(f"Can't score recipes against targets ({e}) — taking the first of each pool, no sides.")
        return None
    return lambda meals: _score(meals, weight_kg, targets, seen_plants)


def plan_week(days: int, block_days: dict[str, int], weight_kg: float | None,
              pools: dict[str, list[dict]] | None = None, use_state: bool = True) -> dict:
    """`pools` ({slot: [recipe docs]}) replaces the discovered_<slot>/ pools
    and never fetches more. `use_state=False` ignores the daily log and the
    dinner batch carry-over, and writes no state: a preview, as the GUI and
    --sample use it."""
    served = served_titles() if use_state else set()
    batch = _load_dinner_batch_state() if use_state else {"recipe": None, "days_remaining": 0}

    # which days each slot starts a new recipe
    starts: dict[str, dict[int, int]] = {}
    carry_days = 0
    for slot in SLOTS:
        first = 0
        if slot == "dinner" and batch.get("recipe") and batch.get("days_remaining", 0) > 0:
            carry_days = min(batch["days_remaining"], days)
            first = carry_days
        starts[slot] = dict(_balanced_blocks(first, days - first, block_days[slot]))

    if pools is None:
        pools = {slot: candidate_pool(slot, served, len(starts[slot]) + POOL_SPARE) for slot in SLOTS}
    else:
        pools = {slot: [r for r in pools.get(slot, []) if r["title"] not in served] for slot in SLOTS}

    seen_plants: set[str] = set()
    score = make_scorer(weight_kg, seen_plants)
    current: dict[str, dict | None] = {slot: None for slot in SLOTS}
    blocks: list[dict] = []
    open_block: dict[str, dict] = {}
    used = set()
    plan_days = []
    # same meals -> same sides, so a block's days shop and prep identically
    sides_for: dict[tuple[str, ...], list[dict]] = {}

    if carry_days:
        current["dinner"] = batch["recipe"]
        open_block["dinner"] = {"slot": "dinner", "doc": batch["recipe"], "start": 0,
                                "days": carry_days, "already_cooked": True}
        blocks.append(open_block["dinner"])
        used.add(batch["recipe"]["title"])

    for d in range(days):
        starting = [slot for slot in SLOTS if d in starts[slot]]
        options = []
        for slot in SLOTS:
            if slot not in starting:
                options.append([current[slot]])
                continue
            cands = [r for r in pools[slot] if r["title"] not in used]
            if not cands:
                if current[slot] is None:
                    raise RuntimeError(
                        f"No {slot} recipe available at all — try: python -m mealplanner rota --slot {slot} --limit 5")
                print(f"[{slot}] pool ran out — repeating {current[slot]['title']} for longer.")
                cands = [current[slot]]
            else:
                # second_brain.py's top-ups wait until its own recipes run out
                cands = [r for r in cands if not r.get("topUp")] or cands
                # skip recipes needing several one-off specialty ingredients
                # nothing else in the plan uses — unless that's all there is
                selected = [b["doc"] for b in blocks]
                simple_enough = [r for r in cands if len(simplicity.unshared_specialties(r, selected))
                                 <= simplicity.MAX_UNSHARED_SPECIALTY]
                cands = simple_enough or cands
            options.append(cands)

        def cost(c: tuple) -> float:
            # nutrition is judged AFTER sides — sides can close a protein or
            # fibre gap, a recipe's one-off ingredients can't be undone — plus
            # the simplicity penalty for each recipe starting today, counting
            # both the plan so far and the other recipes in this combo as
            # places a specialty ingredient could be shared
            meals = list(c)
            key = tuple(m["title"] for m in meals)
            if key not in sides_for:
                sides_for[key] = pick_sides(meals, score)
            total = score(meals + sides_for[key])
            selected = [b["doc"] for b in blocks]
            for slot, doc in zip(SLOTS, c, strict=True):
                if slot in starting and doc is not current[slot]:  # noqa: B023 (cost() is only called within this loop pass)
                    others = selected + [o for o in c if o is not doc]
                    total += simplicity.penalty(doc, others)
            return total

        combo = (min(itertools.product(*options), key=cost)
                 if score else tuple(o[0] for o in options))

        for slot, doc in zip(SLOTS, combo, strict=True):
            if slot not in starting:
                continue
            length = starts[slot][d]
            if doc is current[slot]:        # pool ran out: extend the running block
                open_block[slot]["days"] += length
                continue
            current[slot] = doc
            used.add(doc["title"])
            open_block[slot] = {"slot": slot, "doc": doc, "start": d, "days": length,
                                "already_cooked": False}
            blocks.append(open_block[slot])

        meals = list(combo)
        key = tuple(m["title"] for m in meals)
        if key not in sides_for:
            sides_for[key] = pick_sides(meals, score) if score else []
        sides = sides_for[key]
        names = [i["name"] for m in meals + sides for i in m.get("ingredients", [])]
        seen_plants.update(plant_foods_in_recipe(names))
        plan_days.append({"meals": meals, "sides": sides})

    # the plan covers every batch through its last day
    if use_state:
        _save_dinner_batch_state({"recipe": current["dinner"], "days_remaining": 0})
    return {"days": plan_days, "blocks": blocks, "plants": seen_plants}


_TO_METRIC = {"kg": ("g", 1000.0), "lb": ("g", 453.6), "oz": ("g", 28.35), "l": ("ml", 1000.0)}


def shopping_needs(plan: dict, whole_batches: bool) -> list[tuple[str, float, str]]:
    needed = []
    for b in plan["blocks"]:
        if b["already_cooked"]:
            continue
        doc = b["doc"]
        servings = doc.get("servings") or 1
        factor = math.ceil(b["days"] / servings) if whole_batches else b["days"] / servings
        b["shop_factor"] = factor
        for i in doc.get("ingredients", []):
            if re.fullmatch(r"(?:reserved )?(?:pasta )?(?:cooking )?water", i["name"].strip().lower()):
                continue   # tap water isn't shopping
            amount, unit = float(i["amount"]) * factor, i["unit"]
            if unit == "each":
                amount = math.ceil(amount - 1e-9)   # can't buy 0.4 of an onion
            elif unit in _TO_METRIC:                # one unit system on the list
                to_unit, mult = _TO_METRIC[unit]
                amount, unit = amount * mult, to_unit
            needed.append((i["name"], amount, unit))
    for day in plan["days"]:
        for side in day["sides"]:
            for i in side["ingredients"]:
                needed.append((i["name"], float(i["amount"]), i["unit"]))
    return needed


def combine_shopping_list(needed: list[tuple[str, float, str]]) -> list[dict]:
    """Merge the same ingredient across recipes/sides into one line. Lines
    merge by canonical name (nutrition_db.resolve_name) but show the first
    recipe's own wording. Amounts only add up when the units match, or both
    convert to grams (weight/volume) — "each" vs "g" is never guessed at,
    it just stays a separate line."""
    lines: dict[str, dict] = {}
    for name, amount, unit in needed:
        key = resolve_name(name)
        line = lines.get(key)
        if line is None:
            lines[key] = {"name": name, "amount": amount, "unit": unit}
        elif line["unit"] == unit:
            line["amount"] += amount
        elif line["unit"] in UNIT_TO_GRAMS and unit in UNIT_TO_GRAMS:
            line["amount"] = (line["amount"] * UNIT_TO_GRAMS[line["unit"]]
                              + amount * UNIT_TO_GRAMS[unit])
            line["unit"] = "g"
        else:
            lines[f"{key} ({unit})"] = {"name": name, "amount": amount, "unit": unit}
    return list(lines.values())


def _fmt_amount(amount: float, unit: str) -> str:
    # grams/ml to the nearest whole unit (never "132.04 g"); everything else
    # keeps up to 2 decimals so 1/2 tsp doesn't print as "0 tsp"
    if unit in ("g", "ml"):
        return str(max(1, round(amount)))
    return f"{amount:.2f}".rstrip("0").rstrip(".")


def _day_label(d: date) -> str:
    return d.strftime("%a %d %b")


def day_met(result: dict) -> bool | None:
    """True if the day reaches every minimum, None if there are no targets."""
    p = result.get("pct_of_target")
    if p is None:
        return None
    return p["protein"] >= 100 and p["fibre"] >= 100 and p["fat"] >= 100


def describe_blocks(plan: dict, start: date, whole_batches: bool) -> list[dict]:
    """One row per cooking block, in slot order: what to cook, when and how
    much. Call after shopping_needs(), which sets each block's shop_factor."""
    rows = []
    for slot in SLOTS:
        for blk in (b for b in plan["blocks"] if b["slot"] == slot):
            first = start + timedelta(days=blk["start"])
            last = first + timedelta(days=blk["days"] - 1)
            span = first.strftime("%a") if blk["days"] == 1 else f"{first.strftime('%a')}–{last.strftime('%a')}"
            doc = blk["doc"]
            if blk["already_cooked"]:
                how = "already cooked (leftover batch)"
            elif whole_batches:
                how = f"cook {blk['shop_factor']}x the recipe ({doc.get('servings')} servings each)"
            else:
                how = f"make {blk['days']} of its {doc.get('servings')} servings"
            others = [b["doc"] for b in plan["blocks"] if b["doc"] is not doc]
            spec = sorted(simplicity.specialty_ingredients(doc))
            one_off = simplicity.unshared_specialties(doc, others)
            rows.append({
                "slot": slot, "span": span, "first_day": first, "last_day": last,
                "days": blk["days"], "title": doc["title"], "source": doc.get("source"),
                "how": how, "already_cooked": blk["already_cooked"],
                "n_ingredients": len(doc.get("ingredients", [])),
                "specialty": [(sp, sp in one_off) for sp in spec],
            })
    return rows


def build_week_plan(start: date, days: int = 7, block_days: dict[str, int] | None = None,
                    whole_batches: bool = False, weight_kg: float | None = None,
                    pools: dict[str, list[dict]] | None = None, use_state: bool = True) -> dict:
    """Plan `days` days from `start` and build the merged shopping list
    (not yet priced). Returns plain data for the CLI to print and the GUI to
    show. With use_state=False nothing is read from or written to the
    daily log or batch state."""
    block_days = block_days or {"breakfast": 3, "lunch": 3, "dinner": 3}
    plan = plan_week(days, block_days, weight_kg, pools=pools, use_state=use_state)

    results = []
    for d, day in enumerate(plan["days"]):
        b, l, dn = day["meals"]
        results.append(check_day(b, l, dn, weight_kg=weight_kg, sides=day["sides"],
                                 day=start + timedelta(days=d), track_weekly_diversity=False,
                                 log=use_state))

    needed = shopping_needs(plan, whole_batches)
    shopping_list = combine_shopping_list(needed)
    estimated = {b["doc"]["title"]: b["doc"].get("macrosEstimated") for b in plan["blocks"]
                 if b["doc"].get("macrosEstimated")}
    return {
        "start": start, "end": start + timedelta(days=days - 1), "days": days,
        "whole_batches": whole_batches, "plan": plan, "results": results,
        "cook": describe_blocks(plan, start, whole_batches),
        "days_met": sum(bool(day_met(r)) for r in results),
        "fermented_days": sum(r["fermented_food_present"] for r in results),
        "n_plants": len(plan["plants"]), "estimated": estimated,
        "shopping_list": shopping_list,
    }


def price_shopping_list(shopping_list: list[dict], refresh: bool) -> tuple[dict, dict]:
    """(prices, shop): price data for the list and its Sainsbury's/Asda
    split. refresh=False uses cached prices only (no web requests)."""
    keys = sorted({resolve_name(i["name"]) for i in shopping_list})
    prices = store_prices.prices_for(keys, refresh_stale=refresh)
    return prices, store_split.split(shopping_list, prices)


def price_label(line: dict, prices: dict, store: str) -> str:
    cost = line["est_cost"].get(store)
    approx = line["tier"] == "c" and not prices.get(line["key"], {}).get("like_for_like")
    return (f"~£{cost:.2f} [{line['tier']}{'~' if approx else ''}]" if cost is not None else "[no price]")


def main():
    ap = argparse.ArgumentParser(prog="mealplanner plan", description="Plan the next N days (default a week) and one shopping list for them.")
    ap.add_argument("--days", type=int, default=7, help="how many days to plan (default 7)")
    ap.add_argument("--start", type=date.fromisoformat, default=None,
                     help="first day of the plan, YYYY-MM-DD (default today)")
    ap.add_argument("--breakfast-days", type=int, default=3,
                     help="days in a row to eat the same breakfast (default 3)")
    ap.add_argument("--lunch-days", type=int, default=3,
                     help="days in a row to eat the same lunch (default 3)")
    ap.add_argument("--dinner-batch-days", type=int, default=3,
                     help="days one dinner batch covers (default 3)")
    ap.add_argument("--whole-batches", action="store_true",
                     help="shop for whole recipes (cook the full batch) rather than "
                          "scaling each recipe to the servings you'll eat")
    ap.add_argument("--weight-kg", type=float, default=None)
    ap.add_argument("--no-price-refresh", action="store_true",
                     help="use cached store prices only, no trolley.co.uk requests")
    ap.add_argument("--sample", action="store_true",
                     help="plan from the built-in sample recipes: no web requests, "
                          "and nothing is logged or saved")
    args = ap.parse_args()

    start = args.start or date.today()
    block_days = {"breakfast": args.breakfast_days, "lunch": args.lunch_days,
                  "dinner": args.dinner_batch_days}
    pools = None
    if args.sample:
        from .sample_recipes import sample_pools
        pools = sample_pools()
    week = build_week_plan(start, args.days, block_days, args.whole_batches, args.weight_kg,
                           pools=pools, use_state=not args.sample)
    plan, results, shopping_list = week["plan"], week["results"], week["shopping_list"]

    print(f"\n{'=' * 64}\nPlan: {_day_label(start)} – {_day_label(week['end'])}\n{'=' * 64}")

    print("\nWhat to cook (same recipe for each block of days):")
    for row in week["cook"]:
        print(f"  {row['slot'].capitalize():9s} {row['span']:8s} {row['title']}  — {row['how']}")
        spec_txt = ", ".join(f"{s}{' (this recipe only)' if one else ''}" for s, one in row["specialty"]) or "none"
        print(f"  {'':18s} {row['n_ingredients']} ingredients · specialty: {spec_txt}")

    print("\nDay by day:")
    for r in results:
        d = date.fromisoformat(r["date"])
        m = r["meals"]
        print(f"  {_day_label(d)}  B: {m['breakfast']}\n              L: {m['lunch']}\n              D: {m['dinner']}")
        if r["sides"]:
            print(f"              + {', '.join(r['sides'])}")
        t = r["totals"]
        if "pct_of_target" in r:
            p = r["pct_of_target"]
            met = day_met(r)
            print(f"              {t.calories:.0f} kcal · protein {p['protein']:.0f}% · fibre {p['fibre']:.0f}% "
                  f"· fat {p['fat']:.0f}% of min · fermented {'yes' if r['fermented_food_present'] else 'NO'}"
                  f"{'' if met else '   <- below target'}")

    n = len(results)
    print(f"\nWeek: targets met on {week['days_met']}/{n} days · fermented food on {week['fermented_days']}/{n} days · "
          f"{week['n_plants']} distinct plant foods (target 25-30/week)")

    for title, fields in week["estimated"].items():
        print(f"  * {title}: publisher gave no {'/'.join(fields)} figure — estimated from ingredients")

    refresh = not (args.no_price_refresh or args.sample)
    if not args.sample:
        store_prices.ensure_manual_template()
    if refresh:
        print("\nChecking prices (trolley.co.uk, cached for a week; --no-price-refresh to skip)...")
    prices, shop = price_shopping_list(shopping_list, refresh)

    print(f"\n{'=' * 64}\nShopping list for the week\n{'=' * 64}")
    print("(everything the week needs — skip whatever you already have in)")
    if not args.whole_batches:
        print("(recipes scaled to the servings you'll eat — scale them the same way when cooking)")
    print(f"Price data: {store_split.tier_summary(shop, prices)}")
    print("  [c] same product priced at both stores · [c~] each store's cheapest listed product, "
          "not like-for-like (basket estimate only) · [d] your manual table")
    for store in (store_split.SAINSBURYS, store_split.ASDA):
        lines = [l for l in shop["lines"] if l["store"] == store]
        print(f"\n--- {store_split.STORE_LABEL[store]} — {len(lines)} items ---")
        for l in lines:
            print(f"  - {_fmt_amount(l['amount'], l['unit'])} {l['unit']} {l['name']}   "
                  f"{price_label(l, prices, store)} · {l['reason']}")
        if store == store_split.ASDA and lines:
            print(f"  Estimated Asda basket ~£{shop['asda_basket_est']:.2f} "
                  f"(£{shop['asda_basket_priced']:.2f} priced + {shop['asda_basket_unpriced_lines']} unpriced non-staple "
                  f"lines guessed at £{store_split.UNPRICED_ITEM_GUESS_GBP:.2f}; unpriced cupboard staples counted as "
                  f"already in) vs £{store_split.ASDA_MIN_BASKET:.0f} "
                  f"minimum; delivery ~£{store_split.ASDA_DELIVERY_FEE_EST:.2f} (your estimate, not fetched)")
    if shop["asda_moved_to_sainsburys"]:
        print(f"\nNo Asda order this week: the delivery portion came to ~£{shop['asda_basket_est']:.2f}, "
              f"under Asda's £{store_split.ASDA_MIN_BASKET:.0f} minimum — everything is on the Sainsbury's list.")

    if args.sample:
        print("\nSample plan: nothing was logged or saved.")
        return
    with open(WEEKLY_PLAN_PATH, "w") as f:
        json.dump({
            "start": start.isoformat(),
            "days": [{"date": r["date"], "meals": r["meals"], "sides": r["sides"],
                      "pct_of_target": r.get("pct_of_target"),
                      "fermented_food_present": r["fermented_food_present"]} for r in results],
            "cook": [{"slot": b["slot"], "title": b["doc"]["title"], "source": b["doc"].get("source"),
                      "first_day": (start + timedelta(days=b["start"])).isoformat(), "days": b["days"],
                      "already_cooked": b["already_cooked"]} for b in plan["blocks"]],
            "shopping_list": [{"name": l["name"], "amount": l["amount"], "unit": l["unit"],
                               "store": l["store"], "reason": l["reason"], "price_tier": l["tier"],
                               "est_cost": l["est_cost"].get(l["store"])} for l in shop["lines"]],
            "price_data": store_split.tier_summary(shop, prices),
            "asda_basket_est": round(shop["asda_basket_est"], 2),
        }, f, indent=2)
    print(f"\nFull plan saved to {os.path.basename(WEEKLY_PLAN_PATH)}.")


if __name__ == "__main__":
    main()
