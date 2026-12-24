import pytest

from mealplanner import diet_tracker, plan_day, store_prices


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every test runs offline: any attempt at a web request fails loudly."""
    import requests

    def refuse(*args, **kwargs):
        raise AssertionError(f"test tried to make a web request: {args[:1]}")

    monkeypatch.setattr(requests, "get", refuse)
    monkeypatch.setattr(requests.Session, "request", refuse)


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    """Point every state/cache file at a temp folder, so tests never read or
    change the real daily log, batch state or price cache."""
    monkeypatch.setattr(diet_tracker, "DAILY_LOG_PATH", str(tmp_path / "daily_log.json"))
    monkeypatch.setattr(diet_tracker, "DIVERSITY_STATE_PATH", str(tmp_path / "diversity_state.json"))
    monkeypatch.setattr(plan_day, "DINNER_BATCH_STATE_PATH", str(tmp_path / "dinner_batch_state.json"))
    monkeypatch.setattr(plan_day, "WEEKLY_PLAN_PATH", str(tmp_path / "weekly_plan.json"))
    monkeypatch.setattr(store_prices, "CACHE_PATH", str(tmp_path / "store_prices.json"))
    monkeypatch.setattr(store_prices, "MANUAL_PATH", str(tmp_path / "manual_prices.json"))
    monkeypatch.setenv("SECOND_BRAIN_RECIPES", str(tmp_path / "second_brain"))   # never the real recipes
    return tmp_path
