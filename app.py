"""
Meal planner GUI: a local Streamlit app over the same planner the CLI uses.

    streamlit run app.py

It runs on this computer only (.streamlit/config.toml binds it to
localhost). Sample mode needs no internet. Nothing is fetched unless you
tick "live prices" or press "Fetch recipe from URL", and nothing is saved
unless you tick "Remember this plan".
"""

import streamlit as st

from mealplanner import config, second_brain, store_split
from mealplanner import gui_logic as g
from mealplanner.engine import apply_substitutions
from mealplanner.fork_and_shop import build_shopping_list, propose_fork_variants
from mealplanner.plan_day import _fmt_amount, build_week_plan, price_label, price_shopping_list
from mealplanner.sample_recipes import sample_pools
from mealplanner.targets import compare_to_targets
from mealplanner.text_parser import parse_recipe_text

st.set_page_config(page_title="Meal planner", page_icon=":material/restaurant:", layout="wide")

SAMPLE, SAVED = "Sample recipes (works offline)", "My saved recipes (discovered_ folders)"
SECOND_BRAIN = "Second brain recipes (saved from videos)"


def sidebar_settings():
    with st.sidebar:
        st.header("Plan settings")
        with st.form("settings"):
            source = st.radio("Recipes to plan from", (SAMPLE, SAVED, SECOND_BRAIN),
                              help="Sample recipes ship with the app. Saved recipes are the ones the "
                                   "command-line tools fetched into discovered_breakfast/, _lunch/ and _dinner/. "
                                   "Second brain recipes are read from your vault's Recipes folder.")
            lo, hi = g.date_bounds()
            start = st.date_input("First day", value=g.default_start(), min_value=lo, max_value=hi,
                                  format="DD/MM/YYYY")
            days = st.number_input("Days to plan", min_value=g.MIN_DAYS, max_value=g.MAX_DAYS, value=7, step=1)
            weight = st.number_input("Bodyweight (kg)", min_value=g.MIN_WEIGHT_KG, max_value=g.MAX_WEIGHT_KG,
                                     value=float(config.WEIGHT_KG or 75), step=0.5,
                                     help="Protein and fat targets scale with this. It isn't saved anywhere.")
            st.markdown("**Eat the same recipe for this many days in a row**")
            b_days = st.number_input("Breakfast", g.MIN_BLOCK_DAYS, g.MAX_BLOCK_DAYS, 3, step=1)
            l_days = st.number_input("Lunch", g.MIN_BLOCK_DAYS, g.MAX_BLOCK_DAYS, 3, step=1)
            d_days = st.number_input("Dinner", g.MIN_BLOCK_DAYS, g.MAX_BLOCK_DAYS, 3, step=1)
            whole = st.checkbox("Shop for whole recipes",
                                help="Off: each recipe is scaled to the servings you'll eat. "
                                     "On: buy enough to cook the full batch.")
            live_prices = st.checkbox("Look up live prices (uses the internet)",
                                      help="Reads Sainsbury's and Asda prices from trolley.co.uk: about two "
                                           "polite requests per item, cached for a week. Off: cached prices only.")
            remember = st.checkbox("Remember this plan (not for sample recipes)",
                                   help="Logs the planned days, so next week's plan won't repeat these "
                                        "recipes. Off: a preview that doesn't read or change your history.")
            submitted = st.form_submit_button("Plan my week", type="primary", width="stretch")
    settings = g.PlanSettings(start=start, days=int(days), weight_kg=float(weight), breakfast_days=int(b_days),
                              lunch_days=int(l_days), dinner_days=int(d_days), whole_batches=whole)
    return submitted, source, settings, live_prices, remember


def make_plan(source, settings, live_prices, remember):
    errors = g.validate_settings(settings)
    if errors:
        for e in errors:
            st.error(e)
        return
    use_state = source != SAMPLE and remember
    own = None
    if source == SAMPLE:
        pools = sample_pools()
    elif source == SECOND_BRAIN:
        pools, own = second_brain.plan_pools(use_state)
    else:
        pools, warnings = g.load_saved_pools()
        for w in warnings:
            st.warning(w)
        empty = g.pool_shortfall(pools)
        if empty:
            st.error(f"No saved {', '.join(empty)} recipes yet. Fetch some with the command-line tools "
                     f"(see the README), or plan from the sample recipes.")
            return
    try:
        with st.spinner("Planning..."):
            week = build_week_plan(settings.start, settings.days, settings.block_days(), settings.whole_batches,
                                   settings.weight_kg, pools=pools, use_state=use_state)
        with st.spinner("Pricing the shopping list..." if live_prices else "Reading cached prices..."):
            prices, shop = price_shopping_list(week["shopping_list"], refresh=live_prices)
    except RuntimeError as e:   # the planner's own "not enough recipes" message
        st.error(str(e))
        return
    st.session_state["result"] = {"week": week, "prices": prices, "shop": shop, "source": source,
                                  "saved": use_state, "live_prices": live_prices, "second_brain": own}


