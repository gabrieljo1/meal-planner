import json
from datetime import date

import pytest

from mealplanner import second_brain as sb
from mealplanner.plan_day import build_week_plan
from mealplanner.sample_recipes import sample_pools

EMPTY = {"breakfast": [], "lunch": [], "dinner": []}


def recipe(**changes):
    """A made-up recipe file, complete unless a test changes it."""
    return {
        "title": "Test bean bowl", "meal": "lunch", "servings": 2,
        "ingredients": [{"name": "Black beans", "amount": 200, "unit": "g"},
                        {"name": "sour cream", "amount": 200, "unit": "g"}],
        "method": ["Warm the beans", "Top with sour cream"],
        "macros_per_serving": {"calories": None, "protein": None, "carbs": None, "fat": None, "fibre": None},
        "source_url": "https://www.instagram.com/reel/TEST1/", **changes}


@pytest.fixture
def save(tmp_path, monkeypatch):
    folder = tmp_path / "made-up"
    folder.mkdir()
    monkeypatch.setenv("SECOND_BRAIN_RECIPES", str(folder))

    def write(name, doc):
        (folder / name).write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        return folder
    return write


def doc(title):
    return {"title": title, "servings": 4, "ingredients": [], "macros": {}}


def titles(docs):
    return [d["title"] for d in docs]


def test_a_complete_recipe_gets_swaps_and_estimated_macros(save):
    pools, left_out, warnings = sb.load(save("a.json", recipe()))
    (got,) = pools["lunch"]
    assert (left_out, warnings) == ([], []) and got["title"] == "Test bean bowl" and got["servings"] == 2
    assert got["source"] == "https://www.instagram.com/reel/TEST1/"
    assert got["ingredients"][0] == {"name": "black beans", "amount": "200.0", "unit": "g"}
    # 200 g beans + 200 g sour cream, swapped for low-fat yoghurt by the usual rule, over 2 servings
    assert got["macros"]["calories"] == (2 * 110 + 2 * 57) / 2
    assert got["macrosEstimated"] == ["calories", "protein", "carbs", "fat", "fibre"]


def test_stated_macros_are_kept_and_only_the_rest_estimated(save):
    macros = {"calories": 400, "protein": 30, "carbs": None, "fat": 10, "fibre": None}
    lean = [{"name": "black beans", "amount": 240, "unit": "g"}]
    pools, _, _ = sb.load(save("a.json", recipe(macros_per_serving=macros, ingredients=lean)))
    got = pools["lunch"][0]
    assert (got["macros"]["calories"], got["macros"]["protein"], got["macros"]["fat"]) == (400, 30, 10)
    assert got["macrosEstimated"] == ["carbs", "fibre"]


@pytest.mark.parametrize("changes, missing", [
    ({"servings": None}, "servings"),
    ({"servings": 0}, "servings"),
    ({"servings": True}, "servings"),
    ({"servings": 2.5}, "servings"),
    ({"servings": "4"}, "servings"),
    ({"meal": None}, "meal (breakfast, lunch or dinner)"),
    ({"meal": "snack"}, "meal (breakfast, lunch or dinner)"),
    ({"meal": ["lunch"]}, "meal (breakfast, lunch or dinner)"),
    ({"ingredients": []}, "ingredients"),
    ({"ingredients": "beans"}, "ingredients"),
    ({"ingredients": [{"name": "rice", "amount": None, "unit": None}]}, "amount of rice"),
    ({"ingredients": [{"name": "rice", "amount": -5, "unit": "g"}]}, "amount of rice"),
    ({"ingredients": [{"name": "rice", "amount": float("nan"), "unit": "g"}]}, "amount of rice"),
    ({"ingredients": [{"name": "rice", "amount": 10 ** 400, "unit": "g"}]}, "amount of rice"),
    ({"ingredients": [{"name": "rice", "amount": 1, "unit": "handful"}]}, "amount of rice"),
    ({"ingredients": [{"name": "red pepper", "amount": None, "unit": None}]}, "amount of red pepper"),
    ({"ingredients": [{"amount": 1, "unit": "g"}]}, "name of an ingredient"),
    ({"ingredients": [7]}, "name of an ingredient"),
])
def test_incomplete_recipes_are_left_out_and_say_why(save, changes, missing):
    pools, left_out, warnings = sb.load(save("a.json", recipe(**changes)))
    assert pools == EMPTY and warnings == []
    assert left_out == [{"Recipe": "Test bean bowl", "What's missing": missing}]


