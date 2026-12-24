"""
How "simple to shop for" a recipe is — used by plan_day.py's recipe
selection to avoid recipes that need a one-off specialty ingredient (a jar
of Thai curry paste, a tub of ricotta) that gets bought for one recipe and
mostly goes to waste, and to prefer recipes with fewer ingredients overall.

Every ingredient falls in one of three tiers, by its canonical name
(nutrition_db.resolve_name) or, failing that, keywords in its raw name:
  - STAPLE:   kept in anyway / used everywhere / keeps for months (oil,
              garlic, onion, salt, eggs, flour, stock, common dried herbs
              and spices, tinned tomatoes, rice, pasta...). Never penalised.
  - EVERYDAY: ordinary fresh food you'd buy for plenty of meals (broccoli,
              cheddar, chicken thighs, lemons...). Not specialty — only
              counts toward the recipe's total ingredient count.
  - SPECIALTY: everything else (fish sauce, mirin, pearl couscous,
              ricotta, pine nuts, espelette pepper...). Penalised, much more
              heavily when no other recipe in the week's plan uses it.

The lists were built from the 158 distinct ingredients across the recipes
actually fetched into discovered_*/ (see how often each appears) — extend
them as new recipes show up. Parsing leftovers from "build your own"
template recipes ("your favourite spice", "fat", "fruit") land in
SPECIALTY; that slightly penalises those recipes, which is fair enough —
they need shopping decisions the plan can't make for you.
"""
from .nutrition_db import resolve_name

STAPLE = "staple"
EVERYDAY = "everyday"
SPECIALTY = "specialty"

# canonical names (as resolve_name returns them)
STAPLE_CANONICAL = {
    "olive oil", "vegetable oil", "oil", "garlic", "onion", "eggs",
    "sugar, white", "butter", "whole milk", "semi-skimmed milk", "full fat milk",
    "white rice, cooked", "brown rice, cooked", "white pasta, dry",
    "white pasta, cooked", "tinned chopped tomatoes", "tomato puree",
    "chicken breast, raw", "carrot, raw", "celery", "lemon",
    "white potato, boiled", "oats, dry", "white bread", "wholemeal bread",
    "peas, frozen", "honey", "soy sauce", "cheddar-style cheese, shredded",
    "parsley", "thyme", "oregano", "sage", "rosemary", "bay", "chilli",
    "ginger", "black pepper", "black peppercorn", "chicken stock", "lasagna",
}

# substrings of the raw (lowercased) ingredient text — catches the many
# ways salt/stock/flour/spices get written ("cooking salt / kosher salt",
# "vegetable or chicken stock", "plain / all purpose flour")
STAPLE_KEYWORDS = (
    "salt", "black pepper", "peppercorn", "water", "stock", "broth",
    "bouillon", "flour", "sugar", "baking powder", "baking soda", "bicarb",
    "vanilla", "olive oil", "vegetable oil", "sunflower oil", "canola oil",
    "passata", "chopped tomato", "crushed tomato", "tomato paste",
    "tomato puree", "dried thyme", "dried oregano", "dried basil",
    "mixed herb", "italian herb", "paprika", "cumin", "cinnamon",
    "coriander powder", "ground coriander", "curry powder", "nutmeg",
    "chilli flakes", "chili flakes", "chilli powder", "onion powder",
    "garlic powder", "bay lea", "long grain", "basmati", "spaghetti",
    "penne",
)

EVERYDAY_CANONICAL = {
    # meat / fish / dairy
    "chicken thigh, skinless, raw", "chicken", "beef mince, 20% fat, raw",
    "beef mince, 5% fat, raw", "pork mince, raw", "turkey mince, raw",
    "bacon, streaky, raw", "bacon, lean back, raw", "streaky bacon",
    "pork sausage", "pork shoulder", "chuck beef", "salmon, raw", "cod, raw", "tuna, canned in water, drained",
    "greek yoghurt, full fat", "greek yoghurt, low fat", "natural yoghurt",
    "double cream", "single cream", "sour cream", "mozzarella, shredded",
    "mozzarella cheese", "parmesan", "feta", "cottage cheese",
    # veg / fruit / herbs
    "red capsicum (bell pepper)", "tomato, raw", "spinach, raw", "kale, raw",
    "broccoli, raw", "courgette (zucchini), raw", "mushroom, raw",
    "cauliflower, raw", "cabbage, raw", "butternut squash, raw",
    "sweet potato, boiled", "corn, canned, drained", "cucumber", "lettuce",
    "spring onion", "shallot", "lime", "orange", "banana", "apple", "avocado",
    "coriander, chopped", "basil, chopped", "dill", "chive", "mint",
    # cupboard, but ordinary
    "chickpeas, canned, drained", "black beans, canned, drained",
    "kidney beans, canned, drained", "lentils, cooked", "flour tortilla, 20cm",
    "wholewheat pasta, dry", "almonds", "raisins", "dijon mustard",
    "worcestershire sauce", "mayonnaise", "peanut butter", "white wine vinegar", "red wine vinegar", "cornflour",
}


def tier(ingredient_name: str) -> str:
    key = resolve_name(ingredient_name)
    if key in STAPLE_CANONICAL:
        return STAPLE
    raw = ingredient_name.lower()
    if any(k in raw for k in STAPLE_KEYWORDS):
        return STAPLE
    if key in EVERYDAY_CANONICAL:
        return EVERYDAY
    return SPECIALTY


def specialty_ingredients(recipe: dict) -> set[str]:
    """Canonical names of the recipe's specialty ingredients."""
    return {resolve_name(i["name"]) for i in recipe.get("ingredients", [])
            if tier(i["name"]) == SPECIALTY}


def all_ingredient_keys(recipe: dict) -> set[str]:
    return {resolve_name(i["name"]) for i in recipe.get("ingredients", [])}


# --- scoring -----------------------------------------------------------
# Same units as plan_day._score (fractions of a daily target), so these
# trade directly against nutrition: one unshared specialty ingredient
# costs about as much as falling 12% short of the protein minimum.
UNSHARED_SPECIALTY_PENALTY = 0.12
SHARED_SPECIALTY_PENALTY = 0.03
INGREDIENTS_FREE = 8               # ingredient counts up to this are free
PER_EXTRA_INGREDIENT_PENALTY = 0.01
# more unshared specialty ingredients than this and the recipe is skipped
# outright (as long as the slot has any other candidate left)
MAX_UNSHARED_SPECIALTY = 3


def unshared_specialties(recipe: dict, others: list[dict]) -> set[str]:
    """Specialty ingredients of `recipe` that no recipe in `others` uses."""
    used_elsewhere = set().union(*(all_ingredient_keys(o) for o in others)) if others else set()
    return specialty_ingredients(recipe) - used_elsewhere


def penalty(recipe: dict, others: list[dict]) -> float:
    """Simplicity penalty for adding `recipe` to a plan that already has
    `others` (the week's other selected recipes)."""
    spec = specialty_ingredients(recipe)
    unshared = unshared_specialties(recipe, others)
    extra = max(0, len(recipe.get("ingredients", [])) - INGREDIENTS_FREE)
    return (UNSHARED_SPECIALTY_PENALTY * len(unshared)
            + SHARED_SPECIALTY_PENALTY * (len(spec) - len(unshared))
            + PER_EXTRA_INGREDIENT_PENALTY * extra)
