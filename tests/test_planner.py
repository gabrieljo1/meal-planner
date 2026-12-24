import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from mealplanner import plan_day
from mealplanner.plan_day import build_week_plan, combine_shopping_list, price_shopping_list
from mealplanner.sample_recipes import sample_pools

START = date(2027, 1, 4)   # a Monday


def _week(**kw):
    return build_week_plan(START, pools=sample_pools(), use_state=False, **kw)


def test_week_plan_uses_balanced_blocks_and_distinct_recipes():
    week = _week()
    assert len(week["results"]) == 7
    for slot in plan_day.SLOTS:
        rows = [r for r in week["cook"] if r["slot"] == slot]
        assert [r["days"] for r in rows] == [3, 2, 2]          # 7 days at 3 -> 3+2+2
        assert len({r["title"] for r in rows}) == 3             # no repeats in a week
    assert week["cook"][0]["span"] == "Mon–Wed"


def test_sample_week_meets_targets_and_is_deterministic():
    week = _week()
    assert week["days_met"] == 7
    assert week["fermented_days"] == 7
    assert week["n_plants"] >= 25
    again = _week()
    assert [r["title"] for r in again["cook"]] == [r["title"] for r in week["cook"]]


def test_preview_writes_no_state(isolated_state):
    _week()
    assert list(isolated_state.iterdir()) == []


def test_saved_plan_logs_days_and_next_plan_avoids_them(isolated_state):
    first = build_week_plan(START, pools=sample_pools(), use_state=True)
    assert (isolated_state / "daily_log.json").exists()
    eaten = {r["title"] for r in first["cook"]}
    second = build_week_plan(START, days=3, pools=sample_pools(), use_state=True)
    assert not eaten & {r["title"] for r in second["cook"]}


def test_heavier_bodyweight_raises_targets():
    light = _week(weight_kg=60)["results"][0]["targets"]["protein_g_min"]
    heavy = _week(weight_kg=100)["results"][0]["targets"]["protein_g_min"]
    assert (light, heavy) == (108.0, 180.0)


def test_shopping_list_merges_lines_and_converts_units():
    merged = combine_shopping_list([
        ("onion", 1, "each"), ("onions", 2, "each"),
        ("olive oil", 1, "tbsp"), ("olive oil", 15, "g"),
        ("garlic", 2, "each"), ("garlic", 10, "g"),
    ])
    by = {(m["name"], m["unit"]): m["amount"] for m in merged}
    assert by[("onion", "each")] == 3
    assert ("olive oil", "g") in by                     # tbsp + g net to grams
    assert by[("garlic", "each")] == 2 and by[("garlic", "g")] == 10   # each vs g never guessed


def test_whole_batches_buys_full_recipes():
    scaled = {m["name"]: m["amount"] for m in _week()["shopping_list"]}
    whole = {m["name"]: m["amount"] for m in _week(whole_batches=True)["shopping_list"]}
    assert whole["oats, dry"] > scaled["oats, dry"]


def test_pricing_offline_has_no_prices_and_no_requests():
    prices, shop = price_shopping_list(_week()["shopping_list"], refresh=False)
    assert prices == {}
    assert shop["lines"]
    assert all(line["tier"] not in ("c", "d") for line in shop["lines"])


def test_empty_pool_raises_a_clear_error():
    pools = sample_pools()
    pools["lunch"] = []
    with pytest.raises(RuntimeError, match="No lunch recipe"):
        build_week_plan(START, pools=pools, use_state=False)


def test_cli_sample_mode_runs_offline():
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, "-m", "mealplanner", "plan", "--sample", "--start", "2027-01-04", "--days", "3"],
                         cwd=root, capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "Plan: Mon 04 Jan – Wed 06 Jan" in out.stdout
    assert "Sample plan: nothing was logged or saved." in out.stdout
