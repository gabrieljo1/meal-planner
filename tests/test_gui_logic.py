from datetime import date

import pytest

from mealplanner import gui_logic as g
from mealplanner.plan_day import build_week_plan
from mealplanner.sample_recipes import sample_pools

TODAY = date(2027, 1, 4)


def _settings(**kw):
    base = dict(start=TODAY, days=7, weight_kg=75.0, breakfast_days=3, lunch_days=3, dinner_days=3)
    return g.PlanSettings(**{**base, **kw})


def test_valid_settings_pass():
    assert g.validate_settings(_settings(), today=TODAY) == []


@pytest.mark.parametrize("kw, needle", [
    ({"days": 0}, "Days to plan"),
    ({"days": 15}, "Days to plan"),
    ({"weight_kg": 10.0}, "Bodyweight"),
    ({"weight_kg": float("nan")}, "Bodyweight"),
    ({"weight_kg": "heavy"}, "Bodyweight"),
    ({"lunch_days": 0}, "lunch"),
    ({"dinner_days": 8}, "dinner"),
    ({"start": date(2030, 1, 1)}, "Start date"),
])
def test_bad_settings_are_rejected_in_plain_english(kw, needle):
    errors = g.validate_settings(_settings(**kw), today=TODAY)
    assert len(errors) == 1 and needle in errors[0]


@pytest.mark.parametrize("url, ok", [
    ("https://www.example.com/recipe/chilli", True),
    ("http://www.example.com/recipe", False),             # not https
    ("file:///C:/Windows/win.ini", False),
    ("https://localhost/recipe", False),
    ("https://192.168.1.10/recipe", False),               # IP address
    ("https://[::1]/recipe", False),
    ("https://user:pass@example.com/recipe", False),      # credentials in URL
    ("https://example.com:8080/recipe", False),           # odd port
    ("https://router.local/recipe", False),
    ("https://" + "a" * 300 + ".com", False),             # too long
    ("", False),
])
def test_recipe_url_rules(url, ok):
    assert (g.validate_recipe_url(url) is None) is ok


def test_robots_txt_is_respected(monkeypatch):
    class Resp:
        status_code = 200
        text = "User-agent: *\nDisallow: /private/\n"
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    assert g.robots_allows("https://example.com/recipes/chilli")
    assert not g.robots_allows("https://example.com/private/chilli")


def test_unreadable_robots_txt_means_no(monkeypatch):
    import requests

    def boom(*a, **k):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests, "get", boom)
    assert not g.robots_allows("https://example.com/recipes/chilli")


def test_recipe_text_limits():
    assert g.validate_recipe_text("   ") is not None
    assert g.validate_recipe_text("x" * (g.MAX_RECIPE_TEXT_CHARS + 1)) is not None
    assert g.validate_recipe_text("## Soup\n### Ingredients\n1 onion") is None


def test_critical_list_parsing():
    assert g.parse_critical(" Cheese, refried beans ,,") == (["cheese", "refried beans"], None)
    assert g.parse_critical("x" * 301)[1] is not None


def test_csv_export_neutralises_spreadsheet_formulas():
    text = g.rows_to_csv([{"Item": "=HYPERLINK(\"http://evil\")", "Amount": "200 g"}])
    assert "'=HYPERLINK" in text and "200 g" in text


def test_md_escape_stops_links_and_images():
    assert g.md_escape("![x](http://e.com/a.png)") == r"\!\[x\]\(http://e\.com/a\.png\)"


def test_saved_pools_skip_bad_files(tmp_path):
    (tmp_path / "discovered_lunch").mkdir()
    (tmp_path / "discovered_lunch" / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "discovered_lunch" / "odd.json").write_text('{"title": 3}', encoding="utf-8")
    pools, warnings = g.load_saved_pools(str(tmp_path))
    assert pools["lunch"] == [] and len(warnings) == 2
    assert g.pool_shortfall(pools) == ["breakfast", "lunch", "dinner"]


def test_rows_describe_status_in_words():
    week = build_week_plan(TODAY, pools=sample_pools(), use_state=False)
    days = g.day_rows(week)
    assert len(days) == 7
    assert all(r["Status"] in ("Meets all minimums",) or r["Status"].startswith("Below target")
               for r in days)
    assert {r["Meal"] for r in g.cook_rows(week)} == {"Breakfast", "Lunch", "Dinner"}
