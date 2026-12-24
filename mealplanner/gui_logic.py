"""
Everything the GUI (app.py) needs that isn't drawing widgets: input checks,
loading recipe pools, and turning planner output into plain table rows.
Kept separate from app.py so it can be unit-tested without Streamlit.

Safety rules this module enforces for the GUI:
  - every number is checked against a sane range here, not only by the
    widget (the widget limits are a convenience, these are the rule)
  - pasted text and URLs have length caps
  - only https recipe URLs on a public host name are fetched, and only if
    the site's robots.txt allows it
  - text from recipes is untrusted: app.py shows it in tables or as plain
    text, never as HTML, and md_escape() is used where Streamlit would
    otherwise read it as Markdown
"""
import csv
import glob
import io
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta
from urllib import robotparser
from urllib.parse import urlparse

from .paths import DATA_DIR

HERE = DATA_DIR   # where discovered_<slot>/ folders are
SLOTS = ("breakfast", "lunch", "dinner")

# input limits (the planner itself has no upper bounds)
MIN_WEIGHT_KG, MAX_WEIGHT_KG = 35.0, 250.0
MIN_DAYS, MAX_DAYS = 1, 14
MIN_BLOCK_DAYS, MAX_BLOCK_DAYS = 1, 7
MAX_START_OFFSET_DAYS = 366
MAX_RECIPE_TEXT_CHARS = 20_000
MAX_URL_CHARS = 300
MAX_CRITICAL_CHARS = 300
USER_AGENT = "meal-planner-engine/0.1"   # same honest name the scrapers use


@dataclass
class PlanSettings:
    start: date
    days: int
    weight_kg: float
    breakfast_days: int
    lunch_days: int
    dinner_days: int
    whole_batches: bool = False

    def block_days(self) -> dict[str, int]:
        return {"breakfast": self.breakfast_days, "lunch": self.lunch_days, "dinner": self.dinner_days}


def validate_settings(s: PlanSettings, today: date | None = None) -> list[str]:
    """Plain-English problems with the settings; an empty list means OK."""
    today = today or date.today()
    errors = []
    if not isinstance(s.days, int) or not MIN_DAYS <= s.days <= MAX_DAYS:
        errors.append(f"Days to plan must be a whole number from {MIN_DAYS} to {MAX_DAYS}.")
    try:
        weight = float(s.weight_kg)
    except (TypeError, ValueError):
        weight = float("nan")
    if not MIN_WEIGHT_KG <= weight <= MAX_WEIGHT_KG:   # also catches NaN
        errors.append(f"Bodyweight must be between {MIN_WEIGHT_KG:.0f} and {MAX_WEIGHT_KG:.0f} kg.")
    for label, v in (("breakfast", s.breakfast_days), ("lunch", s.lunch_days), ("dinner", s.dinner_days)):
        if not isinstance(v, int) or not MIN_BLOCK_DAYS <= v <= MAX_BLOCK_DAYS:
            errors.append(f"Days in a row for {label} must be from {MIN_BLOCK_DAYS} to {MAX_BLOCK_DAYS}.")
    if not isinstance(s.start, date) or abs((s.start - today).days) > MAX_START_OFFSET_DAYS:
        errors.append("Start date must be within a year of today.")
    return errors


# --- recipe pools ---------------------------------------------------------

def load_saved_pools(base_dir: str = HERE) -> tuple[dict[str, list[dict]], list[str]]:
    """Recipes already fetched into discovered_<slot>/ folders, read only:
    the GUI never starts a fetch on its own. Returns (pools, warnings);
    files that aren't valid recipe JSON are skipped with a warning."""
    pools: dict[str, list[dict]] = {}
    warnings = []
    for slot in SLOTS:
        docs, titles = [], set()
        for path in sorted(glob.glob(os.path.join(base_dir, f"discovered_{slot}", "*.json"))):
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
            except (OSError, ValueError) as e:
                warnings.append(f"Skipped {os.path.basename(path)}: {type(e).__name__}")
                continue
            if not _looks_like_recipe(doc):
                warnings.append(f"Skipped {os.path.basename(path)}: not a recipe file")
                continue
            if doc["title"] in titles:
                continue
            titles.add(doc["title"])
            docs.append(doc)
        pools[slot] = docs
    return pools, warnings


def _looks_like_recipe(doc) -> bool:
    return (isinstance(doc, dict) and isinstance(doc.get("title"), str)
            and isinstance(doc.get("ingredients"), list) and isinstance(doc.get("macros"), dict))


def pool_shortfall(pools: dict[str, list[dict]]) -> list[str]:
    """Slots with no recipes at all (the planner can't start without one)."""
    return [slot for slot in SLOTS if not pools.get(slot)]


# --- turning planner output into rows ------------------------------------

def cook_rows(week: dict) -> list[dict]:
    rows = []
    for r in week["cook"]:
        spec = ", ".join(f"{s} (this recipe only)" if one else s for s, one in r["specialty"]) or "none"
        rows.append({"Meal": r["slot"].capitalize(), "Days": r["span"], "Recipe": r["title"],
                     "How much": r["how"], "Ingredients": r["n_ingredients"], "Specialty items": spec})
    return rows


