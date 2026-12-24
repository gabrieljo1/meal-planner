"""
Simple sides that plan_day.py adds on top of the day's three recipes to
close what they leave short — mostly protein (one publisher serving each
of breakfast/lunch/dinner rarely gets near 1.8 g/kg), plus fibre and a
fermented food.

Each side is a fixed, realistic portion of one nutrition_db ingredient, so
its macros come from the same table as everything else and it flows
through the diversity/fermented checks and the shopping list exactly like
a recipe ingredient. Side docs use the same shape as recipe-log docs
("title", "ingredients", "macros") so diet_tracker.day_totals() sums them
unchanged.
"""
from .nutrition_db import macros_for

# (label, canonical ingredient, amount, unit)
SIDES = [
    # protein-led
    ("Greek yoghurt, low fat (200g)",      "greek yoghurt, low fat",         200, "g"),
    ("Cottage cheese (150g)",              "cottage cheese",                 150, "g"),
    ("Tuna, 1 small can drained (110g)",   "tuna, canned in water, drained", 110, "g"),
    ("Grilled chicken breast (150g raw)",  "chicken breast, raw",            150, "g"),
    ("Boiled eggs (2)",                    "eggs",                           2,   "each"),
    ("Edamame (150g)",                     "edamame, cooked",                150, "g"),
    # fibre-led
    ("Lentils, cooked (150g)",             "lentils, cooked",                150, "g"),
    ("Chickpeas, drained (120g)",          "chickpeas, canned, drained",     120, "g"),
    ("Black beans, drained (120g)",        "black beans, canned, drained",   120, "g"),
    ("Peas (100g)",                        "peas, frozen",                   100, "g"),
    ("Broccoli, steamed (150g)",           "broccoli, raw",                  150, "g"),
    ("Apple (1)",                          "apple",                          1,   "each"),
    ("Banana (1)",                         "banana",                         1,   "each"),
    ("Almonds (30g)",                      "almonds",                        30,  "g"),
    ("Wholemeal toast (2 slices, 80g)",    "wholemeal bread",                80,  "g"),
    ("Porridge oats (50g dry)",            "oats, dry",                      50,  "g"),
]

MAX_SIDES = 4
# don't let sides turn the day into a second day's worth of food
MAX_SIDES_KCAL = 900
# a side must improve the day score by at least this much to be worth adding
MIN_GAIN = 0.03


def side_doc(label: str, ingredient: str, amount: float, unit: str) -> dict:
    m = macros_for(ingredient, amount, unit)
    return {
        "title": label,
        "ingredients": [{"name": ingredient, "amount": str(amount), "unit": unit}],
        "macros": {"calories": round(m.calories), "protein": round(m.protein_g, 1),
                   "fibre": round(m.fibre_g, 1), "fat": round(m.fat_g, 1),
                   "carbs": round(m.carbs_g, 1)},
    }


def all_side_docs() -> list[dict]:
    return [side_doc(*s) for s in SIDES]


def pick_sides(meals: list[dict], score) -> list[dict]:
    """Greedy: repeatedly add the side that most lowers score(meals + sides)
    (lower is better), each side at most once, until no side improves it
    by MIN_GAIN, or MAX_SIDES / MAX_SIDES_KCAL is reached."""
    chosen: list[dict] = []
    remaining = all_side_docs()
    current = score(meals)
    while remaining and len(chosen) < MAX_SIDES:
        kcal_so_far = sum(s["macros"]["calories"] for s in chosen)
        affordable = [s for s in remaining
                      if kcal_so_far + s["macros"]["calories"] <= MAX_SIDES_KCAL]
        if not affordable:
            break
        best = min(affordable, key=lambda s: score(meals + chosen + [s]))
        best_score = score(meals + chosen + [best])
        if current - best_score < MIN_GAIN:
            break
        chosen.append(best)
        remaining.remove(best)
        current = best_score
    return chosen
