"""
Ingredient nutrition table, approximate USDA/CoFID-style values PER 100g
(or per stated unit where a whole-item value is more meaningful).

HONESTY NOTE: these are reference approximations from general food-
composition knowledge, not pulled from a live database — this container's
network egress is locked to package registries (pypi/npm/github/etc.),
not general nutrition APIs, so nothing here was verified against USDA
FoodData Central or UK CoFID at build time. Treat every value as "close
enough to guide a swap direction," not exact. Real recipes should still
lean on their own published nutrition panel as the baseline (see
models.Recipe.published_macros_per_serving) — this table is used for the
DELTA of a substitution, and to fill in only the individual fields a
publisher left out of its panel (engine._baseline_with_estimates).

Values: (calories, protein_g, carbs_g, fat_g, fibre_g) per 100g.
"""
import functools
import re

NUTRITION_PER_100G = {
    # --- proteins: meat & fish ---
    "chicken breast, raw":            (165, 31.0, 0.0, 3.6, 0.0),
    "chicken thigh, skinless, raw":   (150, 19.0, 0.0, 8.0, 0.0),
    "beef mince, 20% fat, raw":       (254, 17.2, 0.0, 20.0, 0.0),
    "beef mince, 5% fat, raw":        (137, 21.6, 0.0, 5.0, 0.0),
    "turkey mince, raw":              (149, 20.0, 0.0, 7.0, 0.0),
    "pork mince, raw":                (200, 18.0, 0.0, 14.0, 0.0),
    "pancetta":                       (350, 22.0, 0.0, 29.0, 0.0),
    "bacon, streaky, raw":            (350, 20.0, 0.5, 29.0, 0.0),
    "bacon, lean back, raw":          (215, 24.0, 0.5, 13.0, 0.0),
    "turkey bacon":                   (150, 17.0, 2.0, 8.0, 0.0),
    "salmon, raw":                    (208, 20.4, 0.0, 13.4, 0.0),
    "tuna, canned in water, drained": (116, 26.0, 0.0, 0.8, 0.0),
    "cod, raw":                       (82,  18.0, 0.0, 0.7, 0.0),
    "prawns, raw":                    (85,  20.0, 0.0, 0.5, 0.0),
    "eggs":                           (155, 13.0, 1.1, 11.0, 0.0),

    # --- dairy ---
    "whole milk":                     (61,  3.2, 4.8, 3.3, 0.0),
    "semi-skimmed milk":              (46,  3.4, 4.7, 1.7, 0.0),
    "greek yoghurt, full fat":        (97,  9.0, 4.0, 5.0, 0.0),
    "greek yoghurt, low fat":         (57,  10.0, 3.6, 0.5, 0.0),
    "natural yoghurt":                (61,  4.8, 6.0, 1.5, 0.0),
    "double cream":                   (449, 1.7, 2.7, 48.0, 0.0),
    "single cream":                   (198, 2.7, 4.3, 19.0, 0.0),
    "sour cream":                     (198, 2.4, 4.6, 19.0, 0.0),
    "cheddar-style cheese, shredded": (403, 25.0, 1.3, 33.0, 0.0),
    "reduced-fat cheddar, shredded":  (280, 32.0, 2.0, 16.0, 0.0),
    "mozzarella, shredded":           (280, 22.0, 2.2, 21.0, 0.0),
    "feta":                           (264, 14.0, 4.1, 21.0, 0.0),
    "cottage cheese":                 (98,  11.0, 3.4, 4.3, 0.0),
    "butter":                         (717, 0.9, 0.1, 81.0, 0.0),
    "mayonnaise":                     (680, 1.0, 0.6, 75.0, 0.0),
    "light mayonnaise":               (290, 1.0, 6.0, 29.0, 0.0),

    # --- grains, starches ---
    "white rice, cooked":             (130, 2.7, 28.0, 0.3, 0.4),
    "brown rice, cooked":             (123, 2.7, 26.0, 1.0, 1.8),
    "white pasta, cooked":            (131, 5.0, 25.0, 1.1, 1.8),
    "wholewheat pasta, cooked":       (124, 5.3, 25.0, 1.1, 3.9),
    # recipes list pasta by DRY weight ("500g spaghetti") — ~2.4x the
    # cooked-weight figures, so these need their own rows
    "white pasta, dry":               (359, 12.5, 72.0, 1.5, 3.0),
    "wholewheat pasta, dry":          (348, 13.0, 68.0, 2.5, 8.0),
    "white potato, boiled":           (87,  1.9, 20.0, 0.1, 1.8),
    "potato, roasted":                (149, 2.5, 26.0, 4.3, 2.1),
    "sweet potato, boiled":           (86,  1.6, 20.0, 0.1, 3.0),
    "oats, dry":                      (379, 13.5, 66.0, 6.9, 10.1),
    "white bread":                    (265, 9.0, 49.0, 3.2, 2.7),
    "wholemeal bread":                (215, 9.2, 41.0, 2.5, 6.9),
    "quinoa, cooked":                 (120, 4.4, 21.0, 1.9, 2.8),
    "couscous, cooked":               (112, 3.8, 23.0, 0.2, 1.4),

    # --- legumes ---
    "refried beans, canned":          (90,  5.0, 15.0, 1.0, 5.0),
    "black beans, canned, drained":   (110, 7.5, 18.0, 0.5, 7.5),
    "kidney beans, canned, drained":  (100, 6.9, 17.9, 0.4, 6.4),
    "chickpeas, canned, drained":     (139, 7.3, 22.5, 2.6, 6.0),
    "lentils, cooked":                (116, 9.0, 20.0, 0.4, 7.9),
    "edamame, cooked":                (121, 11.9, 8.9, 5.2, 5.2),

    # --- vegetables ---
    "onion":                          (40,  1.1, 9.0, 0.1, 1.7),
    "garlic":                         (149, 6.4, 33.0, 0.5, 2.1),
    "red capsicum (bell pepper)":     (31,  1.0, 6.0, 0.3, 2.1),
    "spinach, raw":                   (23,  2.9, 3.6, 0.4, 2.2),
    "kale, raw":                      (49,  4.3, 8.8, 0.9, 3.6),
    "broccoli, raw":                  (34,  2.8, 7.0, 0.4, 2.6),
    "carrot, raw":                    (41,  0.9, 10.0, 0.2, 2.8),
    "courgette (zucchini), raw":      (17,  1.2, 3.1, 0.3, 1.0),
    "mushroom, raw":                  (22,  3.1, 3.3, 0.3, 1.0),
    "butternut squash, raw":          (45,  1.0, 12.0, 0.1, 2.0),
    "tomato, raw":                    (18,  0.9, 3.9, 0.2, 1.2),
    "tinned chopped tomatoes":        (32,  1.6, 5.3, 0.3, 1.5),
    "corn, canned, drained":          (86,  3.2, 19.0, 1.2, 2.7),
    "peas, frozen":                   (81,  5.4, 14.0, 0.4, 5.1),
    "jalapeno, sliced":               (29,  0.9, 6.5, 0.4, 2.8),
    "cauliflower, raw":               (25,  1.9, 5.0, 0.3, 2.0),
    "cabbage, raw":                   (25,  1.3, 5.8, 0.1, 2.5),

    # --- fruit ---
    "banana":                         (89,  1.1, 23.0, 0.3, 2.6),
    "apple":                          (52,  0.3, 14.0, 0.2, 2.4),
    "avocado":                        (160, 2.0, 8.5, 15.0, 6.7),

    # --- fats, nuts, condiments ---
    "olive oil":                      (884, 0.0, 0.0, 100.0, 0.0),
    "vegetable oil":                  (884, 0.0, 0.0, 100.0, 0.0),
    "coconut milk, full fat, canned": (230, 2.3, 5.5, 24.0, 0.0),
    "coconut milk, light, canned":    (95,  1.0, 3.0, 9.0, 0.0),
    "peanut butter":                  (588, 25.0, 20.0, 50.0, 6.0),
    "almonds":                        (579, 21.0, 22.0, 50.0, 12.5),
    "cashews":                        (553, 18.0, 30.0, 44.0, 3.3),
    "coriander, chopped":             (23,  2.1, 3.7, 0.5, 2.8),
    "basil, chopped":                 (23,  3.2, 2.6, 0.6, 1.6),
    "soy sauce":                      (53,  8.1, 4.9, 0.6, 0.8),
    "tomato puree":                   (82,  4.3, 19.0, 0.5, 4.0),
    "honey":                          (304, 0.3, 82.0, 0.0, 0.2),
    "sugar, white":                   (387, 0.0, 100.0, 0.0, 0.0),
}

