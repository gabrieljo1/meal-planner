"""
Which nutrition_db ingredients count toward the "25-30+ distinct plant
foods/week" gut-diversity target from the nutrition research session.
Meat, fish, dairy, eggs, and refined oils don't count — vegetables,
fruits, legumes, whole grains, nuts, seeds, and herbs do (per the
American Gut Project distinction discussed then: it's about distinct
plant SOURCES, not fibre grams).
"""
from .nutrition_db import KNOWN_WITHOUT_NUTRITION, resolve_name

PLANT_FOODS = {
    # grains / starches
    "brown rice, cooked", "white rice, cooked", "wholewheat pasta, cooked",
    "white pasta, cooked", "white pasta, dry", "wholewheat pasta, dry",
    "white potato, boiled", "potato, roasted",
    "sweet potato, boiled", "oats, dry", "white bread", "wholemeal bread",
    "quinoa, cooked", "couscous, cooked", "flour tortilla, 20cm",
    "whole wheat tortilla, 20cm",
    # legumes
    "refried beans, canned", "black beans, canned, drained",
    "kidney beans, canned, drained", "chickpeas, canned, drained",
    "lentils, cooked", "edamame, cooked",
    # vegetables
    "onion", "garlic", "red capsicum (bell pepper)", "spinach, raw",
    "kale, raw", "broccoli, raw", "carrot, raw", "courgette (zucchini), raw",
    "mushroom, raw", "butternut squash, raw", "tomato, raw",
    "tinned chopped tomatoes", "corn, canned, drained", "peas, frozen",
    "jalapeno, sliced", "cauliflower, raw", "cabbage, raw",
    # fruit
    "banana", "apple", "avocado",
    # nuts, seeds, herbs
    "peanut butter", "almonds", "cashews", "coriander, chopped",
    "basil, chopped",
} | KNOWN_WITHOUT_NUTRITION   # herbs, citrus, alliums etc. with no macro row

FERMENTED_FOODS = {
    "greek yoghurt, full fat", "greek yoghurt, low fat", "natural yoghurt",
    "kimchi", "sauerkraut", "kefir", "miso", "tempeh",
    "cottage cheese",  # not fermented in the live-culture sense, but close
                        # enough to flag — refine if this ever matters precisely
}


def is_plant_food(name: str) -> bool:
    return resolve_name(name) in PLANT_FOODS


def is_fermented(name: str) -> bool:
    return resolve_name(name) in FERMENTED_FOODS


def plant_foods_in_recipe(ingredient_names: list[str]) -> set[str]:
    return {resolve_name(n) for n in ingredient_names if is_plant_food(n)}
