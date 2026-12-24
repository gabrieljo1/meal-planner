"""
Parses recipe TEXT (not a URL) into a models.Recipe — e.g. text pasted
from a recipe site, or the markdown a tool like web_fetch returns.

HONESTY NOTE on scope: this container's outbound network is locked to
package registries (pypi/npm/github/etc.) — it cannot fetch arbitrary
recipe URLs itself. So there are two different "input" problems, and this
file only solves one of them:
  1. Text is already in hand (pasted, or fetched by something else) ->
     this parser turns it into a Recipe. Solved here, and tested against
     a real page below.
  2. Given a bare URL, go and get the text -> needs real internet access,
     which this sandbox doesn't have. See web_scraper.py for that half —
     written, but only runnable (and only tested) on your own machine.

The parser is heuristic regex matching against common recipe-page text
patterns (ingredient lines, an Instructions block, a nutrition panel). It
won't be perfect on every site's formatting quirks — treat mis-parses as
expected on new sites, not a bug, and extend the regexes as you hit them.
"""
import re

from .models import Ingredient, Macros, Recipe

UNIT_WORDS = r"(g|kg|ml|l|litres?|liters?|tsp|tbsp|cup|cups|oz|lb|each)"

# "4 tightly packed cups kale", "1 heaped tbsp flour": the unit comes after
# a size/packing word, so ATTACHED_UNIT misses it and the line became "each"
DESCRIBED_UNIT = re.compile(
    r"^((?:tightly|loosely|lightly|firmly|packed|heaped|level|rounded|generous|scant)\s+)+"
    r"(cups?|tbsp|tsp)\b", re.I)

FRACTIONS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1/3, "⅔": 2/3}


def _parse_amount(token: str) -> float:
    token = token.strip()
    for sym, val in FRACTIONS.items():
        if sym in token:
            token = token.replace(sym, "")
            base = float(token) if token.strip() else 0.0
            return base + val
    if "/" in token:
        parts = token.split()
        total = 0.0
        for p in parts:
            if "/" in p:
                num, den = p.split("/")
                total += float(num) / float(den)
            else:
                total += float(p)
        return total
    try:
        return float(token)
    except ValueError:
        return 0.0


AMOUNT_CHARS = r"[\d/.\s¼½¾⅓⅔]+"
LEADING_AMOUNT = re.compile(r"^(" + AMOUNT_CHARS.rstrip() + r")")
ATTACHED_UNIT = re.compile(r"^(" + AMOUNT_CHARS.rstrip() + r")\s*" + UNIT_WORDS + r"\b", re.I)
DUAL_UNIT_SUFFIX = re.compile(r"^\s*/\s*[\d./]+\s*(?:lb|oz|g|kg|ml|l|litres?|liters?|quarts?|pints?|fl oz|cups?|tsp|tbsp)\b\.?\s*", re.I)

NUTRITION_PATTERNS = {
    "calories":  re.compile(r"Calories:\s*([\d.]+)\s*cal", re.I),
    "carbs_g":   re.compile(r"Carbohydrates:\s*([\d.]+)\s*g", re.I),
    "protein_g": re.compile(r"Protein:\s*([\d.]+)\s*g", re.I),
    "fat_g":     re.compile(r"(?<!Saturated )Fat:\s*([\d.]+)\s*g", re.I),
    "fibre_g":   re.compile(r"Fib(?:re|er):\s*([\d.]+)\s*g", re.I),
}

SERVINGS_PATTERN = re.compile(r"Servings\s*[:\-]?\s*(\d+)|[Ss]erves\s*(\d+)")
TITLE_PATTERN = re.compile(r"^#{1,3}\s*\*{0,2}(.+?)\*{0,2}\s*$", re.M)


def _extract_section(text: str, start_headers: list[str], end_headers: list[str]) -> str:
    lower = text.lower()
    start_idx = None
    for h in start_headers:
        idx = lower.find(h.lower())
        if idx != -1:
            start_idx = idx + len(h)
            break
    if start_idx is None:
        return ""
    end_idx = len(text)
    for h in end_headers:
        idx = lower.find(h.lower(), start_idx)
        if idx != -1:
            end_idx = min(end_idx, idx)
    return text[start_idx:end_idx]


_NAME_DESCRIPTORS = {"bone", "in", "bone-in", "skin", "on", "skin-on", "skinless",
                     "boneless", "fresh", "large", "small", "medium", "whole"}


def _descriptor_only(name: str) -> bool:
    words = re.findall(r"[a-z-]+", name.lower())
    return bool(words) and all(w in _NAME_DESCRIPTORS for w in words)


