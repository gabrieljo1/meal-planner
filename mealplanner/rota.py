"""
python -m mealplanner rota --slot dinner    (or breakfast, or lunch)

No link, no mood decision. Works through that slot's fixed category
rotation (see meal_sources.py), remembers every recipe URL it's already
fetched FOR THAT SLOT across runs (separate state file per slot, so
dinner's history doesn't affect breakfast's), and only pulls new ones.
"""
import argparse
import json
import os

from .discover import run_discovery
from .meal_sources import SLOTS
from .paths import DATA_DIR


def load_state(state_path: str) -> dict:
    if os.path.exists(state_path):
        with open(state_path) as f:
            return json.load(f)
    return {"cuisine_index": 0, "seen_urls": []}


def save_state(state_path: str, state: dict):
    with open(state_path, "w") as f:
        json.dump(state, f, indent=2)


def run_rota(slot: str, cycles: int = 1, limit_per_cycle: int = 3,
             out_dir: str | None = None, delay_s: float = 1.5) -> list:
    if slot not in SLOTS:
        raise ValueError(f"Unknown slot '{slot}' — must be one of {list(SLOTS)}")
    cfg = SLOTS[slot]
    categories = cfg["categories"]
    state_path = os.path.join(DATA_DIR, cfg["state_file"])
    out_dir = out_dir or os.path.join(DATA_DIR, f"discovered_{slot}")

    state = load_state(state_path)
    seen = set(state.get("seen_urls", []))
    total_kept = []

    for _ in range(cycles):
        idx = state["cuisine_index"] % len(categories)
        name, url = categories[idx]
        print(f"\n{'=' * 60}\n[{slot}] Rota pick: {name}\n{'=' * 60}")

        result = run_discovery(
            url,
            limit=limit_per_cycle,
            require_batch_suitable=cfg["require_batch_suitable"],
            delay_s=delay_s,
            out_dir=out_dir,
            exclude_urls=seen,
        )
        seen.update(result["attempted"])
        total_kept.extend(result["kept"])

        state["cuisine_index"] = idx + 1
        state["seen_urls"] = sorted(seen)
        save_state(state_path, state)

    print(f"\n{'=' * 60}")
    print(f"[{slot}] Rota run complete: {len(total_kept)} new recipe(s) added to {out_dir}/")
    for doc in total_kept:
        print(f"  - {doc['title']}")
    next_idx = state["cuisine_index"] % len(categories)
    print(f"[{slot}] Next run will pull from: {categories[next_idx][0]}")
    return total_kept


def main():
    ap = argparse.ArgumentParser(prog="mealplanner rota", description="Rotate through a meal slot's sources and fetch new recipes, unattended.")
    ap.add_argument("--slot", choices=list(SLOTS.keys()), default="dinner")
    ap.add_argument("--cycles", type=int, default=1,
                     help="how many categories to pull from this run (default 1)")
    ap.add_argument("--limit", type=int, default=3,
                     help="max NEW recipes to attempt per category this run (default 3)")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--delay", type=float, default=1.5)
    args = ap.parse_args()

    run_rota(slot=args.slot, cycles=args.cycles, limit_per_cycle=args.limit,
              out_dir=args.out_dir, delay_s=args.delay)


if __name__ == "__main__":
    main()
