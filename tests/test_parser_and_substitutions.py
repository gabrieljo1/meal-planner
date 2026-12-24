from pathlib import Path

from mealplanner.engine import apply_substitutions
from mealplanner.models import Ingredient, Macros, Recipe
from mealplanner.text_parser import parse_recipe_text

FIXTURE = Path(__file__).parent / "fixtures" / "pasted_recipe_page.txt"


def _parsed():
    return parse_recipe_text(FIXTURE.read_text(encoding="utf-8"))


def test_parser_reads_title_servings_and_nutrition():
    r = _parsed()
    assert r.title == "Weeknight Chicken and Bean Chilli"
    assert r.servings == 6
    assert r.published_macros_per_serving == Macros(520, 45, 55, 11, 9)


def test_parser_handles_dual_units_and_pack_multipliers():
    by_name = {i.name: i for i in _parsed().ingredients}
    chicken = by_name["chicken breast"]
    assert (chicken.amount, chicken.unit) == (700, "g")      # "700g / 1.5 lb" keeps the first unit
    beans = next(i for i in by_name.values() if "kidney beans" in i.name)
    assert (beans.amount, beans.unit) == (800, "g")          # "2 x 400g" -> 800 g
    rice = by_name["white rice"]
    assert (rice.amount, rice.unit) == (2.5, "cup")          # "2 1/2 cups"


def test_parser_reads_method_steps_without_markdown():
    steps = _parsed().method_steps
    assert len(steps) == 4
    assert steps[0].startswith("Soften")
    assert "**" not in "".join(steps)


def test_substitutions_raise_fibre_and_skip_flavour_critical():
    recipe = Recipe(
        title="Test burrito", source="", servings=5,
        ingredients=[
            Ingredient("flour tortilla, 20cm", 5, "each"),
            Ingredient("white rice, cooked", 460, "g"),
            Ingredient("cheddar-style cheese, shredded", 150, "g", flavour_critical=True),
        ],
        published_macros_per_serving=Macros(700, 49, 72, 23, 10),
    )
    report = apply_substitutions(recipe)
    swapped = {a["from"]: a["to"] for a in report["applied"]}
    assert swapped == {"flour tortilla, 20cm": "whole wheat tortilla, 20cm",
                       "white rice, cooked": "brown rice, cooked"}
    assert ("cheddar-style cheese, shredded", "flavour-critical — never auto-substituted") in report["skipped"]
    assert report["adjusted_per_serving"].fibre_g > report["baseline_per_serving"].fibre_g