def day_status(result: dict) -> str:
    """Status in words, so it never relies on colour alone."""
    p = result.get("pct_of_target")
    if p is None:
        return "No targets (bodyweight missing)"
    short = [k for k in ("protein", "fibre", "fat") if p[k] < 100]
    if short:
        return "Below target: " + ", ".join(short)
    return "Meets all minimums"


def day_rows(week: dict) -> list[dict]:
    rows = []
    for r in week["results"]:
        d = date.fromisoformat(r["date"])
        p = r.get("pct_of_target") or {}
        rows.append({
            "Day": d.strftime("%a %d %b"),
            "Breakfast": r["meals"]["breakfast"], "Lunch": r["meals"]["lunch"], "Dinner": r["meals"]["dinner"],
            "Sides": ", ".join(r["sides"]) or "none",
            "kcal": int(round(r["totals"].calories)),
            "Protein %": _pct(p.get("protein")), "Fibre %": _pct(p.get("fibre")), "Fat %": _pct(p.get("fat")),
            "Fermented food": "yes" if r["fermented_food_present"] else "no",
            "Status": day_status(r),
        })
    return rows


DAY_TARGET_COLUMNS = ("Day", "kcal", "Protein %", "Fibre %", "Fat %", "Fermented food", "Status")
DAY_MEAL_COLUMNS = ("Day", "Breakfast", "Lunch", "Dinner", "Sides")


def pick_columns(rows: list[dict], columns) -> list[dict]:
    return [{c: r[c] for c in columns} for r in rows]


def _pct(v) -> str:
    return "n/a" if v is None else f"{v:.0f}%"


def shopping_rows(shop: dict, prices: dict, store: str, fmt_amount, price_label) -> list[dict]:
    return [{"Amount": f"{fmt_amount(line['amount'], line['unit'])} {line['unit']}", "Item": line["name"],
             "Price": price_label(line, prices, store), "Why this shop": line["reason"]}
            for line in shop["lines"] if line["store"] == store]


def rows_to_csv(rows: list[dict]) -> str:
    """CSV text for a download. Cells that a spreadsheet would run as a
    formula (=, +, -, @ first) get a leading apostrophe."""
    if not rows:
        return ""
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]))
    w.writeheader()
    for row in rows:
        w.writerow({k: _csv_safe(v) for k, v in row.items()})
    return out.getvalue()


def _csv_safe(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def md_escape(text: str) -> str:
    """Escape Markdown so recipe text shows as typed, not as links or images."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", str(text))


# --- "check a recipe" inputs ------------------------------------------------

def validate_recipe_text(text: str) -> str | None:
    if not text or not text.strip():
        return "Paste some recipe text first."
    if len(text) > MAX_RECIPE_TEXT_CHARS:
        return f"That's too long: please paste at most {MAX_RECIPE_TEXT_CHARS:,} characters."
    return None


def parse_critical(text: str) -> tuple[list[str], str | None]:
    """Comma-separated ingredient names to keep as written."""
    if len(text or "") > MAX_CRITICAL_CHARS:
        return [], f"Keep the list under {MAX_CRITICAL_CHARS} characters."
    return [p.strip().lower() for p in (text or "").split(",") if p.strip()], None


def validate_recipe_url(url: str) -> str | None:
    """None if the URL is safe to fetch, else the reason it isn't."""
    url = (url or "").strip()
    if not url:
        return "Enter a recipe URL first."
    if len(url) > MAX_URL_CHARS:
        return f"That URL is too long (limit {MAX_URL_CHARS} characters)."
    p = urlparse(url)
    if p.scheme != "https":
        return "Only https:// recipe links are fetched."
    host = (p.hostname or "").lower()
    if not host or "." not in host or p.username or p.password:
        return "That doesn't look like a public website address."
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return "Local or internal addresses aren't fetched."
    try:
        ipaddress.ip_address(host)
        return "Use the site's name, not an IP address."
    except ValueError:
        pass
    if p.port not in (None, 443):
        return "Only the standard https port is allowed."
    return None


def robots_allows(url: str, user_agent: str = USER_AGENT, timeout: float = 10.0) -> bool:
    """True if the site's robots.txt lets this tool fetch the page. A site
    whose robots.txt can't be read is treated as a no."""
    p = urlparse(url)
    rp = robotparser.RobotFileParser()
    try:
        import requests
        r = requests.get(f"https://{p.netloc}/robots.txt", headers={"User-Agent": user_agent}, timeout=timeout)
    except Exception:
        return False
    if r.status_code in (401, 403):
        return False
    if r.status_code >= 400:   # no robots.txt: nothing is disallowed
        return True
    rp.parse(r.text.splitlines())
    return rp.can_fetch(user_agent, url)


def default_start(today: date | None = None) -> date:
    return today or date.today()


def date_bounds(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    return today - timedelta(days=MAX_START_OFFSET_DAYS), today + timedelta(days=MAX_START_OFFSET_DAYS)
