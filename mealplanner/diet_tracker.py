"""
Once a day's breakfast, lunch, and dinner are all picked, this checks the
COMBINED day against the actual targets from the nutrition/gut-health
research sessions:
  - protein 1.8-2.2 g/kg/day, fibre >=30g/day, fat >=0.8g/kg/day (targets.py)
  - 25-30+ distinct plant foods per week (not per day — tracked on a
    rolling weekly state file, since no single day should be expected to
    hit a WEEKLY diversity target alone)
  - at least one fermented-food serving/day (Stanford Wastyk et al. finding
    from the gut-health research — a separate mechanism from fibre alone)

This is where the whole project's original point actually lands: not
"here are three recipes" but "does the day, and the week, add up to the
diet that was actually planned."
"""
import json
import os
from datetime import date

from . import config
from .models import Macros
from .paths import DATA_DIR
from .plant_foods import is_fermented, plant_foods_in_recipe
from .targets import MissingWeight, daily_targets

DIVERSITY_STATE_PATH = os.path.join(DATA_DIR, "diversity_state.json")
DAILY_LOG_PATH = os.path.join(DATA_DIR, "daily_log.json")


def _load_json(path: str, default):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default


def _save_json(path: str, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _current_iso_week_key() -> str:
    today = date.today()
    y, w, _ = today.isocalendar()
    return f"{y}-W{w:02d}"


def load_diversity_state() -> dict:
    state = _load_json(DIVERSITY_STATE_PATH, {"week_key": _current_iso_week_key(), "seen_plants": []})
    current = _current_iso_week_key()
    if state.get("week_key") != current:
        # new week — reset the diversity count, per the "25-30/week" target
        # being a weekly target, not a running total forever
        state = {"week_key": current, "seen_plants": []}
    return state


def update_weekly_diversity(plant_names: set[str]) -> dict:
    state = load_diversity_state()
    seen = set(state["seen_plants"])
    new_ones = plant_names - seen
    seen.update(plant_names)
    state["seen_plants"] = sorted(seen)
    _save_json(DIVERSITY_STATE_PATH, state)
    return {"new_this_meal": sorted(new_ones), "weekly_total": len(seen), "weekly_set": sorted(seen)}


def served_titles() -> set[str]:
    """Every recipe title that has already been eaten, per the daily log."""
    return {title for entry in _load_json(DAILY_LOG_PATH, [])
            for title in entry.get("meals", {}).values()}


def day_totals(meals: list[dict]) -> Macros:
    """Sum recipe-log-schema docs' per-serving "macros" into one Macros."""
    total = Macros()
    for meal in meals:
        m = meal.get("macros", {})
        total = total + Macros(
            calories=m.get("calories", 0) or 0,
            protein_g=m.get("protein", 0) or 0,
            carbs_g=m.get("carbs", 0) or 0,
            fat_g=m.get("fat", 0) or 0,
            fibre_g=m.get("fibre", 0) or 0,
        )
    return total


def check_day(breakfast: dict, lunch: dict, dinner: dict, weight_kg: float | None = None,
              sides: list[dict] | None = None, day: date | None = None,
              track_weekly_diversity: bool = True, log: bool = True) -> dict:
    """Each of breakfast/lunch/dinner is a recipe-log-schema dict (as produced
    by recipe_log_bridge.to_recipe_log_dict) — needs "macros" and
    "ingredients" keys. `sides` (from sides.py) have the same shape and
    count toward every total, but are logged separately from "meals" so
    they never mark a recipe as served.

    `day` is the date being logged (a weekly plan logs future days).
    `track_weekly_diversity=False` skips the ISO-week diversity file — a
    weekly plan measures diversity across the plan itself instead, since
    a 7-day plan rarely lines up with one ISO week.
    `log=False` leaves daily_log.json alone (a preview, not a plan you'll eat)."""
    weight_kg = weight_kg or config.WEIGHT_KG
    meals = {"breakfast": breakfast, "lunch": lunch, "dinner": dinner}
    sides = sides or []

    total = day_totals(list(meals.values()) + sides)
    all_ingredient_names = []
    for meal in list(meals.values()) + sides:
        all_ingredient_names.extend(i["name"] for i in meal.get("ingredients", []))

    estimated = {
        slot: m.get("macrosEstimated", [])
        for slot, m in meals.items() if m.get("macrosEstimated")
    }

    plants_today = plant_foods_in_recipe(all_ingredient_names)
    diversity = update_weekly_diversity(plants_today) if track_weekly_diversity else None
    fermented_today = any(is_fermented(n) for n in all_ingredient_names)

    result = {
        "date": (day or date.today()).isoformat(),
        "meals": {slot: m.get("title", "?") for slot, m in meals.items()},
        "sides": [s["title"] for s in sides],
        "totals": total.round(),
        "diversity": diversity,
        "plants": sorted(plants_today),
        "fermented_food_present": fermented_today,
        "estimated_macros": estimated,
    }

    try:
        targets = daily_targets(weight_kg)
        result["targets"] = targets
        result["pct_of_target"] = {
            "protein": round(100 * total.protein_g / targets["protein_g_min"], 0),
            "fibre": round(100 * total.fibre_g / targets["fibre_g_min"], 0),
            "fat": round(100 * total.fat_g / targets["fat_g_min"], 0),
        }
    except MissingWeight as e:
        result["targets_error"] = str(e)

    if not log:
        return result
    log = _load_json(DAILY_LOG_PATH, [])
    log_entry = dict(result)
    log_entry["totals"] = {
        "calories": total.round().calories, "protein_g": total.round().protein_g,
        "carbs_g": total.round().carbs_g, "fat_g": total.round().fat_g,
        "fibre_g": total.round().fibre_g,
    }
    log.append(log_entry)
    _save_json(DAILY_LOG_PATH, log)
    return result


def print_day_report(result: dict):
    print(f"\n{'=' * 60}\nDay check — {result['date']}\n{'=' * 60}")
    for slot, title in result["meals"].items():
        print(f"  {slot.capitalize():10s}: {title}")
    for side in result.get("sides", []):
        print(f"  {'+ Side':10s}: {side}")

    t = result["totals"]
    print(f"\nDay totals: {t.calories:.0f} kcal, {t.protein_g:.1f}g protein, "
          f"{t.fibre_g:.1f}g fibre, {t.fat_g:.1f}g fat, {t.carbs_g:.1f}g carbs")
    for slot, fields in result.get("estimated_macros", {}).items():
        print(f"  * {slot}: publisher gave no {'/'.join(fields)} figure — estimated from "
              f"ingredients (lower bound: only table-known ingredients are counted)")

    if "pct_of_target" in result:
        p = result["pct_of_target"]
        print(f"\nAgainst daily targets: protein {p['protein']:.0f}% of min, "
              f"fibre {p['fibre']:.0f}% of {result['targets']['fibre_g_min']:.0f}g target, "
              f"fat {p['fat']:.0f}% of min")
    else:
        print(f"\n{result.get('targets_error', 'target comparison unavailable')}")

    d = result["diversity"]
    # canonical keys carry a ", raw"/", dry" qualifier — drop it for display,
    # otherwise "jalapeno, sliced" reads as two separate plants in the list
    new_today = [n.split(",")[0] for n in d["new_this_meal"]]
    print(f"\nPlant-food diversity this week: {d['weekly_total']}/25-30 target "
          f"(+{len(new_today)} new today: {', '.join(new_today) or 'none'})")

    print(f"Fermented food today: {'yes' if result['fermented_food_present'] else 'NO — add a yoghurt/kimchi/kefir side'}")
