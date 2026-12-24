"""
Fetches a recipe URL and extracts it via schema.org/Recipe JSON-LD —
the structured data block most recipe sites (RecipeTin Eats included)
embed for Google's recipe rich-snippets. This is the "give it a URL"
half of input parsing that text_parser.py deliberately doesn't do.

HONESTY NOTE, unavoidable: this container's outbound network is locked to
package registries only (see the system's network_configuration — pypi,
npm, github, etc.) — it cannot reach recipetineats.com or any other
recipe site. That means the code below has NEVER ACTUALLY RUN against a
real page. It's written correctly against the schema.org/Recipe spec and
the standard JSON-LD embedding pattern, and the parsing logic (once you
have the JSON) is straightforward — but "written correctly" and "tested"
are different claims, and only the first one is true here. Run it on
your own machine first and expect to fix something — that's normal for
untested code hitting real-world HTML, not a sign anything is deeply
wrong.

Requires: pip install requests beautifulsoup4
"""
import json
import re

from .models import Macros, Recipe


def fetch_recipe_from_url(url: str) -> Recipe:
    import requests
    from bs4 import BeautifulSoup

    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (meal-planner-engine/0.1)"}, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    recipe_json = None
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string)
        except (json.JSONDecodeError, TypeError):
            continue
        candidates = data if isinstance(data, list) else data.get("@graph", [data])
        for c in candidates:
            if isinstance(c, dict) and _is_recipe_type(c.get("@type")):
                recipe_json = c
                break
        if recipe_json:
            break

    if recipe_json is None:
        raise ValueError(
            f"No schema.org Recipe JSON-LD found on {url}. Some sites render "
            f"it via JS after load (requests won't see it), or use a "
            f"non-standard format — fall back to text_parser.py with pasted "
            f"page text in that case."
        )

    return _recipe_from_jsonld(recipe_json, source=url)


def _is_recipe_type(t) -> bool:
    if isinstance(t, list):
        return "Recipe" in t
    return t == "Recipe"


def _flatten_instructions(instructions, out: list[str]):
    """recipeInstructions can mix flat HowToStep entries with a
    HowToSection that nests its own steps under itemListElement (this is
    exactly what RecipeTin Eats' burrito page does for its "Assemble
    burritos:" group) — descend into those instead of dropping them."""
    for step in instructions:
        if not isinstance(step, dict):
            if step:
                out.append(str(step).strip())
            continue
        step_type = step.get("@type", "")
        if step_type == "HowToSection" or "itemListElement" in step:
            section_name = step.get("name", "")
            nested = step.get("itemListElement", [])
            start = len(out)
            _flatten_instructions(nested, out)
            # prefix the section name onto its first nested step so context
            # ("Assemble burritos:") isn't lost, matching how a human reads it
            if section_name and len(out) > start:
                out[start] = f"{section_name} {out[start]}"
        else:
            text = step.get("text", "")
            if text:
                out.append(text.strip())


def _parse_iso_duration_to_label(duration: str) -> str:
    # "PT15M" -> "15 min", "PT1H30M" -> "1h 30 min"
    if not duration:
        return ""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", duration)
    if not m:
        return duration
    h, mins = m.groups()
    parts = []
    if h:
        parts.append(f"{h}h")
    if mins:
        parts.append(f"{mins} min")
    return " ".join(parts)


def _recipe_from_jsonld(data: dict, source: str) -> Recipe:
    title = data.get("name", "Untitled recipe")

    yield_val = data.get("recipeYield", 4)
    if isinstance(yield_val, list):
        yield_val = yield_val[0]
    servings_match = re.search(r"\d+", str(yield_val))
    servings = int(servings_match.group()) if servings_match else 4

    ingredients = []
    for raw in data.get("recipeIngredient", []):
        ing = _parse_jsonld_ingredient_line(raw)
        if ing:
            ingredients.append(ing)

    method_steps = []
    instructions = data.get("recipeInstructions", [])
    _flatten_instructions(instructions, method_steps)

    macros = None
    nutrition = data.get("nutrition")
    if isinstance(nutrition, dict):
        # Publishers often omit fields entirely (RecipeTin Eats' fajitas
        # publishes ONLY calories; carnitas has no fiberContent). Record
        # which ones were absent rather than letting them read as a real
        # 0g — engine.py fills those from an ingredient-based estimate.
        fields = {
            "calories": "calories",
            "protein_g": "proteinContent",
            "carbs_g": "carbohydrateContent",
            "fat_g": "fatContent",
            "fibre_g": "fiberContent",
        }
        values, missing = {}, []
        for attr, key in fields.items():
            m = re.search(r"[\d.]+", str(nutrition.get(key, "")))
            if m:
                values[attr] = float(m.group())
            else:
                values[attr] = 0.0
                missing.append(attr)
        macros = Macros(**values)
        macros.missing_fields = missing

    recipe = Recipe(
        title=title,
        source=source,
        servings=servings,
        ingredients=ingredients,
        method_steps=method_steps,
        published_macros_per_serving=macros,
    )
    recipe.prep_time = _parse_iso_duration_to_label(data.get("prepTime", ""))
    recipe.cook_time = _parse_iso_duration_to_label(data.get("cookTime", ""))
    return recipe


# reuse the same line-parsing logic as the text parser — JSON-LD
# ingredient lines look like "600g chicken breast, sliced in half",
# same shape as what text_parser.py already handles
from .text_parser import _parse_one_ingredient_line as _parse_jsonld_ingredient_line  # noqa: E402


def main():
    import sys
    if len(sys.argv) != 2:
        print("Usage: python -m mealplanner fetch <recipe url>")
        sys.exit(1)
    r = fetch_recipe_from_url(sys.argv[1])
    print(f"{r.title} — {r.servings} servings, {len(r.ingredients)} ingredients, "
          f"{len(r.method_steps)} steps")


if __name__ == "__main__":
    main()