NUTRITION_PER_EACH = {
    "flour tortilla, 20cm":       (140, 4.0, 24.0, 3.0, 1.5),
    "whole wheat tortilla, 20cm": (130, 4.5, 22.0, 3.0, 4.0),
}

# Maps common ways an ingredient shows up in scraped/pasted recipe text to
# the canonical key above. text_parser.py produces names straight off the
# page ("tortillas", "garlic cloves") which won't match the table's exact
# keys without this — extend it whenever a new recipe's parsed names miss.
ALIASES = {
    "tortillas": "flour tortilla, 20cm",
    "tortilla": "flour tortilla, 20cm",
    "garlic cloves": "garlic",
    "garlic clove": "garlic",
    "red capsicum/bell pepper": "red capsicum (bell pepper)",
    "capsicum": "red capsicum (bell pepper)",
    "bell pepper": "red capsicum (bell pepper)",
    "cheese": "cheddar-style cheese, shredded",
    "canned corn": "corn, canned, drained",
    "corn": "corn, canned, drained",
    "coriander/cilantro": "coriander, chopped",
    "cilantro": "coriander, chopped",
    "chicken breast": "chicken breast, raw",
    "chicken thigh": "chicken thigh, skinless, raw",
    "refried beans": "refried beans, canned",
    "black beans": "black beans, canned, drained",
    "kidney beans": "kidney beans, canned, drained",
    "white rice": "white rice, cooked",
    "brown rice": "brown rice, cooked",
    "rice": "white rice, cooked",
    "pasta": "white pasta, cooked",
    "mince": "beef mince, 20% fat, raw",
    "beef mince": "beef mince, 20% fat, raw",
    "greek yoghurt": "greek yoghurt, full fat",
    "yoghurt": "natural yoghurt",
    "plain yoghurt": "natural yoghurt",
    # seen in fetched recipes (simplicity.py tiering exposed these)
    "lemon zest": "lemon",
    "granny smith apple": "apple",
    "butternut pumpkin": "butternut squash, raw",
    "block of cheese": "cheddar-style cheese, shredded",
    "dry red wine": "red wine",
    "vegetable or chicken": "chicken stock",   # "...chicken (stock / broth)"
    "chicken thigh fillets": "chicken thigh, skinless, raw",
    "chicken thigh fillet": "chicken thigh, skinless, raw",
    "plain greek yoghurt": "greek yoghurt, full fat",
    "cream": "double cream",
    "milk": "whole milk",
    "potato": "white potato, boiled",
    "potatoes": "white potato, boiled",
    # bare vegetable/staple names as they appear once resolve_name() has
    # stripped size/prep words ("large onion", "kale leaves", "carrots")
    "kale": "kale, raw",
    "spinach": "spinach, raw",
    "baby spinach": "spinach, raw",
    "broccoli": "broccoli, raw",
    "carrot": "carrot, raw",
    "courgette": "courgette (zucchini), raw",
    "zucchini": "courgette (zucchini), raw",
    "mushroom": "mushroom, raw",
    "butternut squash": "butternut squash, raw",
    "pumpkin": "butternut squash, raw",
    "tomato": "tomato, raw",
    "cherry tomato": "tomato, raw",
    "grape tomato": "tomato, raw",
    "canned tomatoes": "tinned chopped tomatoes",
    "crushed tomatoes": "tinned chopped tomatoes",
    "crushed tomato": "tinned chopped tomatoes",
    "chopped tomatoes": "tinned chopped tomatoes",
    "tomato paste": "tomato puree",
    "cauliflower": "cauliflower, raw",
    "cabbage": "cabbage, raw",
    "jalapeno": "jalapeno, sliced",
    "peas": "peas, frozen",
    "brown onion": "onion",
    "red onion": "onion",
    "white onion": "onion",
    "yellow onion": "onion",
    "sweet potato": "sweet potato, boiled",
    "oats": "oats, dry",
    "rolled oats": "oats, dry",
    "quinoa": "quinoa, cooked",
    "couscous": "couscous, cooked",
    "lentils": "lentils, cooked",
    "chickpeas": "chickpeas, canned, drained",
    "edamame": "edamame, cooked",
    "spaghetti": "white pasta, dry",
    "linguine": "white pasta, dry",
    "penne": "white pasta, dry",
    "fettuccine": "white pasta, dry",
    "almond": "almonds",
    "cashew": "cashews",
    "coriander": "coriander, chopped",
    "basil": "basil, chopped",
    "egg": "eggs",
    "egg white": "eggs",
    "cheddar": "cheddar-style cheese, shredded",
    "cheddar cheese": "cheddar-style cheese, shredded",
    "mozzarella": "mozzarella, shredded",
    "unsalted butter": "butter",
    "salted butter": "butter",
    "cheese slice": "cheddar-style cheese, shredded",
    "slices cheese": "cheddar-style cheese, shredded",
    "chicken thighs": "chicken thigh, skinless, raw",
    "chicken breasts": "chicken breast, raw",
    "ground beef": "beef mince, 20% fat, raw",
    "ground pork": "pork mince, raw",
    "pork mince": "pork mince, raw",
    "turkey mince": "turkey mince, raw",
    "ground turkey": "turkey mince, raw",
    "prawn": "prawns, raw",
    "shrimp": "prawns, raw",
    "salmon": "salmon, raw",
    "cod": "cod, raw",
    "sugar": "sugar, white",
    "white sugar": "sugar, white",
    "caster sugar": "sugar, white",
    "extra virgin olive oil": "olive oil",
    "flaked almonds": "almonds",
    "sliced almonds": "almonds",
    # plant sources with no macro row (only matter for weekly diversity) —
    # see KNOWN_WITHOUT_NUTRITION below
    "lemon juice": "lemon",
    "lime juice": "lime",
    "orange juice": "orange",
    "juice from orange": "orange",
    "juice from lemon": "lemon",
    "juice from lime": "lime",
    "chilli": "chilli",
    "chili": "chilli",
    "red chilli": "chilli",
    "chilli flakes": "chilli",
    "red chilli flakes": "chilli",
    "chili flakes": "chilli",
    "red pepper flakes": "chilli",
    "green chile": "chilli",
    "chopped green chile": "chilli",
    "parsley": "parsley",
    "flat leaf parsley": "parsley",
    "scallion": "spring onion",
    "green onion": "spring onion",
    "shallot": "shallot",
    "ginger": "ginger",
}

