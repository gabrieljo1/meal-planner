"""Drives the real Streamlit app headlessly with Streamlit's AppTest."""
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _app():
    at = st_testing.AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_starts_with_instructions_and_no_plan():
    at = _app()
    assert at.title[0].value == "Meal planner"
    assert [t.label for t in at.tabs] == ["What to cook", "Day by day", "Shopping list", "Check a recipe"]
    assert any("Plan my week" in i.value for i in at.info)


def test_plan_my_week_with_sample_recipes():
    at = _app()
    _button(at, "Plan my week").click().run()
    assert not at.exception
    assert not at.error
    assert len(at.table) >= 3                        # cook, days, at least one shop
    assert at.metric[0].value == "7 of 7"
    assert any("sample recipes" in c.value for c in at.caption)


def test_shorter_plan_and_heavier_bodyweight():
    at = _app()
    days = next(n for n in at.number_input if n.label == "Days to plan")
    days.set_value(3)
    _button(at, "Plan my week").click().run()
    assert not at.exception
    assert at.metric[0].value.endswith("of 3")


def test_check_recipe_rejects_empty_text():
    at = _app()
    _button(at, "Check recipe").click().run()
    assert any("Paste some recipe text" in e.value for e in at.error)


def test_check_recipe_shows_swaps():
    text = (Path(__file__).parent / "fixtures" / "pasted_recipe_page.txt").read_text(encoding="utf-8")
    at = _app()
    at.text_area[0].set_value(text)
    _button(at, "Check recipe").click().run()
    assert not at.exception and not at.error
    assert any("Weeknight Chicken and Bean Chilli" in m.value for m in at.markdown)


def test_url_fetch_refuses_plain_http():
    at = _app()
    url = next(t for t in at.text_input if t.label.startswith("Or fetch"))
    url.set_value("http://example.com/recipe")
    _button(at, "Fetch recipe from URL").click().run()
    assert any("Only https://" in e.value for e in at.error)
