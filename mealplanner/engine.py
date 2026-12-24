from .batch_classifier import classify
from .models import Macros, Recipe
from .nutrition_db import macros_for
from .substitutions import find_rule


def apply_substitutions(recipe: Recipe) -> dict:
    """Returns a report: which subs applied/skipped, the resulting per-serving
    macro delta, and the adjusted per-serving macros (baseline + delta)."""
    applied = []
    skipped = []
    total_delta = Macros()

    for ing in recipe.ingredients:
        if ing.flavour_critical:
            skipped.append((ing.name, "flavour-critical — never auto-substituted"))
            continue

        rule = find_rule(ing.name)
        if rule is None:
            continue

        if rule.flavour_risk == "high":
            skipped.append((ing.name, f"flavour risk too high ({rule.reason})"))
            continue

        old_macros = macros_for(ing.name, ing.amount, ing.unit)
        new_amount = ing.amount * rule.ratio
        new_macros = macros_for(rule.to_ingredient, new_amount, ing.unit)

        if old_macros is None or new_macros is None:
            skipped.append((ing.name, "no nutrition data for this ingredient/unit"))
            continue

        delta = Macros(
            calories=new_macros.calories - old_macros.calories,
            protein_g=new_macros.protein_g - old_macros.protein_g,
            carbs_g=new_macros.carbs_g - old_macros.carbs_g,
            fat_g=new_macros.fat_g - old_macros.fat_g,
            fibre_g=new_macros.fibre_g - old_macros.fibre_g,
        )
        total_delta = total_delta + delta

        applied.append({
            "from": ing.name,
            "to": rule.to_ingredient,
            "flavour_risk": rule.flavour_risk,
            "reason": rule.reason,
            "delta_per_batch": delta.round(),
        })

    servings = recipe.servings
    delta_per_serving = Macros(
        calories=total_delta.calories / servings,
        protein_g=total_delta.protein_g / servings,
        carbs_g=total_delta.carbs_g / servings,
        fat_g=total_delta.fat_g / servings,
        fibre_g=total_delta.fibre_g / servings,
    )

    baseline, estimated_fields, coverage = _baseline_with_estimates(recipe)
    adjusted = (baseline + delta_per_serving).round()

    return {
        "applied": applied,
        "skipped": skipped,
        "baseline_per_serving": baseline.round(),
        "delta_per_serving": delta_per_serving.round(2),
        "adjusted_per_serving": adjusted,
        "estimated_fields": estimated_fields,
        "estimate_coverage": coverage,
        "classification": classify(recipe),
    }


MACRO_FIELDS = ["calories", "protein_g", "carbs_g", "fat_g", "fibre_g"]


def estimate_from_ingredients(recipe: Recipe) -> tuple[Macros, int, int]:
    """Per-serving macros summed from nutrition_db over whichever ingredients
    it can cost. Returns (macros, ingredients_costed, ingredients_total) —
    the estimate is a LOWER BOUND whenever costed < total."""
    total = Macros()
    costed = 0
    for ing in recipe.ingredients:
        m = macros_for(ing.name, ing.amount, ing.unit)
        if m is not None:
            total = total + m
            costed += 1
    s = recipe.servings or 1
    per = Macros(*(getattr(total, f) / s for f in MACRO_FIELDS))
    return per, costed, len(recipe.ingredients)


def _baseline_with_estimates(recipe: Recipe) -> tuple[Macros, list[str], str]:
    """Published per-serving macros stay the ground truth. Only fields the
    publisher left out entirely (or no panel at all) are filled from the
    ingredient estimate — before this, a missing fiberContent silently
    became 0g and dragged the whole day's fibre total down."""
    published = recipe.published_macros_per_serving
    missing = list(MACRO_FIELDS) if published is None else list(published.missing_fields)
    if not missing:
        return published, [], ""

    est, costed, total = estimate_from_ingredients(recipe)
    values = {f: getattr(published, f) if published else 0.0 for f in MACRO_FIELDS}
    # If the publisher gave calories, the estimate may not imply MORE than
    # that — scale it down to fit. Catches a publisher "serving" that isn't
    # recipeYield (fajitas: nutrition is per 110g, yield says 4) and any
    # leftover cup-density error. Never scaled UP: uncosted ingredients make
    # the estimate a lower bound, and scaling it up would just amplify
    # whichever ingredients happened to be costed.
    if "calories" not in missing and est.calories > values["calories"] > 0:
        factor = values["calories"] / est.calories
        est = Macros(*(getattr(est, f) * factor for f in MACRO_FIELDS))
    for f in missing:
        values[f] = getattr(est, f)
    return Macros(**values), missing, f"{costed}/{total} ingredients costed"


def print_report(recipe: Recipe, report: dict):
    print(f"\n=== {recipe.title} ===")
    print(f"Source: {recipe.source}")
    print(f"Servings: {recipe.servings}\n")

    c = report["classification"]
    print(f"Batch-suitable: {c['batch_suitable']}")
    print(f"Forkable: {c['forkable']}")
    if c["forkable"]:
        print(f"  Fork stage: \"{c['fork_stage_text']}\"")

    print("\n-- Substitutions applied --")
    if not report["applied"]:
        print("  (none)")
    for a in report["applied"]:
        d = a["delta_per_batch"]
        print(f"  {a['from']} -> {a['to']}  [{a['flavour_risk']} flavour risk]")
        print(f"     {a['reason']}")
        print(f"     batch delta: {d.calories:+.0f} kcal, {d.protein_g:+.1f}g protein, "
              f"{d.fibre_g:+.1f}g fibre, {d.fat_g:+.1f}g fat")

    print("\n-- Substitutions skipped --")
    if not report["skipped"]:
        print("  (none)")
    for name, why in report["skipped"]:
        print(f"  {name}: {why}")

    b, adj = report["baseline_per_serving"], report["adjusted_per_serving"]
    print("\n-- Per serving: baseline -> adjusted --")
    if report.get("estimated_fields"):
        print(f"  (not published, estimated from ingredients — {report['estimate_coverage']}: "
              f"{', '.join(report['estimated_fields'])})")
    print(f"  Calories: {b.calories:.0f} -> {adj.calories:.0f}")
    print(f"  Protein:  {b.protein_g:.1f}g -> {adj.protein_g:.1f}g")
    print(f"  Fibre:    {b.fibre_g:.1f}g -> {adj.fibre_g:.1f}g")
    print(f"  Fat:      {b.fat_g:.1f}g -> {adj.fat_g:.1f}g")
    print(f"  Carbs:    {b.carbs_g:.1f}g -> {adj.carbs_g:.1f}g")
