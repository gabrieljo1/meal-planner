"""One entry point for the command-line tools:

    python -m mealplanner plan --sample      plan a week (see plan --help)
    python -m mealplanner check FILE         healthier swaps for one pasted recipe
    python -m mealplanner discover URL       fetch recipes from a listing page
    python -m mealplanner rota --slot dinner fetch the next category in a slot's rota
    python -m mealplanner prices [refresh]   show (or refresh) the cached store prices
    python -m mealplanner fetch URL          parse one recipe page and print a summary

After `pip install .` the same commands work as `mealplanner plan ...`.
The GUI is separate: `streamlit run app.py`.
"""
import importlib
import sys

COMMANDS = {
    "plan": ("plan_day", "plan a week of meals and one shopping list"),
    "check": ("check_recipe", "suggest healthier swaps for one recipe text file"),
    "discover": ("discover", "fetch recipes from a listing page (uses the internet)"),
    "rota": ("rota", "fetch new recipes for a meal slot by rotation (uses the internet)"),
    "prices": ("store_prices", "show cached store prices, or `prices refresh` to update them"),
    "fetch": ("web_scraper", "parse one recipe URL and print a summary (uses the internet)"),
}


def usage() -> str:
    lines = ["usage: mealplanner <command> [options]", "", "commands:"]
    lines += [f"  {name:9s} {help_}" for name, (_, help_) in COMMANDS.items()]
    lines += ["", "Run `mealplanner <command> --help` for a command's options."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(usage())
        return 0
    if argv[0] not in COMMANDS:
        print(f"unknown command {argv[0]!r}\n\n{usage()}", file=sys.stderr)
        return 2
    module = importlib.import_module(f"mealplanner.{COMMANDS[argv[0]][0]}")
    sys.argv = [f"mealplanner {argv[0]}", *argv[1:]]   # each tool parses its own options
    return module.main() or 0