# Canonical plant names the diversity tracker recognises but that have no
# row in the macro tables (herbs, citrus, alliums used in small amounts).
# resolve_name() treats these as "known", same as a table key.
KNOWN_WITHOUT_NUTRITION = {
    "lemon", "lime", "orange", "chilli", "parsley", "oregano", "thyme",
    "sage", "rosemary", "mint", "dill", "chives", "spring onion", "shallot",
    "ginger", "celery", "cucumber", "lettuce", "capers", "olives", "rocket", "leek", "eggplant",
    "green beans", "asparagus", "beetroot", "pineapple", "mango",
    "strawberries", "blueberries", "raspberries", "walnuts", "pecans",
    "peanuts", "pine nuts", "sesame seeds", "chia seeds", "sunflower seeds",
    "pumpkin seeds", "flaxseed", "raisins", "dates",
}

# Words that describe size, prep, packing or grade rather than WHAT the
# ingredient is. resolve_name() drops them when the raw name isn't
# already a known key — "large garlic cloves", "tightly packed cups kale
# leaves", "finely chopped parsley" all miss the table verbatim.
_DESCRIPTOR_WORDS = {
    "large", "small", "medium", "big", "extra", "heaped", "level", "rounded",
    "tightly", "loosely", "lightly", "packed", "firmly",
    "fresh", "freshly", "dried", "ground", "frozen", "raw", "ripe", "whole",
    "finely", "roughly", "coarsely", "thinly", "chopped", "diced", "sliced",
    "minced", "grated", "shredded", "crushed", "peeled", "trimmed",
    "boneless", "skinless", "skin-on", "bone-in", "lean",
    "cup", "cups", "can", "cans", "tin", "tins", "jar", "bunch", "handful",
    "pinch", "pinches", "sprig", "sprigs", "stalk", "stalks", "head", "heads",
    "rib", "ribs", "stick", "sticks", "sheet", "sheets", "slice", "slices",
    "clove", "cloves", "leaves", "leaf", "florets", "floret",
    "each", "about", "approx", "plus", "optional", "cooked", "uncooked",
    "store-bought", "homemade", "good", "quality", "organic", "baby",
    "plain", "all", "purpose", "virgin",
}


