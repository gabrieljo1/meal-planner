# Meal Planner

A week-ahead meal planner that picks batch-cooked recipes to hit protein, fibre, fat and plant-diversity targets, then builds one shopping list split between Sainsbury's and Asda. It runs on your own computer, either as a small local web app or from the command line.

## Demo

![What to cook: the week's recipes by meal and day](docs/gui-what-to-cook.jpg)

![Day by day: each day against the protein, fibre and fat minimums](docs/gui-day-by-day.jpg)

Both screenshots show the GUI planning from the built-in sample recipes (21 Dec 2026). A full command-line run is in [docs/sample-week.txt](docs/sample-week.txt).

## The problem

Hitting nutrition targets (at least 1.8 g/kg protein, 30 g fibre, 0.8 g/kg fat and 25–30 plant foods a week) while cooking realistically, meaning the same recipe for 2–3 days and one shop a week, is a constraint problem that's tedious to do by hand. This tool picks the recipes, adds simple sides to close any gap, and prices the shopping.

## How it works

```mermaid
flowchart TD
    S[Sample recipes\nsample_recipes.py] --> P
    V[Second brain recipes\nsecond_brain.py] --> C2[Check for gaps, then the same\nsubstitutions and macro estimates]
    C2 --> P
    A[Recipe discovery\ndiscover.py, rota.py] --> B[Parse schema.org JSON-LD\nweb_scraper.py]
    B --> C[Ingredient substitutions\nengine.py]
    C --> D[Batch-suitability check\nbatch_classifier.py]
    D --> E[discovered_slot/ JSON store]
    E --> P[build_week_plan\nplan_day.py]
    P --> G{Score recipe combos\nprotein · fibre · fat · plants}
    G --> H[Pick sides to close gaps\nsides.py]
    H --> J[Shopping list\nstore_prices.py + store_split.py]
    J --> CLI[Command line\npython -m mealplanner]
    J --> GUI[Local GUI\napp.py]
```

The planner scores every combination of breakfast, lunch and dinner candidates with a linear cost over macro shortfalls, fat overage, fermented-food presence and plant-food diversity. Sides (yoghurt, nuts, pulses) are added after recipe selection to close any remaining protein or fibre gap, so a recipe's one-off specialty ingredients can't be "undone" by a side dish.

All the logic lives in the `mealplanner/` package (`app.py` at the top level is only the GUI). `build_week_plan()` returns the plan as plain data. The command line prints it and the GUI shows it in tables, so both use exactly the same logic.

## Results

From `python -m mealplanner plan --sample --start 2027-01-04` (run 21 Dec 2026, bodyweight 75 kg, default 3-day batches), output in [docs/sample-week.txt](docs/sample-week.txt):

| Measure | Result |
|---|---|
| Days meeting every minimum (protein, fibre, fat) | 7 of 7 |
| Days with a fermented food | 7 of 7 |
| Distinct plant foods in the week | 25 (target 25–30) |
| Recipes to cook | 9 (3 per meal, eaten 3+2+2 days) |

Caveats: the 18 sample recipes were written for this repo and are fairly balanced to begin with, and their macros are estimated from the project's own ingredient table rather than published figures. The run is deterministic, so you should get the same numbers. Prices show as "no price" because the sample run makes no web requests.

Tests: 88 pytest tests, all offline (run `pytest`). They cover the parser, substitutions, nutrition lookups, the week planner, the shopping list, the second brain recipes (with made-up ones), the GUI's input checks, and the GUI itself through Streamlit's AppTest.

## Tech stack

| Component | Tool |
|-----------|------|
| GUI | Streamlit, running locally on `localhost` |
| Recipe parsing | `beautifulsoup4` + schema.org/Recipe JSON-LD |
| Nutrition data | Hand-checked ingredient table (`nutrition_db.py`) |
| Price data | `trolley.co.uk` /explore/ category pages (no API key) |
| Tests and lint | pytest, Streamlit AppTest, ruff, GitHub Actions |
| Language | Python 3.12+ |

## Setup and run

You need Python 3.12 or newer. No API keys or accounts.

**Download:** on GitHub, press **Code → Download ZIP** and unzip it, or `git clone https://github.com/gabrieljo1/meal-planner`.

**Start the GUI (easiest):**

- Windows: double-click `run_gui.bat`
- macOS or Linux: run `./run_gui.sh`

The first run creates a `.venv` folder and installs the requirements, then opens the app at <http://localhost:8501>. To do it by hand:

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

In the app, pick **Sample recipes** and press **Plan my week**. The **Check a recipe** tab takes pasted recipe text (or an https link) and suggests healthier swaps.

**Command line:**

```bash
python -m mealplanner                          # list the commands
python -m mealplanner plan --sample            # plan a week from the sample recipes, offline, nothing saved
python -m mealplanner plan                     # plan from your own fetched recipes (below)
python -m mealplanner plan --days 1            # today only
python -m mealplanner plan --weight-kg 80      # override bodyweight for targets
python -m mealplanner check tests/fixtures/pasted_recipe_page.txt   # check one recipe's swaps
python -m mealplanner prices                   # show cached store prices
```

`pip install .` also installs a `mealplanner` command, so `mealplanner plan --sample` works from any folder. The planner keeps its runtime files (daily log, price cache, fetched recipes) in the project folder; set `MEALPLANNER_DATA` to keep them somewhere else.

To build your own recipe pool from a listing page (this fetches from the web, politely):

```bash
python -m mealplanner discover https://www.recipetineats.com/category/breakfast/ --limit 10 --out-dir discovered_breakfast
python -m mealplanner rota --slot dinner       # or let the rota pick categories for you
```

**Second brain recipes:** the app can also plan from recipes saved from videos into an Obsidian vault. Pick **Second brain recipes** in the sidebar. They're read from `SecondBrain/Recipes` in your home folder, or from the folder in the `SECOND_BRAIN_RECIPES` environment variable. Each recipe is one `.json` file:

```json
{
  "title": "Bean bowl",
  "meal": "lunch",
  "servings": 2,
  "ingredients": [{"name": "black beans", "amount": 240, "unit": "g"}],
  "method": ["Warm the beans"],
  "macros_per_serving": {"calories": 400, "protein": null, "carbs": null, "fat": null, "fibre": null},
  "source_url": "https://www.example.com/bean-bowl"
}
```

- Units are `g`, `kg`, `oz`, `lb`, `ml`, `l`, `tsp`, `tbsp`, `cup` and `each`. Stated macros are kept, and any that are `null` are estimated from the ingredients.
- These recipes are always used first. If a meal has fewer than 3, it's topped up to 3 from your fetched recipes, or from the samples if there are none, and the app says so.
- A recipe with no title, meal, servings or ingredients, or with an ingredient that has no amount, is left out and listed with what's missing. Only salt, pepper and water can go without an amount, and they're then left off the shopping list.
- The files are read in place and never copied here.

Fetched recipes stay on your computer (the `discovered_*` folders are git-ignored) and aren't redistributed. Edit `mealplanner/config.py` to set your default bodyweight.

**Tests:**

```bash
pip install -r requirements-dev.txt
pytest
ruff check .
```

## Safety and privacy

- The GUI only listens on `localhost` (set in `.streamlit/config.toml`), so other devices can't open it, and Streamlit's usage statistics are switched off.
- It makes no web requests unless you tick **Look up live prices** or press **Fetch recipe from URL**. Nothing is written to your history unless you tick **Remember this plan**.
- Inputs are checked twice: by the widget limits and again in `mealplanner/gui_logic.py` (bodyweight 35–250 kg, 1–14 days, 1–7 days per batch, pasted text up to 20,000 characters).
- URL fetching accepts only `https://` links to a public host name (no IP addresses, `localhost`, odd ports or credentials in the URL), and checks the site's `robots.txt` first.
- Second brain recipe files are treated as untrusted too: file size, text length and every number are checked, and characters that would render as Markdown (links, or images loaded from the web) are removed.
- Recipe text from the web is treated as untrusted. It's shown as plain text or in tables, never as HTML, and the CSV download neutralises cells a spreadsheet would run as formulas.

## Engineering notes

### Bug: canonical names with brackets didn't resolve
`resolve_name()` stripped brackets before looking a name up, so the table's own keys "red capsicum (bell pepper)" and "courgette (zucchini), raw" were unknown and added no macros or plant-diversity credit. Fixed by checking the plain name first (regression test in `tests/test_nutrition.py`).

### Bug: link-scan limit too low for real category pages
The original `find_recipe_links(listing_url, limit=N)` passed `limit` straight to the page scan, so a per-run limit of 1 stopped after the first 1–3 links, which are always sitewide nav items. Fix: scan up to 200 links, then apply `limit` to the filtered candidates.

### Bug: HowToSection nesting dropped instructions
Some sites nest recipe steps inside `HowToSection` → `itemListElement` rather than a flat `HowToStep` list, and the parser silently dropped them. `_flatten_instructions()` now descends into sections and prefixes the section name onto the first nested step.

### Asda pricing: three approaches that failed, one that works
- **Asda direct (requests)**: HTTP 403 Cloudflare block.
- **Playwright headless**: Cloudflare blocks headless browsers; one visible-browser search worked, then 403 on the next. Getting round bot detection isn't something this project does.
- **trolley.co.uk** (used): product pages carry per-store price rows for Sainsbury's and Asda in plain HTML. It uses `/explore/<category>` pages, not `/search/`, which `robots.txt` disallows (checked 21 Dec 2026), with one polite request per item, cached for 7 days.

### Specialty-ingredient penalty
Recipes with rare one-off ingredients (miso paste, tahini, fish sauce) are penalised unless another recipe in the same week shares that ingredient, so the planner prefers combinations that spread specialty shopping across the week.

### Dinner batch carry-over
A dinner batch still in progress from a previous plan fills the first dinner block of the new plan without shopping for it again (`dinner_batch_state.json`).

## Limitations

- Macros for sample recipes, and for fetched recipes that don't publish them, are estimates from a hand-made ingredient table (a lower bound when an ingredient is missing). This is a planning aid, not dietary advice.
- `web_scraper.py` has been used against RecipeTin Eats pages. Sites that add their JSON-LD with JavaScript after the page loads need the paste-text route instead.
- The command-line discovery tools (`discover.py`, `rota.py`) don't check `robots.txt` themselves yet; the GUI's URL fetch does. RecipeTin Eats' `robots.txt` allows general user agents (checked 21 Dec 2026).
- `store_prices.py` depends on trolley.co.uk's HTML, so a redesign there would break pricing.
- The GUI is a single-user local app with no login. It isn't meant to be hosted.
- `run_gui.bat` was tested on Windows 11. `run_gui.sh` hasn't been tried on macOS or Linux yet.
- Accessibility: the app uses labelled widgets, real tables with descriptions, and status in words rather than colour, and it works with the keyboard alone (checked by hand). It hasn't been tested with a screen reader, and Streamlit's own number-input +/− buttons are announced only as "Increment" and "Decrement".

## Roadmap

- `robots.txt` checks in the command-line discovery tools.
- Let the GUI fetch a category of recipes, with the same politeness limits as the CLI.

## Licence

MIT. See [LICENSE](LICENSE).

Parts of this project, including the GUI and the test suite, were built with help from Claude, an AI coding assistant.
