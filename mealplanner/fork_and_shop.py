from dataclasses import dataclass

from .models import Recipe
from .nutrition_db import resolve_name


@dataclass
class ForkVariant:
    label: str
    swap_out: str
    swap_in: str
    reason: str


def propose_fork_variants(recipe: Recipe) -> list[ForkVariant]:
    """Very simple v1: hardcoded proposal logic keyed off ingredients present.
    Good enough to prove the shape; generalise once more recipes go through."""
    names = {resolve_name(i.name) for i in recipe.ingredients}
    variants = []
    if "corn, canned, drained" in names and "refried beans, canned" in names:
        variants.append(ForkVariant(
            label="Half A (as written)",
            swap_out="—",
            swap_in="corn + coriander, as original",
            reason="keeps the published flavour exactly",
        ))
        variants.append(ForkVariant(
            label="Half B (diversity fork)",
            swap_out="canned corn",
            swap_in="black beans + sliced jalapeno",
            reason="different plant sources for weekly fibre diversity; two independent recipe commenters made close to this exact swap",
        ))
    return variants


# --- shopping list -----------------------------------------------------

# name -> (typical buyable pack description, packs needed for this recipe)
SHOP_PACK_HINTS = {
    "whole wheat tortilla, 20cm": "wraps, 8-pack (uses 5)",
    "chicken breast, raw": "600g chicken breast (2 medium packs)",
    "olive oil": "from store cupboard",
    "onion": "1 onion (uses half)",
    "red capsicum (bell pepper)": "1 red pepper",
    "refried beans, canned": "1 tin (400g)",
    "brown rice, cooked": "brown rice, ~200g dry to yield 460g cooked",
    "corn, canned, drained": "1 tin (for Half A only)",
    "cheddar-style cheese, shredded": "150g bag, shredded/grated",
    "coriander, chopped": "1 small bunch",
    "black beans, canned, drained": "1 tin (for Half B only)",
    "jalapeno, sliced": "1 jar sliced jalapenos, or 2 fresh",
}


def build_shopping_list(recipe: Recipe, report: dict, extra_items: list[str]) -> str:
    """report is the dict from engine.apply_substitutions() — used so the
    list reflects whatever substitutions actually applied, rather than
    hardcoding which swaps to show."""
    # engine.py records "from" as the raw, as-parsed ingredient name
    applied_map = {a["from"]: a["to"] for a in report["applied"]}

    lines = [f"Shopping list — {recipe.title} (batch, {recipe.servings} servings)", ""]
    seen = set()
    for ing in recipe.ingredients:
        display_name = applied_map.get(ing.name, resolve_name(ing.name))
        if display_name in seen:
            continue
        seen.add(display_name)
        hint = SHOP_PACK_HINTS.get(display_name, "buy as needed")
        if hint == "from store cupboard":
            continue
        lines.append(f"- {display_name}: {hint}")
    for item in extra_items:
        if item not in seen:
            hint = SHOP_PACK_HINTS.get(item, "buy as needed")
            lines.append(f"- {item}: {hint}")
            seen.add(item)
    return "\n".join(lines)
