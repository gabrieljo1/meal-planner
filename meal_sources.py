"""
Defines what each meal slot pulls from and whether batch-suitability is
required. Dinner keeps the existing 10-cuisine rotation (batch-suitable
required, since that's what actually gets cooked 2-3x/week and eaten
across several days). Breakfast and lunch are fresh-daily per your own
routine (topics/food.md: breakfast and lunch made fresh, only dinner
batch-cooked) — so no batch/fork requirement for those, and they pull
from RecipeTin Eats' own Breakfast / Quick-and-Easy / Salad / Soup
categories instead of cuisine categories.

HONESTY NOTE, same as everywhere else in this project: only the dinner
category URLs have actually had a recipe successfully parsed from them
(the burrito, from Mexican). The breakfast/lunch category URLs below are
taken from the same site's own nav menu, so the pages exist and the
recipes on them should carry the same schema.org/Recipe JSON-LD — but
that's an inference from "same site, same recipe-plugin," not something
that's been run yet. Expect the first breakfast/lunch rota run to be the
actual test of that assumption.
"""

SLOTS = {
    "dinner": {
        "require_batch_suitable": True,
        "state_file": "rota_state_dinner.json",
        "categories": [
            ("Mexican", "https://www.recipetineats.com/category/mexican-recipes/"),
            ("Italian", "https://www.recipetineats.com/category/italian-recipes/"),
            ("Indian", "https://www.recipetineats.com/category/indian-recipes/"),
            ("Thai", "https://www.recipetineats.com/category/cuisines/thai-recipes/"),
            ("Chinese", "https://www.recipetineats.com/category/chinese-recipes/"),
            ("Greek", "https://www.recipetineats.com/category/greek-recipes/"),
            ("Mediterranean", "https://www.recipetineats.com/category/mediterranean-recipes/"),
            ("Middle Eastern", "https://www.recipetineats.com/category/cuisines/middle-eastern-recipes/"),
            ("French", "https://www.recipetineats.com/category/french-recipes/"),
            ("South American", "https://www.recipetineats.com/category/south-american-recipes/"),
        ],
    },
    "breakfast": {
        "require_batch_suitable": False,
        "state_file": "rota_state_breakfast.json",
        "categories": [
            ("Breakfast", "https://www.recipetineats.com/category/breakfast-recipes/"),
        ],
    },
    "lunch": {
        "require_batch_suitable": False,
        "state_file": "rota_state_lunch.json",
        "categories": [
            ("Quick and Easy", "https://www.recipetineats.com/category/quick-and-easy/"),
            ("Salad Meals", "https://www.recipetineats.com/category/salad-recipes-main-course/"),
            ("Soups", "https://www.recipetineats.com/category/soup-recipes/"),
        ],
    },
}
