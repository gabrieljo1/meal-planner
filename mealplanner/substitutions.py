"""
Substitution rule library.

Each rule swaps one ingredient for another, 1:1 by amount+unit unless a
ratio is given, tagged with a flavour_risk so the engine can skip anything
too risky without being told to. Rule-based, not generative — see the
README for why.
"""
from dataclasses import dataclass
from typing import Optional

from .nutrition_db import resolve_name


@dataclass
class SubRule:
    from_ingredient: str
    to_ingredient: str
    flavour_risk: str          # "low" | "medium" | "high"
    reason: str
    ratio: float = 1.0          # multiply the original amount by this


RULES: list[SubRule] = [
    # --- carbs / grains ---
    SubRule("flour tortilla, 20cm", "whole wheat tortilla, 20cm", "low",
            "Near-identical texture/flavour once filled and toasted; +2.5g fibre per tortilla."),
    SubRule("white rice, cooked", "brown rice, cooked", "low",
            "Slightly nuttier, fully masked in a seasoned dish; +1.4g fibre/100g."),
    SubRule("white pasta, cooked", "wholewheat pasta, cooked", "low",
            "Heartier bite, works fine under a sauce; +2.1g fibre/100g."),
    SubRule("white pasta, dry", "wholewheat pasta, dry", "low",
            "Heartier bite, works fine under a sauce; +5g fibre/100g dry weight."),
    SubRule("white bread", "wholemeal bread", "low",
            "Noticeably different but generally well liked; +4.2g fibre/100g."),
    SubRule("potato, roasted", "sweet potato, boiled", "medium",
            "Sweeter flavour profile — fine for curries/stews, risky for a classic roast dinner."),
    SubRule("couscous, cooked", "quinoa, cooked", "medium",
            "Different texture (grainy vs fluffy) and a slightly bitter edge; +1.4g protein/100g, +1.4g fibre/100g."),

    # --- proteins ---
    SubRule("beef mince, 20% fat, raw", "beef mince, 5% fat, raw", "low",
            "Slightly less juicy but sauce/seasoning covers it; +4.4g protein/100g, -15g fat/100g."),
    SubRule("pancetta", "turkey bacon", "medium",
            "Loses some of the rendered-fat richness pancetta gives a dish; +21g fat saved/100g."),
    SubRule("bacon, streaky, raw", "bacon, lean back, raw", "low",
            "Slightly less crisp, still reads as bacon; +4g protein/100g, -16g fat/100g."),
    SubRule("pork mince, raw", "turkey mince, raw", "medium",
            "Leaner, less fatty mouthfeel — works in spiced dishes, less so where pork fat is the point."),

    # --- dairy / creamy ---
    SubRule("double cream", "greek yoghurt, full fat", "medium",
            "Won't reduce/thicken the same way when boiled — stir in off the heat; +7.3g protein/100g, -43g fat/100g."),
    SubRule("sour cream", "greek yoghurt, low fat", "low",
            "Very close tang and texture as a dollop/topping; +7.6g protein/100g, -18.5g fat/100g."),
    SubRule("mayonnaise", "light mayonnaise", "low",
            "Slightly less rich, barely noticeable once mixed into a sauce/dressing; -46g fat/100g."),
    SubRule("cheddar-style cheese, shredded", "reduced-fat cheddar, shredded", "medium",
            "Noticeably less melty/rich — fine as a topping, risky where cheese is the dish's signature."),
    SubRule("whole milk", "semi-skimmed milk", "low",
            "Barely perceptible in a cooked dish; -1.6g fat/100g."),
    SubRule("coconut milk, full fat, canned", "coconut milk, light, canned", "medium",
            "Thinner sauce, less richness — may need a cornflour slurry to compensate; -15g fat/100g."),

    # --- legumes / veg swaps ---
    SubRule("corn, canned, drained", "black beans, canned, drained", "low",
            "Different but complementary flavour in Mexican-style dishes; +4.3g protein/100g, +4.8g fibre/100g."),
    SubRule("white potato, boiled", "cauliflower, raw", "high",
            "Genuinely different texture and flavour — only for a mash-style dish where the person already expects it."),

    # --- condiments / fats ---
    SubRule("sugar, white", "honey", "medium",
            "Adds a honey flavour note, not flavour-neutral — fine in a marinade, risky in baking ratios."),
    SubRule("vegetable oil", "olive oil", "low",
            "Fruitier note at high heat is barely noticeable in a finished savoury dish."),
]


def find_rule(ingredient_name: str) -> Optional[SubRule]:
    resolved = resolve_name(ingredient_name)
    for r in RULES:
        if r.from_ingredient == resolved:
            return r
    return None


def find_all_rules(ingredient_name: str) -> list[SubRule]:
    """Some ingredients may eventually have more than one candidate rule —
    engine.py currently just takes the first via find_rule(); this exists
    so a future version can pick the best-fit rule per goal (e.g. protein-
    maximising vs fibre-maximising) instead of always the first match."""
    resolved = resolve_name(ingredient_name)
    return [r for r in RULES if r.from_ingredient == resolved]