def _known(key: str) -> bool:
    return (key in ALIASES or key in NUTRITION_PER_100G
            or key in NUTRITION_PER_EACH or key in KNOWN_WITHOUT_NUTRITION)


def _canonical(key: str) -> str:
    return ALIASES.get(key, key)


def _singular(key: str) -> str:
    if key.endswith("oes"):
        return key[:-2]
    if key.endswith("ies"):
        return key[:-3] + "y"
    if key.endswith("s") and not key.endswith("ss"):
        return key[:-1]
    return key


@functools.lru_cache(maxsize=None)   # pure; the planner calls it ~100k times per plan
def resolve_name(name: str) -> str:
    """Canonicalise a parsed/free-text ingredient name for table lookup.

    Tries the name verbatim first, then progressively normalised forms —
    first option of "a or b" / "a / b", descriptor words dropped, last word
    singularised — and returns the first that's a known key. An unknown
    name comes back in the same normalised form (first option, descriptors
    dropped, singular), so "dried bay leaves" and "bay leaves" still net
    together on the shopping list — which displays the recipe's own wording,
    not this key."""
    # a canonical key itself can contain brackets ("red capsicum (bell
    # pepper)"), so check the plain lowercased name before stripping them
    plain = re.sub(r"\s+", " ", name.lower()).strip()
    if _known(plain):
        return _canonical(plain)
    key = re.sub(r"[()]", " ", name.lower())
    key = re.sub(r"\s+", " ", key).strip(" -–,.")
    # US spelling — table and aliases use "yoghurt"
    key = re.sub(r"\byogurt\b", "yoghurt", key)
    # "bone in" / "skin on" -> the hyphenated descriptor words
    key = re.sub(r"\b(bone|skin) (in|on)\b", r"\1-\2", key)
    if _known(key):
        return _canonical(key)

    options = []
    for part in re.split(r"\s+or\s+|\s*/\s*", key):
        part = part.strip(" -–,.")
        if part:
            options.append(part)

    for opt in options:
        stripped = " ".join(w for w in opt.split() if w not in _DESCRIPTOR_WORDS)
        for cand in (opt, stripped, _singular(opt), _singular(stripped)):
            if cand and _known(cand):
                return _canonical(cand)
    if options:
        stripped = " ".join(w for w in options[0].split() if w not in _DESCRIPTOR_WORDS)
        if stripped:
            return _singular(stripped)
    return key

