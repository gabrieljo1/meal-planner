"""
Compares a recipe's per-serving macros against your daily targets, derived
from config.WEIGHT_KG per the protein/fibre/fat figures from the nutrition
research session. No calorie target is computed here — that needs a TDEE
estimate (activity level, height, age), which nothing in this project has
gathered, so it's left out rather than invented.
"""
from . import config
from .models import Macros


class MissingWeight(Exception):
    pass


def daily_targets(weight_kg: float | None = None) -> dict:
    weight_kg = weight_kg or config.WEIGHT_KG
    if not weight_kg:
        raise MissingWeight(
            "config.WEIGHT_KG is not set — edit config.py and fill in your "
            "current bodyweight in kg before running target comparisons."
        )
    lo, hi = config.PROTEIN_G_PER_KG_RANGE
    return {
        "protein_g_min": round(weight_kg * lo, 1),
        "protein_g_max": round(weight_kg * hi, 1),
        "fat_g_min": round(weight_kg * config.FAT_G_PER_KG_MIN, 1),
        "fibre_g_min": config.FIBRE_G_PER_DAY_MIN,
    }


def compare_to_targets(macros_per_serving: Macros, weight_kg: float | None = None) -> dict:
    targets = daily_targets(weight_kg)
    return {
        "targets": targets,
        "this_serving": {
            "protein_pct_of_min": round(100 * macros_per_serving.protein_g / targets["protein_g_min"], 0),
            "fibre_pct_of_daily": round(100 * macros_per_serving.fibre_g / targets["fibre_g_min"], 0),
            "fat_pct_of_min": round(100 * macros_per_serving.fat_g / targets["fat_g_min"], 0),
        },
    }


def print_target_comparison(macros_per_serving: Macros, weight_kg: float | None = None):
    try:
        result = compare_to_targets(macros_per_serving, weight_kg)
    except MissingWeight as e:
        print(f"\n-- Target comparison skipped --\n  {e}")
        return
    t, s = result["targets"], result["this_serving"]
    print("\n-- Against your daily targets --")
    print(f"  Daily targets: {t['protein_g_min']}-{t['protein_g_max']}g protein, "
          f">={t['fibre_g_min']}g fibre, >={t['fat_g_min']}g fat")
    print(f"  This one serving provides: {s['protein_pct_of_min']:.0f}% of min daily protein, "
          f"{s['fibre_pct_of_daily']:.0f}% of daily fibre, {s['fat_pct_of_min']:.0f}% of min daily fat")