def _parse_one_ingredient_line(line: str) -> Ingredient | None:
    # strip parenthetical asides FIRST (they may contain their own commas,
    # e.g. "(optional, adjust to taste)") so the comma-split below only
    # ever splits on the real amount/name vs descriptor boundary. Repeat
    # innermost-first: RecipeTin Eats nests them ("(, halved (Note 2))"),
    # and a single pass left a stray ")" on the name, which then missed
    # every alias/table lookup downstream
    prev = None
    asides = []   # stripped paren contents, kept in case the name is in one
    while prev != line:
        prev = line
        asides += re.findall(r"\(([^()]*)\)", line)
        line = re.sub(r"\([^()]*\)", "", line)
    line = line.replace("(", "").replace(")", "").strip()
    full_line = line
    # a range like "8– 12 small tortillas" or "2 - 3 tbsp milk": keep the
    # low end, drop the "– 12" so it doesn't end up in the name
    line = re.sub(r"^([\d/.¼½¾⅓⅔]+)\s*[–—-]\s*[\d/.¼½¾⅓⅔]+", r"\1", line)
    # a pack multiplier, "2 x 400g / 14 oz cans chickpeas" -> "800g ..."
    # (otherwise it parses as 2 "each" of "x 400g / 14 oz cans chickpeas")
    mult = re.match(r"^(\d+)\s*[x×]\s*([\d.]+)\s*(g|ml)\b", line, re.I)
    if mult:
        count, size, unit_ = mult.groups()
        line = f"{int(count) * float(size):g}{unit_}{line[mult.end():]}"
    # keep only the part before the first remaining comma — that's the
    # amount/unit/name; anything after is descriptive ("chopped", etc.)
    head = line.split(",")[0].strip()

    m = ATTACHED_UNIT.match(head)
    if m:
        amount_raw, unit = m.groups()
        name = head[m.end():].strip()
        unit = unit.lower()
        if unit == "cups":
            unit = "cup"
        elif unit in ("litre", "litres", "liter", "liters"):
            unit = "l"
    else:
        am = LEADING_AMOUNT.match(head)
        if not am or not am.group(1).strip():
            return None
        amount_raw = am.group(1)
        rest = head[am.end():].strip()
        # "2 garlic cloves" -> no recognised unit word, whole remainder is the name
        name = rest
        unit = "each"
        du = DESCRIBED_UNIT.match(rest)
        if du:
            unit = du.group(2).lower().rstrip("s") if du.group(2).lower().startswith("cup") else du.group(2).lower()
            name = rest[du.end():].strip()

    # a second unit tacked on as "/14oz" or "/ 1.2 lb" right after the first
    # ("400g/14oz refried beans") — strip it off the front of the name
    name = DUAL_UNIT_SUFFIX.sub("", name).strip()

    # "bone-in, skin-on chicken thigh fillets" / "bone in (, skinless chicken
    # thighs...)": the part kept is only descriptors, and the actual food is
    # after the comma or inside the parens — take it from there
    if _descriptor_only(name):
        for extra in full_line.split(",")[1:] + [a.lstrip(" ,") for a in asides]:
            extra = extra.split(",")[0].strip()
            if extra and not _descriptor_only(extra) and not re.match(r"(?i)^note\b|^[\d./\s]+\w{0,3}$", extra):
                name = f"{name} {extra}"
                break

    amount = _parse_amount(amount_raw)
    # "1/4 cup + 2 tbsp parmesan": drop the "+ 2 tbsp" top-up from the name
    name = re.sub(r"^\+\s*[\d/.]+\s*(?:tbsp|tsp|cups?|g|ml)?\b\s*", "", name.strip())
    name = re.sub(r"\s+", " ", name).strip(" +").lower()
    if amount == 0 or not name:
        return None
    return Ingredient(name=name, amount=amount, unit=unit)


def parse_ingredients(block: str) -> list[Ingredient]:
    ingredients = []
    for line in block.splitlines():
        line = line.strip().lstrip("▢[] ").strip()
        if not line or line.startswith("#"):
            continue
        ing = _parse_one_ingredient_line(line)
        if ing:
            ingredients.append(ing)
    return ingredients


def parse_method(block: str) -> list[str]:
    steps = []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*]\s*", "", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)  # strip bold markers
        if len(line) < 3:
            continue
        steps.append(line)
    return steps


def parse_nutrition(text: str) -> Macros | None:
    values = {}
    for key, pattern in NUTRITION_PATTERNS.items():
        m = pattern.search(text)
        if m:
            values[key] = float(m.group(1))
    if "calories" not in values:
        return None
    macros = Macros(
        calories=values.get("calories", 0.0),
        protein_g=values.get("protein_g", 0.0),
        carbs_g=values.get("carbs_g", 0.0),
        fat_g=values.get("fat_g", 0.0),
        fibre_g=values.get("fibre_g", 0.0),
    )
    # see web_scraper.py: "not published" must stay distinguishable from 0g
    macros.missing_fields = [k for k in NUTRITION_PATTERNS if k not in values]
    return macros


def parse_recipe_text(text: str, source: str = "", title_hint: str = "") -> Recipe:
    servings = 4
    sm = SERVINGS_PATTERN.search(text)
    if sm:
        servings = int(sm.group(1) or sm.group(2))

    title = title_hint
    if not title:
        tm = TITLE_PATTERN.search(text)
        title = tm.group(1).strip() if tm else "Untitled recipe"

    ing_block = _extract_section(
        text,
        start_headers=["### Ingredients", "## Ingredients", "Ingredients:"],
        end_headers=["Cook Mode", "### Instructions", "## Instructions", "Instructions:", "### Recipe Notes"],
    )
    method_block = _extract_section(
        text,
        start_headers=["### Instructions", "## Instructions", "Instructions:"],
        end_headers=["### Recipe Notes", "## Recipe Notes", "Recipe Notes:", "### Nutrition"],
    )

    ingredients = parse_ingredients(ing_block)
    method_steps = parse_method(method_block)
    nutrition = parse_nutrition(text)

    return Recipe(
        title=title,
        source=source,
        servings=servings,
        ingredients=ingredients,
        method_steps=method_steps,
        published_macros_per_serving=nutrition,
    )