def show_second_brain(own):
    for w in own["warnings"]:
        st.warning(g.md_escape(w))
    if own["notes"]:
        st.info("\n\n".join(g.md_escape(n) for n in own["notes"]))
    if own["left_out"]:
        st.markdown("#### Left out of the plan")
        st.write("These second brain recipes are incomplete. Fill in the gaps in their .json files to use them.")
        st.table(own["left_out"], hide_index=True, alt="Recipes left out and what each one is missing")


def show_cook(week):
    st.subheader(f"What to cook, {week['start']:%a %d %b} to {week['end']:%a %d %b}")
    st.table(g.cook_rows(week), hide_index=True, alt="Recipes to cook, by meal and days")
    if week["estimated"]:
        st.caption("Macros for these recipes weren't published, so they're estimated from the ingredient "
                   "table (a lower bound): " + ", ".join(week["estimated"]))


def show_days(week):
    n = len(week["results"])
    c1, c2, c3 = st.columns(3)
    c1.metric("Days meeting every minimum", f"{week['days_met']} of {n}")
    c2.metric("Days with a fermented food", f"{week['fermented_days']} of {n}")
    c3.metric("Different plant foods", week["n_plants"], help="Target: 25 to 30 a week")
    rows = g.day_rows(week)
    st.markdown("#### Against your targets")
    st.table(g.pick_columns(rows, g.DAY_TARGET_COLUMNS), hide_index=True,
             alt="Each day's calories and percentage of each target")
    st.markdown("#### Meals")
    st.table(g.pick_columns(rows, g.DAY_MEAL_COLUMNS), hide_index=True, alt="Each day's meals and sides")
    st.caption("Percentages are of the daily minimum for protein and fat (from your bodyweight) and of 30 g fibre.")


def show_shopping(res):
    shop, prices = res["shop"], res["prices"]
    st.subheader("Shopping list")
    st.write("Everything the plan needs. Skip whatever you already have in.")
    st.caption(f"Price data: {store_split.tier_summary(shop, prices)}. [c] the same product priced at both "
               f"shops; [c~] each shop's cheapest listed product (an estimate); [d] your own price table.")
    all_rows = []
    for store in (store_split.SAINSBURYS, store_split.ASDA):
        rows = g.shopping_rows(shop, prices, store, _fmt_amount, price_label)
        st.markdown(f"#### {store_split.STORE_LABEL[store]}: {len(rows)} items")
        if rows:
            st.table(rows, hide_index=True, alt=f"Shopping list for {store_split.STORE_LABEL[store]}")
        else:
            st.write("Nothing from here this week.")
        all_rows += [{"Shop": store_split.STORE_LABEL[store], **r} for r in rows]
    if shop["asda_moved_to_sainsburys"]:
        st.info(f"No Asda order this week: the delivery part came to about £{shop['asda_basket_est']:.2f}, under "
                f"Asda's £{store_split.ASDA_MIN_BASKET:.0f} minimum, so everything is on the Sainsbury's list.")
    st.download_button("Download shopping list (CSV)", g.rows_to_csv(all_rows),
                       file_name=f"shopping-list-{res['week']['start']:%Y-%m-%d}.csv", mime="text/csv")


