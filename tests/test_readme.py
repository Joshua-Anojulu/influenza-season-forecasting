"""The front page. Every decimal and every "N of M" on it comes from a result file, and this is where
that is checked. Bare whole numbers are not covered; see test_there_is_no_number_whose_source_is_not_checked_here."""

import re
from math import ceil, floor
from statistics import median

import matplotlib
import numpy as np
import pytest

import flu_season as fs
import make_readme_charts as charts


@pytest.fixture(scope="module")
def page(root):
    """The README as one line of text, without its code blocks."""
    text = re.sub(r"```.*?```", " ", (root / "README.md").read_text(encoding="utf-8"), flags=re.S)
    return re.sub(r"\s+", " ", text)


@pytest.fixture(scope="module")
def sentences(baselines, forecasting, audit, survivorship, regression, features, tiers, classifier):
    """What the page has to say, filled in from the results."""
    average = baselines["A_climatology"]
    line = [row["uni_MAE"] for row in regression["univariate"]]
    strain = [row["ridge_ili_strain_MAE"] for row in regression["ridge"]]
    lags = [row["lags_MAE"] for row in features["h1"]["summary"]]
    highest = [baselines[f"C_runmax_W{W}_thru_wk{fs.sw_to_week(W)}"] for W in fs.DECISION_WEEKS]
    prophet = [row["ili_MAE_all19"] for row in forecasting["metrics"] if row["model"] == "Prophet"]
    coverage = [row["empirical_coverage"] for row in forecasting["prophet_calibration"]]
    december = survivorship["prophet_interval_split"][1]
    arima = survivorship["arima_defined_subset"][2]
    wide = next(r for r in features["panel_performance"] if r["panel"] == "B" and r["W"] == 16)
    peaked = next(r for r in forecasting["metrics"] if r["W"] == 16)["n_detection"]
    ranges = charts.prophet_ranges()
    weeks = [average["pw_MAE_all"], baselines["B_persistence"]["pw_MAE_all"], highest[2]["pw_MAE_all"]]
    within = max(b["pw_within1_all"] for b in baselines.values() if b["pw_within1_all"])
    spiked = sum(r["season_peak_max_week"] in fs.HOLIDAY_WEEKS and r["season_peak_max_week"] != r["peak_week"]
                 for r in tiers["season_table"])
    all_agree = tiers["validation"]["overall"].split("/")
    comparable = tiers["validation"]["comparable_only"].split("/")
    edge = classifier["primary_realtime"]["8"]["paired_rf_minus_b3"]["ci95"][0]
    seasons, modeled = len(tiers["season_table"]), regression["eval_seasons"]
    worst_weeks = [r["season_peak_max"] for r in tiers["season_table"]]
    nominal = forecasting["prophet_calibration"][0]["nominal"]

    return [
        f"In the worst week of a season, between {floor(min(worst_weeks))}% and {ceil(max(worst_weeks))}% of all "
        f"doctor visits are for flu-like illness.",
        f"misses the height of the peak by {line[1]:.2f} percentage points of doctor visits on average. Always "
        f"guessing the historical average misses by {average['ili_MAE']:.2f}.",
        f"beats my model with {highest[2]['ili_MAE']:.2f} against {line[2]:.2f}.",
        f"My model goes from {line[0]:.2f} to {line[1]:.2f} to {line[2]:.2f}. The highest week so far starts at "
        f"{highest[0]['ili_MAE']:.2f}, falls steeply and ends just below my model at {highest[2]['ili_MAE']:.2f}. "
        f"Guessing the historical average is a flat dashed line at {average['ili_MAE']:.2f}. Prophet, a ready-made "
        f"model, stays near {median(prophet):.1f}.",
        f"In mid January {peaked} of the {modeled} seasons have already peaked.",
        f"Its {nominal:.0f}% range for the height of the peak should catch about {nominal / 10:.0f} of 10 real peaks. "
        f"It caught between {min(coverage)}% and {max(coverage)}% of them",
        f"In late December {december['below']} of {december['n']} seasons peaked below the range, and the median gap "
        f"was {december['below_gap_median']:.2f} points.",
        f"For each of {len(ranges)} seasons a blue bar",
        f"the dots are spread from {ranges[0]['true']:.1f}% to {ranges[-1]['true']:.1f}%.",
        f"misses by {line[0]:.2f}, {line[1]:.2f} and {line[2]:.2f} points in late November, late December and mid "
        f"January, against {average['ili_MAE']:.2f} for the historical average.",
        f"made it worse every time ({strain[0]:.2f}, {strain[1]:.2f}, {strain[2]:.2f})",
        f"which exists for {len(regression['vax_subset_seasons'])} seasons.",
        f"better in late November ({lags[0]:.2f}) and worse after that ({lags[1]:.2f}, {lags[2]:.2f})",
        f"for example {wide['MAE']:.2f} in mid January. But that one puts {wide['model_columns']} columns on "
        f"{wide['n']} seasons",
        f"The best simple rules miss it by {min(weeks):.1f} to {max(weeks):.1f} weeks and land within one week of it "
        f"in at most {within:.0f}% of seasons.",
        f"{arima['arima_pw_MAE']:.1f} weeks off against {arima['baselineC_pw_MAE']:.1f} for the highest week so far. "
        f"But it only names a week in {arima['n_defined']} of the {arima['n_forecast']} seasons that are still open, "
        f"and the {arima['n_ambiguous']} it leaves out have a higher mean peak, "
        f"{arima['dropped_mean_true_ili']:.2f} against {arima['kept_mean_true_ili']:.2f}.",
        f"on the same {arima['n_defined']} seasons its lead is {arima['edge_vs_climatology']:.2f} weeks.",
        "({}, {} and {}% of visits)".format(*fs.CDC_ILI_IT.values()),
        "own label in {} of {} seasons, and in {} of {} without the 2009".format(*all_agree, *comparable),
        f"in late November it starts at {edge:+.3f}.",
        f"In {spiked} of {seasons} seasons that one week was the raw maximum",
        f"each of the {len(audit)} fits has seen",
        f"Of {seasons} complete seasons, {modeled} are modeled.",
        f"the {average['ili_MAE']:.2f} of the historical average",
        f"There are {modeled} seasons to learn from.",
    ]