UNIT_TO_GRAMS = {
    "g": 1.0,
    "kg": 1000.0,
    "oz": 28.35,
    "lb": 453.6,
    "ml": 1.0,       # water-density approximation, fine for this table
    "l": 1000.0,
    "tsp": 5.0,
    "tbsp": 15.0,
    "cup": 240.0,
}

# UNIT_TO_GRAMS treats a cup as 240g (water). Fine for milk/stock, badly
# wrong for anything dry or leafy — 2.5 cups shredded cheese is ~280g, not
# 600g, and that error flowed straight into substitution deltas. Per-cup
# weights for the ingredients where it matters; tbsp/tsp scale from these.
GRAMS_PER_CUP = {
    "cheddar-style cheese, shredded": 113.0,
    "reduced-fat cheddar, shredded": 113.0,
    "mozzarella, shredded": 113.0,
    "oats, dry": 90.0,
    "white rice, cooked": 185.0,
    "brown rice, cooked": 195.0,
    "quinoa, cooked": 185.0,
    "couscous, cooked": 160.0,
    "white pasta, cooked": 140.0,
    "wholewheat pasta, cooked": 140.0,
    "spinach, raw": 30.0,
    "kale, raw": 30.0,
    "broccoli, raw": 90.0,
    "cauliflower, raw": 107.0,
    "cabbage, raw": 90.0,
    "mushroom, raw": 70.0,
    "carrot, raw": 128.0,
    "peas, frozen": 145.0,
    "corn, canned, drained": 165.0,
    "coriander, chopped": 16.0,
    "basil, chopped": 24.0,
    "almonds": 140.0,
    "cashews": 130.0,
    "sugar, white": 200.0,
    "honey": 340.0,
    "olive oil": 216.0,
    "vegetable oil": 218.0,
    "butter": 227.0,
    "feta": 150.0,
    "greek yoghurt, full fat": 245.0,
    "greek yoghurt, low fat": 245.0,
    "natural yoghurt": 245.0,
}
_SPOON_FRACTION_OF_CUP = {"cup": 1.0, "tbsp": 1 / 16, "tsp": 1 / 48}

