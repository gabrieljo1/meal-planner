"""
Recipes from my second brain: the .json files insta-brain saves next to each
recipe note in the vault's Recipes/ folder. They are read where they are and
never copied into this repo.

The files hold text taken from strangers' videos, so they are untrusted:
sizes are capped, every value is checked, and characters that Streamlit would
render as Markdown (a link, or an image loaded from the web) are removed.
A recipe with a gap is left out and listed with what's missing, never guessed.
"""
import json
import os
import re
import unicodedata
from pathlib import Path

from .diet_tracker import served_titles
from .engine import apply_substitutions
from .fork_and_shop import propose_fork_variants
from .gui_logic import SLOTS, load_saved_pools
from .models import Ingredient, Macros, Recipe
from .nutrition_db import UNIT_TO_GRAMS
from .recipe_log_bridge import to_recipe_log_dict
from .sample_recipes import sample_pools

MIN_PER_MEAL = 3
MAX_FILE_BYTES = 200_000
MAX_TEXT_CHARS = 200
MAX_LIST_ITEMS = 100
MAX_SERVINGS = 100
MAX_AMOUNT = 100_000

UNITS = {*UNIT_TO_GRAMS, "each"}
# file key -> models.Macros field
MACROS = {"calories": "calories", "protein": "protein_g", "carbs": "carbs_g", "fat": "fat_g", "fibre": "fibre_g"}
# These need no amount: they add nothing to the macros, and nobody shops for a pinch.
SEASONING = re.compile(r"(?:(?:sea|table|kosher|flaky|fine|black|white|ground|freshly|cracked|and|to|taste) ?)*")
WATER = re.compile(r"(?:(?:hot|boiling|warm|cold|cooking|pasta) )?water")


def recipes_folder() -> Path:
    return Path(os.environ.get("SECOND_BRAIN_RECIPES") or Path.home() / "SecondBrain" / "Recipes")


def _text(value, limit: int = MAX_TEXT_CHARS) -> str:
    """One line of plain text, safe to show in a Streamlit table."""
    if not isinstance(value, str):
        return ""
    value = "".join(" " if unicodedata.category(c).startswith("C") else c for c in value[:20 * limit])
    value = re.sub(r"[\[\]<>`*_|\\$~^{}#]|://|www\.", " ", value)
    return " ".join(value.split())[:limit].strip()


