import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import dry_run  # noqa: E402
import invented_cdc  # noqa: E402


def pytest_addoption(parser):
    parser.addoption("--notebooks", action="store_true",
                     help="run all eight notebooks on invented data (about half a minute), not only the three quick ones")


def _load(name: str):
    return json.loads((ROOT / "results" / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def baselines() -> dict:
    """results/04: the naive rules, keyed by name."""
    return {row["baseline"]: row for row in _load("04_baseline_summary.json")}


@pytest.fixture(scope="session")
def forecasting() -> dict:
    """results/05: ARIMA and Prophet."""
    return _load("05_forecasting_summary.json")


@pytest.fixture(scope="session")
def audit() -> list:
    """results/05: one record per model fit, with the week it was cut off at."""
    return _load("05_audit.json")


@pytest.fixture(scope="session")
def survivorship() -> dict:
    """results/05: how Prophet's ranges miss, and how many seasons ARIMA drops with their mean peak."""
    return _load("05_survivorship.json")


@pytest.fixture(scope="session")
def regression() -> dict:
    """results/06: the severity regression, the ridge and the Gaussian."""
    return _load("06_regression_curve_summary.json")


@pytest.fixture(scope="session")
def features() -> dict:
    """results/07: the feature panels, the recent-weeks hypothesis, the error of every season."""
    return _load("07_features_summary.json")


@pytest.fixture(scope="session")
def tiers() -> dict:
    """results/08: the severity tiers and the table of seasons."""
    return _load("08_tier_validation.json")


@pytest.fixture(scope="session")
def classifier() -> dict:
    """results/08: the three-class classifier."""
    return _load("08_severity_classifier.json")


@pytest.fixture(scope="session")
def invented(tmp_path_factory) -> Path:
    """A data/raw folder with invented CDC files."""
    folder = tmp_path_factory.mktemp("invented")
    invented_cdc.write_all(folder)
    return folder


@pytest.fixture(scope="session")
def dry(request, tmp_path_factory) -> Path:
    """A throw-away copy of the project in which the notebooks have really run, on invented data."""
    everything = request.config.getoption("--notebooks")
    copy = dry_run.make_copy(tmp_path_factory.mktemp("dry") / "copy")
    dry_run.run(copy, None if everything else ["02", "04", "06"])
    return copy