def test_every_number_is_the_one_the_results_hold(page, sentences):
    for sentence in sentences:
        assert sentence in page, f"the README does not say: {sentence}"


def test_there_is_no_number_whose_source_is_not_checked_here(page, sentences):
    """A new decimal or "N of M" on the page needs a sentence above, or this fails. A bare whole number passes."""
    rest = page.split("## Background")[0]
    for sentence in sentences:
        rest = rest.replace(sentence, " ")
    rest = re.sub(r"\]\([^)]*\)", "]", rest)  # link targets
    loose = re.findall(r"[-+]?\d+\.\d+%?|\d+%|\b\d+ of (?:the )?\d+\b", rest)
    assert sorted(loose) == ["7%", "7.5%"], "the first of the two charts' ranges is checked below"


def test_where_most_of_prophets_ranges_sit(page):
    assert "Most bars sit between 7% and 7.5% of doctor visits" in page
    ranges = charts.prophet_ranges()
    assert sum(6.95 <= r["low"] and r["high"] <= 7.55 for r in ranges) > len(ranges) / 2
    assert [r["season"] for r in ranges if r["hit"]] == ["2017-18"]
    assert {r["season"] for r in ranges if r["high"] < r["true"]} == {"2007-08", "2024-25"}


def test_the_claims_without_a_number(page, audit, survivorship, classifier):
    prophet = [r for r in audit if r["model"] == "Prophet"]
    assert f"Prophet names the last week of the season in all {len(prophet)} fits" in page
    assert {r["peak_read_sw"] for r in prophet} == {52}
    arima = survivorship["arima_defined_subset"][2]
    assert arima["dropped_mean_true_ili"] > arima["kept_mean_true_ili"]
    assert "includes zero in late December and mid January" in page
    assert all(classifier["primary_realtime"][W]["paired_rf_minus_b3"]["includes_zero"] for W in ("12", "16"))


def test_every_link_leads_somewhere(root):
    for name in ("README.md", "START_HERE.md"):
        for target in re.findall(r"\]\(([^)#]+)\)", (root / name).read_text(encoding="utf-8")):
            if not target.startswith("http"):
                assert (root / target).exists(), f"{name} links to {target}"


@pytest.mark.parametrize("name", charts.CHARTS)
def test_the_pictures_are_the_ones_the_results_give(root, tmp_path, name):
    pinned = re.search(r"matplotlib==(\S+)", (root / "requirements.txt").read_text()).group(1)
    if matplotlib.__version__ != pinned:
        pytest.skip(f"drawn with matplotlib {pinned}, this is {matplotlib.__version__}")
    import matplotlib.pyplot as plt

    charts.CHARTS[name](tmp_path / name)
    drawn, committed = plt.imread(tmp_path / name), plt.imread(root / "docs" / name)
    assert drawn.shape == committed.shape, "run python tools/make_readme_charts.py"
    assert np.abs(drawn - committed).mean() < 0.002, "run python tools/make_readme_charts.py"