def _is_number(value, low: float, high: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high   # NaN fails


def _list(value) -> list:
    return value[:MAX_LIST_ITEMS] if isinstance(value, list) else []


def _needs_no_amount(name: str) -> bool:
    if WATER.fullmatch(name):
        return True
    return bool(re.search(r"\b(?:salt|pepper)\b", name)
                and SEASONING.fullmatch(" ".join(re.sub(r"\b(?:salt|pepper)\b|&", " ", name).split())))


def _source(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"https://[\w.-]+/[\w./-]{0,200}", value) else ""


def read_recipe(doc: dict) -> tuple[Recipe, str, list[str]]:
    """(recipe, meal, what's missing). Only use the recipe if nothing is."""
    missing = []
    title = _text(doc.get("title"))
    if not title:
        missing.append("title")
    meal = doc.get("meal")
    if meal not in SLOTS:
        missing.append("meal (breakfast, lunch or dinner)")
    servings = doc.get("servings")
    if not _is_number(servings, 1, MAX_SERVINGS) or servings != int(servings):
        missing.append("servings")
        servings = 1

    ingredients, lines = [], _list(doc.get("ingredients"))
    if not lines:
        missing.append("ingredients")
    for line in lines:
        line = line if isinstance(line, dict) else {}
        name, amount, unit = _text(line.get("name")).lower(), line.get("amount"), line.get("unit")
        if not name:
            missing.append("name of an ingredient")
        elif _is_number(amount, 0, MAX_AMOUNT) and amount > 0 and isinstance(unit, str) and unit in UNITS:
            ingredients.append(Ingredient(name=name, amount=float(amount), unit=unit))
        elif not _needs_no_amount(name):
            missing.append(f"amount of {name}")

    stated = doc.get("macros_per_serving")
    stated = stated if isinstance(stated, dict) else {}
    known = {field: float(stated[key]) for key, field in MACROS.items() if _is_number(stated.get(key), 0, 10_000)}
    macros = Macros(**known, missing_fields=[field for field in MACROS.values() if field not in known])
    method = [step for step in (_text(s, 2_000) for s in _list(doc.get("method"))) if step]
    return Recipe(title=title, source=_source(doc.get("source_url")), servings=int(servings), ingredients=ingredients,
                  method_steps=method, published_macros_per_serving=macros), meal, missing


def load(folder: Path) -> tuple[dict[str, list[dict]], list[dict], list[str]]:
    """(pools, recipes left out and why, warnings). Reads only. Complete recipes
    go through the same steps as fetched ones (see discover.run_discovery)."""
    pools: dict[str, list[dict]] = {slot: [] for slot in SLOTS}
    left_out, warnings, seen = [], [], set()
    for path in sorted(folder.glob("*.json")):
        name = _text(path.name)
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                warnings.append(f"Skipped {name}: too big for a recipe file")
                continue
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as e:
            warnings.append(f"Skipped {name}: {type(e).__name__}")
            continue
        if not isinstance(doc, dict):
            warnings.append(f"Skipped {name}: not a recipe file")
            continue
        recipe, meal, missing = read_recipe(doc)
        if missing:
            left_out.append({"Recipe": recipe.title or name, "What's missing": ", ".join(missing)})
        elif recipe.title.casefold() not in seen:
            seen.add(recipe.title.casefold())
            pools[meal].append(to_recipe_log_dict(recipe, apply_substitutions(recipe), propose_fork_variants(recipe)))
    return pools, left_out, warnings


def _count(n: int, kind: str) -> str:
    return f"{n} {kind} recipe{'' if n == 1 else 's'}"


def top_up(own: dict, saved: dict, samples: dict, served: set[str] = frozenset()) -> tuple[dict, list[str]]:
    """Fill any meal with fewer than MIN_PER_MEAL recipes up to that number,
    from the web-saved recipes, or the samples if there are none. The extras
    are marked "topUp", so the planner only turns to them after mine."""
    pools, notes = {}, []
    for slot in SLOTS:
        mine = [d for d in own[slot] if d["title"] not in served]
        pools[slot] = mine
        short = MIN_PER_MEAL - len(mine)
        if short <= 0:
            continue
        taken = {d["title"].casefold() for d in mine}
        web, sample = ([d for d in source[slot] if d["title"] not in served and d["title"].casefold() not in taken][:short]
                       for source in (saved, samples))
        kind, extra = ("web-saved", web) if web else ("sample", sample)
        pools[slot] = mine + [{**d, "topUp": True} for d in extra]
        names = ", ".join(d["title"] for d in extra)
        notes.append(f"{slot.capitalize()}: {_count(len(mine), 'second brain')}, "
                     + (f"topped up with {_count(len(extra), kind)} ({names})." if extra else "with nothing to top up from."))
    return pools, notes


def plan_pools(use_history: bool = False) -> tuple[dict[str, list[dict]], dict]:
    """Recipe pools for a second brain plan, and what to tell the user."""
    folder = recipes_folder()
    own, left_out, warnings = load(folder)
    if not folder.is_dir():
        warnings.append(f"No folder at {folder}. Set SECOND_BRAIN_RECIPES if your recipes are somewhere else.")
    saved, saved_warnings = load_saved_pools()
    pools, notes = top_up(own, saved, sample_pools(), served_titles() if use_history else frozenset())
    return pools, {"notes": notes, "left_out": left_out, "warnings": warnings + saved_warnings}
