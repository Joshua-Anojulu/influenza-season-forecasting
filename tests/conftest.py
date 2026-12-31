import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _load(name: str):
    return json.loads((ROOT / "results" / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def baselines() -> dict:
    """results/04: the naive floors, keyed by baseline name."""
    return {row["baseline"]: row for row in _load("04_baseline_summary.json")}


@pytest.fixture(scope="session")
def forecasting() -> dict:
    """results/05: ARIMA and Prophet under the firewall."""
    return _load("05_forecasting_summary.json")


@pytest.fixture(scope="session")
def regression() -> dict:
    """results/06: the univariate severity regression, the ridge and the Gaussian."""
    return _load("06_regression_curve_summary.json")


@pytest.fixture(scope="session")
def features() -> dict:
    """results/07: the template features, H1 and the per-season paired errors."""
    return _load("07_features_summary.json")


@pytest.fixture(scope="session")
def audit() -> list:
    """results/05: one record per model fit, with the week it was cut off at."""
    return _load("05_audit.json")


@pytest.fixture(scope="session")
def tiers() -> dict:
    """results/08: the CDC-anchored severity tiers and the per-season table."""
    return _load("08_tier_validation.json")


@pytest.fixture(scope="session")
def readme() -> str:
    """The front page, as a reader sees it."""
    return (ROOT / "README.md").read_text(encoding="utf-8")