# Rough edible weight of one "each" item, so a line like "1 onion" or
# "4 garlic cloves" can be costed against the per-100g table instead of
# silently contributing nothing. Only used for estimates (macros_for), never
# for merging shopping-list lines — "each" vs "g" is still deliberately not converted
# there.
GRAMS_PER_EACH = {
    "onion": 150.0,
    "garlic": 5.0,
    "red capsicum (bell pepper)": 160.0,
    "carrot, raw": 70.0,
    "tomato, raw": 120.0,
    "avocado": 150.0,
    "banana": 120.0,
    "apple": 180.0,
    "eggs": 50.0,
    "jalapeno, sliced": 15.0,
    "courgette (zucchini), raw": 200.0,
    "sweet potato, boiled": 250.0,
    "white potato, boiled": 200.0,
    "cheddar-style cheese, shredded": 20.0,   # one slice
}

# per-item weight by the recipe's own (singularised) wording, checked before
# GRAMS_PER_EACH — for small varieties that resolve to a bigger parent item
_EACH_BY_VARIETY = {
    "cherry tomato": 15.0,
    "grape tomato": 10.0,
    "baby carrot": 10.0,
    "small onion": 80.0,
    "red onion": 150.0,
    "shallot": 30.0,
    "spring onion": 15.0,
    "small egg": 45.0,
    "large egg": 60.0,
}


def macros_for(name: str, amount: float, unit: str):
    """Return a Macros object for amount+unit of the given ingredient name,
    or None if the ingredient isn't in the table."""
    from .models import Macros

    raw_name, name = name, resolve_name(name)

    if unit == "each":
        row = NUTRITION_PER_EACH.get(name)
        if row is not None:
            cal, p, c, f, fib = row
            return Macros(cal * amount, p * amount, c * amount, f * amount, fib * amount)
        # a variety can share its parent's nutrition row but not its size —
        # "cherry tomatoes" resolve to "tomato, raw", but 8 of them aren't 960g
        each_g = _EACH_BY_VARIETY.get(_singular(raw_name.strip().lower()), GRAMS_PER_EACH.get(name))
        if each_g is None:
            return None
        grams = amount * each_g
    elif unit in _SPOON_FRACTION_OF_CUP and name in GRAMS_PER_CUP:
        grams = amount * _SPOON_FRACTION_OF_CUP[unit] * GRAMS_PER_CUP[name]
    elif unit in UNIT_TO_GRAMS:
        grams = amount * UNIT_TO_GRAMS[unit]
    else:
        # unknown unit — previously defaulted to 1g per unit, which made
        # "2 kg pork" cost as 2g; better to say "can't cost this"
        return None

    row = NUTRITION_PER_100G.get(name)
    if row is None:
        return None
    factor = grams / 100.0
    cal, p, c, f, fib = row
    return Macros(cal * factor, p * factor, c * factor, f * factor, fib * factor)


def known_ingredients() -> list[str]:
    return sorted(list(NUTRITION_PER_100G.keys()) + list(NUTRITION_PER_EACH.keys()))