def test_every_gap_is_listed_and_an_untitled_recipe_goes_by_its_file(save):
    gaps = [{"name": "rice", "amount": None, "unit": None}, {"name": "peas", "amount": 50, "unit": None}]
    _, left_out, _ = sb.load(save("2027-01-01_ig-x.json", recipe(title=None, servings=None, ingredients=gaps)))
    assert left_out == [{"Recipe": "2027-01-01 ig-x.json",
                         "What's missing": "title, servings, amount of rice, amount of peas"}]


@pytest.mark.parametrize("name", ["salt", "Salt and black pepper", "sea salt", "water", "boiling water"])
def test_salt_pepper_and_water_need_no_amount(save, name):
    lines = [*recipe()["ingredients"], {"name": name, "amount": None, "unit": None}]
    pools, left_out, _ = sb.load(save("a.json", recipe(ingredients=lines)))
    assert left_out == [] and len(pools["lunch"][0]["ingredients"]) == 2


def test_unreadable_files_are_skipped_with_a_warning(save):
    save("bad.json", "{not json")
    save("deep.json", "[" * 100_000)
    save("huge.json", json.dumps(recipe(method=["x" * sb.MAX_FILE_BYTES])))
    save("list.json", [1])
    save("note.md", "# a note")
    pools, left_out, warnings = sb.load(save("good.json", recipe()))
    assert titles(pools["lunch"]) == ["Test bean bowl"] and left_out == []
    assert [w.split(":")[0] for w in warnings] == ["Skipped bad.json", "Skipped deep.json", "Skipped huge.json",
                                                   "Skipped list.json"]


def test_untrusted_text_cannot_render_as_markdown_or_a_link(save):
    evil = "![x](https://evil.example/t.png) [y](javascript:z) <img src=x> `c` $m$ \u202e www.evil.example\n# h"
    pools, _, _ = sb.load(save("a.json", recipe(
        title=evil, source_url="javascript:alert(1)", ingredients=[{"name": evil, "amount": 1, "unit": "g"}])))
    got = pools["lunch"][0]
    for text in (got["title"], got["ingredients"][0]["name"]):
        assert not set("[]<>`$#\n\u202e") & set(text) and "://" not in text and "www." not in text
    assert got["source"] == ""


def test_long_text_is_cut(save):
    pools, _, _ = sb.load(save("a.json", recipe(title="x" * 5000)))
    assert len(pools["lunch"][0]["title"]) == sb.MAX_TEXT_CHARS


def test_three_recipes_need_no_top_up():
    own = {**EMPTY, "lunch": [doc("a"), doc("b"), doc("c")]}
    pools, notes = sb.top_up(own, {**EMPTY, "lunch": [doc("web")]}, sample_pools())
    assert titles(pools["lunch"]) == ["a", "b", "c"] and not any(n.startswith("Lunch") for n in notes)


def test_top_up_uses_web_saved_recipes_before_samples():
    own = {**EMPTY, "lunch": [doc("a")], "dinner": [doc("d")]}
    saved = {**EMPTY, "lunch": [doc("A"), doc("web 1"), doc("web 2"), doc("web 3")]}
    pools, notes = sb.top_up(own, saved, sample_pools())
    assert titles(pools["lunch"]) == ["a", "web 1", "web 2"]      # "A" is already there
    assert [bool(d.get("topUp")) for d in pools["dinner"]] == [False, True, True]
    assert notes[1] == "Lunch: 1 second brain recipe, topped up with 2 web-saved recipes (web 1, web 2)."
    assert notes[0].startswith("Breakfast: 0 second brain recipes, topped up with 3 sample recipes (")


def test_recipes_already_eaten_do_not_count():
    own = {**EMPTY, "lunch": [doc("a"), doc("b"), doc("c")]}
    pools, _ = sb.top_up(own, {**EMPTY, "lunch": [doc("web 1"), doc("web 2")]}, sample_pools(), {"a", "web 1"})
    assert titles(pools["lunch"]) == ["b", "c", "web 2"]


def test_second_brain_recipes_are_planned_before_top_ups(save):
    # one plain bowl can't beat the samples on nutrition, but it's mine so it goes first
    pools, _, _ = sb.load(save("a.json", recipe()))
    pools, _ = sb.top_up(pools, EMPTY, sample_pools())
    week = build_week_plan(date(2027, 1, 4), pools=pools, use_state=False)
    lunches = [r["title"] for r in week["cook"] if r["slot"] == "lunch"]
    assert lunches[0] == "Test bean bowl" and len(lunches) == 3


def test_a_missing_folder_is_reported_and_samples_fill_in(tmp_path, monkeypatch):
    monkeypatch.setenv("SECOND_BRAIN_RECIPES", str(tmp_path / "nowhere"))
    pools, info = sb.plan_pools()
    assert all(len(pools[slot]) == 3 for slot in pools)
    assert "nowhere" in info["warnings"][0] and info["left_out"] == [] and len(info["notes"]) == 3
