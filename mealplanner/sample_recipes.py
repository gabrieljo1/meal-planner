"""
A small offline recipe pool, so the planner (CLI --sample, or the GUI's
sample mode) can run without fetching anything from the web.

These recipes were written for this repo: plain, generic batch-cooking
dishes, not copied from any website. Their macros are not published
figures. They are estimated from this project's own ingredient table
(nutrition_db.macros_for), so every macro field is flagged as estimated,
and ingredients the table doesn't know (stock, lemon, herbs) count as zero.
"""
from .nutrition_db import macros_for

SOURCE = "sample recipe written for this repo (macros estimated from nutrition_db)"

# slot -> [(title, servings, [(ingredient, amount, unit), ...], method)]
_RECIPES = {
    "breakfast": [
        ("Banana overnight oats", 4, [
            ("oats, dry", 200, "g"), ("greek yoghurt, low fat", 500, "g"),
            ("semi-skimmed milk", 400, "ml"), ("banana", 2, "each"), ("almonds", 40, "g"),
        ], "Mix oats, yoghurt and milk in four jars. Top with sliced banana and chopped almonds. Chill overnight."),
        ("Spinach and pepper egg muffins", 4, [
            ("eggs", 8, "each"), ("spinach, raw", 100, "g"),
            ("red capsicum (bell pepper)", 150, "g"), ("cheddar-style cheese, shredded", 60, "g"),
            ("wholemeal bread", 160, "g"),
        ], "Whisk the eggs, stir in chopped spinach, pepper and cheese. Bake in a muffin tin at 180C for 20 minutes. Serve with toast."),
        ("Peanut butter apple porridge", 4, [
            ("oats, dry", 200, "g"), ("semi-skimmed milk", 800, "ml"),
            ("peanut butter", 60, "g"), ("apple", 2, "each"),
        ], "Simmer oats in milk for 5 minutes. Stir in peanut butter and top with grated apple."),
        ("Cottage cheese and tomato toast", 4, [
            ("wholemeal bread", 320, "g"), ("cottage cheese", 600, "g"), ("tomato, raw", 300, "g"),
        ], "Toast the bread, spread with cottage cheese and top with sliced tomato and black pepper."),
        ("Black bean breakfast wraps", 4, [
            ("whole wheat tortilla, 20cm", 4, "each"), ("eggs", 6, "each"),
            ("black beans, canned, drained", 240, "g"), ("red capsicum (bell pepper)", 100, "g"),
            ("cheddar-style cheese, shredded", 40, "g"),
        ], "Scramble the eggs with diced pepper and beans. Wrap in tortillas with the cheese. Wraps keep 3 days in the fridge."),
        ("Yoghurt, oat and berry pots", 4, [
            ("greek yoghurt, low fat", 600, "g"), ("oats, dry", 120, "g"),
            ("frozen mixed berries", 300, "g"), ("almonds", 40, "g"), ("honey", 2, "tbsp"),
        ], "Layer yoghurt, oats and thawed berries in four pots, top with almonds and honey. Keeps 3 days."),
    ],
    "lunch": [
        ("Chickpea and quinoa salad", 4, [
            ("quinoa, cooked", 600, "g"), ("chickpeas, canned, drained", 480, "g"),
            ("tomato, raw", 300, "g"), ("feta", 120, "g"), ("olive oil", 2, "tbsp"),
        ], "Toss everything together with a squeeze of lemon. Keeps 4 days in the fridge."),
        ("Chicken, broccoli and brown rice bowls", 4, [
            ("chicken breast, raw", 500, "g"), ("brown rice, cooked", 600, "g"),
            ("broccoli, raw", 400, "g"), ("soy sauce", 3, "tbsp"), ("garlic", 2, "each"),
        ], "Stir-fry sliced chicken with garlic, add broccoli and soy sauce, and split over the rice."),
        ("Tuna and bean wholewheat pasta", 4, [
            ("wholewheat pasta, dry", 320, "g"), ("tuna, canned in water, drained", 440, "g"),
            ("kidney beans, canned, drained", 240, "g"), ("tomato, raw", 200, "g"),
            ("spinach, raw", 100, "g"), ("olive oil", 2, "tbsp"),
        ], "Cook the pasta, then stir through tuna, beans, chopped tomato and spinach while warm."),
        ("Lentil and carrot soup", 4, [
            ("lentils, cooked", 800, "g"), ("carrot, raw", 300, "g"), ("onion", 2, "each"),
            ("tinned chopped tomatoes", 800, "g"), ("chicken stock", 1, "each"),
            ("wholemeal bread", 320, "g"),
        ], "Soften onion and carrot, add tomatoes, lentils and stock, simmer 20 minutes and blend. Serve with bread."),
        ("Turkey and black bean wraps", 4, [
            ("whole wheat tortilla, 20cm", 8, "each"), ("turkey mince, raw", 500, "g"),
            ("black beans, canned, drained", 240, "g"), ("red capsicum (bell pepper)", 150, "g"),
            ("natural yoghurt", 200, "g"),
        ], "Brown the mince with diced pepper, stir in beans, and wrap with a spoon of yoghurt."),
        ("Egg and potato salad", 4, [
            ("eggs", 8, "each"), ("white potato, boiled", 800, "g"), ("peas, frozen", 300, "g"),
            ("greek yoghurt, low fat", 200, "g"), ("spinach, raw", 100, "g"),
        ], "Boil potatoes and eggs, cool, and toss with peas, spinach and a yoghurt dressing."),
    ],
    "dinner": [
        ("Beef and bean chilli", 6, [
            ("beef mince, 5% fat, raw", 750, "g"), ("kidney beans, canned, drained", 480, "g"),
            ("tinned chopped tomatoes", 800, "g"), ("onion", 2, "each"),
            ("red capsicum (bell pepper)", 300, "g"), ("brown rice, cooked", 900, "g"),
        ], "Brown the mince with onion and pepper, add tomatoes and beans, simmer 30 minutes. Serve over rice."),
        ("Chicken and chickpea curry", 6, [
            ("chicken thigh, skinless, raw", 900, "g"), ("chickpeas, canned, drained", 480, "g"),
            ("tinned chopped tomatoes", 400, "g"), ("coconut milk, light, canned", 400, "ml"),
            ("spinach, raw", 200, "g"), ("onion", 2, "each"), ("brown rice, cooked", 900, "g"),
        ], "Fry onion and curry spices, add chicken, tomatoes, coconut milk and chickpeas, simmer 25 minutes, wilt in spinach."),
        ("Turkey and mushroom bolognese", 6, [
            ("turkey mince, raw", 750, "g"), ("tinned chopped tomatoes", 800, "g"),
            ("carrot, raw", 200, "g"), ("mushroom, raw", 250, "g"), ("onion", 2, "each"),
            ("wholewheat pasta, dry", 480, "g"),
        ], "Brown the mince with onion, carrot and mushrooms, add tomatoes, simmer 30 minutes. Serve with pasta."),
        ("Lentil and beef cottage pie", 6, [
            ("lentils, cooked", 800, "g"), ("beef mince, 5% fat, raw", 400, "g"),
            ("carrot, raw", 300, "g"), ("peas, frozen", 300, "g"),
            ("white potato, boiled", 1200, "g"), ("cheddar-style cheese, shredded", 80, "g"),
        ], "Cook mince, lentils, carrot and peas into a thick filling, top with mash and cheese, bake 25 minutes."),
        ("Chicken, sweet potato and kale stew", 6, [
            ("chicken breast, raw", 900, "g"), ("sweet potato, boiled", 900, "g"),
            ("kale, raw", 200, "g"), ("chickpeas, canned, drained", 480, "g"),
            ("tinned chopped tomatoes", 800, "g"),
        ], "Simmer diced chicken and sweet potato in the tomatoes for 30 minutes, add chickpeas and kale for the last 5."),
        ("Salmon, broccoli and potato bake", 6, [
            ("salmon, raw", 750, "g"), ("broccoli, raw", 600, "g"),
            ("white potato, boiled", 1200, "g"), ("olive oil", 2, "tbsp"),
        ], "Roast potato chunks for 20 minutes, add broccoli and salmon fillets, and roast 15 minutes more."),
    ],
}

