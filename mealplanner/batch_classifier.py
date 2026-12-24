"""
Batch-suitability classifier, per the spec from the meal-planner debate:
- batch_suitable: does this dish reheat well over 2-3 days?
- forkable: is there a clean stage where the batch can be split and each
  half finished with different veg/add-ins, without one half being under-
  or over-cooked relative to the other?

v1 is rule-based on simple textual signals in the recipe (freezer/reheat
mentions, an explicit "assemble/stuff/top" stage that happens per-portion
rather than in the shared pot). Good enough to bootstrap; replace with
something smarter once there's a corpus of recipes to test it against.
"""
from .models import Recipe

FREEZE_REHEAT_SIGNALS = [
    "freeze", "freezer", "reheat", "thaw",
    # added after a real miss: slow-cooker dishes (carnitas, stews, pulled
    # meats) are classic batch-cook candidates but often never literally
    # say "freeze" or "reheat" — the cooking METHOD itself is the signal.
    # "slow cooker" specifically chosen over a broader word like "shred"
    # (also common in quick salad/breakfast recipes — shredded cheese,
    # shredded cabbage — which would false-positive)
    "slow cooker",
]
FORK_STAGE_SIGNALS = ["assemble", "stuff", "top with", "portion", "divide"]


def classify(recipe: Recipe) -> dict:
    method_text = " ".join(recipe.method_steps).lower()

    batch_suitable = any(sig in method_text for sig in FREEZE_REHEAT_SIGNALS)

    fork_stage_idx = None
    for i, step in enumerate(recipe.method_steps):
        low = step.lower()
        if any(sig in low for sig in FORK_STAGE_SIGNALS):
            fork_stage_idx = i
            break
    forkable = fork_stage_idx is not None

    return {
        "batch_suitable": batch_suitable,
        "forkable": forkable,
        "fork_stage_index": fork_stage_idx,
        "fork_stage_text": recipe.method_steps[fork_stage_idx] if forkable else None,
    }
