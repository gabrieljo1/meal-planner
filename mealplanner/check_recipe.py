"""
Usage:
    python -m mealplanner check tests/fixtures/pasted_recipe_page.txt --source "https://..." \
        --critical cheese \
        --export out.json

Runs a pasted/fetched recipe text file through the full pipeline:
parse -> classify -> substitute -> fork -> shopping list -> target check
-> optional export to the Batch Book's JSON schema.
"""
import argparse
import json
import sys

from .engine import apply_substitutions, print_report
from .fork_and_shop import build_shopping_list, propose_fork_variants
from .recipe_log_bridge import to_recipe_log_dict
from .targets import print_target_comparison
from .text_parser import parse_recipe_text


def main():
    ap = argparse.ArgumentParser(prog="mealplanner check", description="Run a recipe through the meal-planner engine.")
    ap.add_argument("recipe_file", help="path to a text file of recipe content (pasted or fetched)")
    ap.add_argument("--source", default="", help="original URL, for reference")
    ap.add_argument("--critical", action="append", default=[],
                     help="ingredient name to mark flavour-critical (never substituted); repeatable")
    ap.add_argument("--extra-shop-item", action="append", default=[],
                     help="extra ingredient to add to the shopping list (e.g. a fork-variant addition)")
    ap.add_argument("--weight-kg", type=float, default=None,
                     help="override config.WEIGHT_KG for this run")
    ap.add_argument("--export", default=None,
                     help="write the Batch Book-schema JSON to this path")
    args = ap.parse_args()

    with open(args.recipe_file, encoding="utf-8") as f:
        text = f.read()

    recipe = parse_recipe_text(text, source=args.source)

    critical_lower = {c.lower() for c in args.critical}
    for ing in recipe.ingredients:
        if ing.name.lower() in critical_lower:
            ing.flavour_critical = True

    report = apply_substitutions(recipe)
    print_report(recipe, report)

    variants = propose_fork_variants(recipe)
    if variants:
        print("\n-- Proposed split-batch fork --")
        for v in variants:
            print(f"  {v.label}: {v.swap_in}  ({v.reason})")

    print()
    print(build_shopping_list(recipe, report, extra_items=args.extra_shop_item))

    print_target_comparison(report["adjusted_per_serving"], weight_kg=args.weight_kg)

    if args.export:
        doc = to_recipe_log_dict(recipe, report, variants)
        with open(args.export, "w") as f:
            json.dump(doc, f, indent=2)
        print(f"\nExported Batch Book document -> {args.export}")


if __name__ == "__main__":
    sys.exit(main())