SLOTS = tuple(_RECIPES)


def _doc(slot: str, n: int, title: str, servings: int, ingredients: list, method: str) -> dict:
    total = {"calories": 0.0, "protein": 0.0, "fibre": 0.0, "fat": 0.0, "carbs": 0.0}
    for name, amount, unit in ingredients:
        m = macros_for(name, amount, unit)
        if m is None:   # not in the table: counts as zero, like any estimate here
            continue
        total["calories"] += m.calories
        total["protein"] += m.protein_g
        total["fibre"] += m.fibre_g
        total["fat"] += m.fat_g
        total["carbs"] += m.carbs_g
    per = {k: round(v / servings, 0 if k == "calories" else 1) for k, v in total.items()}
    return {
        "_id": f"sample-{slot}-{n}",
        "title": title,
        "source": SOURCE,
        "tags": ["sample"],
        "servings": servings,
        "batchSuitable": True,
        "ingredients": [{"name": i, "amount": str(a), "unit": u} for i, a, u in ingredients],
        "method": method,
        "macros": per,
        "macrosEstimated": ["calories", "protein", "fibre", "fat", "carbs"],
    }


def sample_pools() -> dict[str, list[dict]]:
    """{slot: [recipe-log docs]} for breakfast, lunch and dinner. Fresh
    dicts on every call, so callers can't change each other's copies."""
    return {slot: [_doc(slot, n, *r) for n, r in enumerate(recipes, 1)]
            for slot, recipes in _RECIPES.items()}