def show_recipe_check(weight_kg: float):
    st.subheader("Check a recipe")
    st.write("Paste a recipe's text to see healthier swaps, the change in macros and a shopping list. "
             "Nothing is saved.")
    with st.form("check_text"):
        text = st.text_area("Recipe text", height=240, max_chars=g.MAX_RECIPE_TEXT_CHARS,
                            placeholder="Paste the page text, including the Ingredients and Instructions headings")
        critical = st.text_input("Keep these ingredients as written (comma-separated, optional)",
                                 max_chars=g.MAX_CRITICAL_CHARS, placeholder="e.g. cheese, refried beans")
        go_text = st.form_submit_button("Check recipe")
    with st.form("check_url"):
        url = st.text_input("Or fetch a recipe page (https only)", max_chars=g.MAX_URL_CHARS,
                            help="Reads the page's schema.org recipe data. Checks the site's robots.txt first.")
        go_url = st.form_submit_button("Fetch recipe from URL")

    recipe = None
    if go_text:
        err = g.validate_recipe_text(text)
        if err:
            st.error(err)
        else:
            recipe = parse_recipe_text(text)
            if not recipe.ingredients:
                st.error("No ingredients found. Make sure the text includes an \"Ingredients\" heading.")
                recipe = None
    if go_url:
        err = g.validate_recipe_url(url)
        if err:
            st.error(err)
        else:
            url = url.strip()
            with st.spinner("Checking robots.txt and fetching..."):
                if not g.robots_allows(url):
                    st.error("That site's robots.txt doesn't allow this tool to fetch the page, "
                             "or it couldn't be read. Paste the page text instead.")
                else:
                    try:
                        from mealplanner.web_scraper import fetch_recipe_from_url
                        recipe = fetch_recipe_from_url(url)
                    except Exception as e:   # network trouble or a page with no recipe data
                        st.error(f"Couldn't read a recipe from that page ({type(e).__name__}). "
                                 f"Paste the page text instead.")
    if recipe is None:
        return

    crit, err = g.parse_critical(critical if go_text else "")
    if err:
        st.error(err)
        return
    for ing in recipe.ingredients:
        if ing.name.lower() in crit:
            ing.flavour_critical = True
    report = apply_substitutions(recipe)

    st.markdown(f"#### {g.md_escape(recipe.title)} (serves {recipe.servings})")
    c = report["classification"]
    st.write(f"Batch-cook friendly: {'yes' if c['batch_suitable'] else 'no'}. "
             f"Can be split into two versions: {'yes' if c['forkable'] else 'no'}.")
    if report["applied"]:
        st.table([{"Swap": a["from"], "For": a["to"], "Flavour risk": a["flavour_risk"], "Why": a["reason"]}
                  for a in report["applied"]], hide_index=True, alt="Suggested ingredient swaps")
    else:
        st.write("No swaps suggested.")
    if report["skipped"]:
        st.table([{"Kept as written": n, "Reason": why} for n, why in report["skipped"]], hide_index=True,
                 alt="Ingredients kept as written")
    b, adj = report["baseline_per_serving"], report["adjusted_per_serving"]
    st.table([{"Per serving": label, "Before": round(getattr(b, f), 1), "After swaps": round(getattr(adj, f), 1)}
              for label, f in (("kcal", "calories"), ("Protein (g)", "protein_g"), ("Fibre (g)", "fibre_g"),
                               ("Fat (g)", "fat_g"), ("Carbs (g)", "carbs_g"))],
             hide_index=True, alt="Macros per serving before and after swaps")
    if report.get("estimated_fields"):
        st.caption(f"Not all macros were published; some are estimated from ingredients "
                   f"({report['estimate_coverage']}).")
    t = compare_to_targets(adj, weight_kg)["this_serving"]
    st.write(f"One serving gives {t['protein_pct_of_min']:.0f}% of your daily protein minimum, "
             f"{t['fibre_pct_of_daily']:.0f}% of your fibre and {t['fat_pct_of_min']:.0f}% of your fat minimum.")
    variants = propose_fork_variants(recipe)
    if variants:
        st.table([{"Half": v.label, "Change": v.swap_in, "Why": v.reason} for v in variants], hide_index=True,
                 alt="Ways to split the batch into two versions")
    st.text(build_shopping_list(recipe, report, extra_items=[]))


def main():
    st.title("Meal planner")
    st.write("Plans a week of batch-cooked meals against protein, fibre and fat targets, then builds one "
             "shopping list split between Sainsbury's and Asda.")
    submitted, source, settings, live_prices, remember = sidebar_settings()
    if submitted:
        make_plan(source, settings, live_prices, remember)

    res = st.session_state.get("result")
    tab_cook, tab_days, tab_shop, tab_check = st.tabs(["What to cook", "Day by day", "Shopping list",
                                                       "Check a recipe"])
    if res is None:
        msg = "Choose your settings in the sidebar and press **Plan my week**. The sample recipes work offline."
        for tab in (tab_cook, tab_days, tab_shop):
            tab.info(msg)
    else:
        with tab_cook:
            if res["source"] == SAMPLE:
                st.caption("Planned from the sample recipes that come with the app. Nothing was saved.")
            elif res["saved"]:
                st.caption("This plan was saved to your daily log.")
            else:
                st.caption("Preview only: your history wasn't read or changed.")
            show_cook(res["week"])
            if res["second_brain"]:
                show_second_brain(res["second_brain"])
        with tab_days:
            show_days(res["week"])
        with tab_shop:
            show_shopping(res)
    with tab_check:
        show_recipe_check(settings.weight_kg)


main()
