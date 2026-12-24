from mealplanner.nutrition_db import macros_for, resolve_name


def test_canonical_names_with_brackets_resolve_to_themselves():
    # regression: brackets were stripped before the lookup, so the table's
    # own key "red capsicum (bell pepper)" was unknown and had no macros
    assert resolve_name("red capsicum (bell pepper)") == "red capsicum (bell pepper)"
    assert resolve_name("Courgette (Zucchini), raw") == "courgette (zucchini), raw"
    assert macros_for("red capsicum (bell pepper)", 100, "g").calories == 31


def test_aliases_and_plurals():
    assert resolve_name("capsicum") == "red capsicum (bell pepper)"
    assert resolve_name("garlic cloves") == "garlic"
    assert resolve_name("Greek yogurt") == "greek yoghurt, full fat"


def test_macros_scale_with_amount():
    m = macros_for("chicken breast, raw", 200, "g")
    assert m.protein_g == 62.0
    assert round(m.calories) == 330


def test_unknown_unit_or_ingredient_gives_none():
    assert macros_for("chicken breast, raw", 2, "handful") is None
    assert macros_for("unobtainium", 100, "g") is None
