"""The committed results, recomputed from each other.

These tests run nothing but arithmetic. They recompute what the files in results/ contain
enough information to recompute, and check that notebooks reporting the same quantity agree.
"""

import re

import numpy as np

import flu_season as fs

WEEKS = fs.DECISION_WEEKS


def modeled(tiers):
    return [r for r in tiers["season_table"] if not r["excluded_from_modeling"]]


def runmax(W):
    return f"C_runmax_W{W}_thru_wk{fs.sw_to_week(W)}"


def regression_errors(features, W, seasons=None):
    """What the severity regression missed in each season, from notebook 07."""
    rows = [r for r in features["h1"]["paired_errors"] if r["W"] == W]
    return [r["cum_ili_abs_error"] for r in rows if seasons is None or r["season"] in seasons]


class TestTheSeasonSet:
    def test_three_seasons_are_held_out_and_nineteen_remain(self, tiers):
        rows = tiers["season_table"]
        assert {r["season"] for r in rows if r["excluded_from_modeling"]} == fs.EXCLUDED
        assert len(rows) == 22 and len(modeled(tiers)) == 19

    def test_every_notebook_scored_the_same_nineteen(self, forecasting, regression, features, tiers):
        assert forecasting["eval_seasons"] == regression["eval_seasons"] == 19
        for W in WEEKS:
            assert {r["season"] for r in features["h1"]["paired_errors"] if r["W"] == W} \
                == {r["season"] for r in modeled(tiers)}


class TestTheNaiveRules:
    def test_the_historical_average_recomputes_from_the_season_peaks(self, baselines, tiers):
        peaks = np.array([r["peak_ili_pct"] for r in modeled(tiers)])
        average_of_the_others = [np.delete(peaks, i).mean() for i in range(len(peaks))]
        assert round(fs.mae(average_of_the_others, peaks), 3) == baselines["A_climatology"]["ili_MAE"]
        assert round(fs.rmse(average_of_the_others, peaks), 3) == baselines["A_climatology"]["ili_RMSE"]

    def test_the_highest_week_so_far_gets_better_as_the_season_goes_on(self, baselines):
        errors = [baselines[runmax(W)]["ili_MAE"] for W in WEEKS]
        assert errors == sorted(errors, reverse=True)

    def test_notebook_06_compares_against_the_rules_of_notebook_04(self, baselines, regression):
        for row in regression["univariate"]:
            assert row["baselineC_MAE"] == baselines[runmax(row["W"])]["ili_MAE"]
            assert row["climatology_MAE"] == baselines["A_climatology"]["ili_MAE"]


class TestTheSeverityRegression:
    def test_notebooks_06_and_07_report_the_same_model(self, regression, features):
        """06 gives the average miss, 07 the miss of every season."""
        for row in regression["univariate"]:
            errors = regression_errors(features, row["W"])
            assert len(errors) == 19
            assert round(sum(errors) / 19, 3) == row["uni_MAE"]

    def test_it_beats_the_historical_average_at_every_decision_week(self, regression):
        assert all(row["uni_MAE"] < row["climatology_MAE"] for row in regression["univariate"])

    def test_the_highest_week_so_far_beats_it_in_mid_january(self, regression):
        """The limit of the headline result. If this ever flips, the README has to change."""
        ahead = {row["W"]: row["uni_MAE"] < row["baselineC_MAE"] for row in regression["univariate"]}
        assert ahead == {8: True, 12: True, 16: False}

    def test_strain_makes_it_worse(self, regression):
        assert all(row["ridge_ili_strain_MAE"] > row["univariate_MAE"] for row in regression["ridge"])

    def test_strain_and_vaccine_coverage_make_it_worse_on_the_same_14_seasons(self, regression, features):
        """Coverage exists for 14 seasons only, so the fair rival is the regression on those 14."""
        seasons = regression["vax_subset_seasons"]
        assert len(seasons) == 14
        for row in regression["ridge"]:
            assert row["ridge_ili_strain_vax_MAE"] > np.mean(regression_errors(features, row["W"], seasons))


class TestArimaAndProphet:
    def test_every_single_fit_stopped_at_its_decision_week(self, audit):
        """The leakage claim, fit by fit and not in summary."""
        assert len(audit) == 2 * 19 * len(WEEKS)
        for record in audit:
            assert record["last_obs_sw"] <= record["W"] < record["peak_read_sw"], record

    def test_the_open_seasons_are_those_whose_peak_was_still_to_come(self, forecasting, tiers):
        for row in forecasting["metrics"]:
            still_open = sum(1 for r in modeled(tiers) if fs.sw(r["peak_week"]) > row["W"])
            assert row["n_forecast"] == still_open and row["n_detection"] == 19 - still_open

    def test_no_model_finds_the_week_more_often_than_the_best_naive_rule(self, baselines, forecasting):
        best = max(b["pw_within1_all"] for b in baselines.values() if b["pw_within1_all"] is not None)
        assert all(row["pw_within1_fc"] <= best for row in forecasting["metrics"])

    def test_the_coverage_of_prophets_ranges_recounts_from_the_audit(self, audit, forecasting, survivorship):
        for row, split in zip(forecasting["prophet_calibration"], survivorship["prophet_interval_split"],
                              strict=True):
            fits = [r for r in audit if r["model"] == "Prophet" and r["W"] == row["W"] and r["status"] == "forecast"]
            inside = sum(r["pi_lo"] <= r["true_ili"] <= r["pi_hi"] for r in fits)
            below = sum(r["true_ili"] < r["pi_lo"] for r in fits)
            assert (len(fits), inside, below) == (split["n"], split["inside"], split["below"])
            assert round(100 * inside / len(fits), 1) == row["empirical_coverage"]

    def test_no_run_was_skipped_or_flagged(self, forecasting):
        assert forecasting["leak_flagged"] == [] and forecasting["skips"] == []


class TestTheOtherModels:
    def test_the_gaussian_curve_is_worse_than_the_historical_average(self, regression):
        average = regression["univariate"][0]["climatology_MAE"]
        assert all(row["sev_MAE"] > average for row in regression["gaussian"])

    def test_the_classifiers_edge_recomputes_from_its_predictions(self, classifier):
        """The paired bootstrap of notebook 08 again: 20,000 redraws of the 19 seasons, same seed."""
        def macro_f1(true, predicted, counts):
            scores = []
            for label in classifier["classes"]:
                hits = counts @ ((true == label) & (predicted == label))
                named = counts @ (true == label).astype(int) + counts @ (predicted == label).astype(int)
                scores.append(np.divide(2 * hits, named, out=np.zeros(len(counts)), where=named > 0))
            return np.mean(scores, axis=0)

        for W, run in classifier["primary_realtime"].items():
            rows = list(run["predictions"].values())
            true, forest, line = (np.array([r[k] for r in rows]) for k in ("true", "RF", "B3"))
            draws = np.random.default_rng(42).integers(0, len(rows), size=(20000, len(rows)))
            counts = np.stack([(draws == i).sum(axis=1) for i in range(len(rows))], axis=1)
            edge = macro_f1(true, forest, counts) - macro_f1(true, line, counts)
            low, high = np.percentile(edge, [2.5, 97.5])
            assert [round(low, 4), round(high, 4)] == run["paired_rf_minus_b3"]["ci95"]
            assert (low <= 0 <= high) == run["paired_rf_minus_b3"]["includes_zero"] == (W != "8")


class TestTheSeverityTiers:
    def test_every_tier_recomputes_from_the_published_thresholds(self, tiers):
        for row in tiers["season_table"]:
            assert fs.tier_of(row["season_peak_max"]) == row["tier_max"]
            assert fs.tier_margin(row["season_peak_max"]) == row["tier_margin"]
            variants = {fs.tier_of(row[k]) for k in ("season_peak_max", "peak_ili_pct", "season_peak_gm3")}
            fragile = row["tier_margin"] < fs.BOUNDARY_MARGIN or len(variants) > 1
            assert fragile == row["tier_boundary_sensitive"]

    def test_the_margin_that_makes_a_tier_fragile_is_the_one_the_plan_fixed(self, root):
        """No season lies between 0.2 and 0.3, so the table alone could not tell a wrong margin."""
        plan = next(root.rglob("PLAN-severity-tiers.md")).read_text(encoding="utf-8")
        assert fs.BOUNDARY_MARGIN == 0.30 and "0.30" in plan

    def test_the_holiday_spike_set_the_raw_peak_in_five_seasons(self, tiers):
        moved = [r["season"] for r in tiers["season_table"]
                 if r["season_peak_max_week"] in fs.HOLIDAY_WEEKS and r["season_peak_max_week"] != r["peak_week"]]
        assert moved == ["2003-04", "2005-06", "2012-13", "2013-14", "2019-20"]

    def test_the_agreement_with_the_cdc_is_counted_the_way_it_is_reported(self, tiers):
        table = tiers["validation"]["table"]
        comparable = [r for r in table if r["comparable"]]
        assert tiers["validation"]["overall"] == f"{sum(r['agrees'] for r in table)}/{len(table)}"
        assert tiers["validation"]["comparable_only"] == f"{sum(r['agrees'] for r in comparable)}/{len(comparable)}"


class TestTheMarkdownMatchesTheJson:
    """People read the markdown tables, the code reads the JSON. They must say the same."""

    @staticmethod
    def numbers(root, name):
        return set(re.findall(r"-?\d+\.\d+", (root / "results" / name).read_text(encoding="utf-8")))

    def test_the_table_of_naive_rules(self, root, baselines):
        shown = self.numbers(root, "04_baseline_summary.md")
        for row in baselines.values():
            assert {str(row[k]) for k in ("ili_MAE", "ili_RMSE", "pw_MAE_all") if row[k] is not None} <= shown

    def test_the_table_of_the_regression(self, root, regression):
        shown = self.numbers(root, "06_regression_curve_summary.md")
        for row in regression["univariate"]:
            assert {str(row["uni_MAE"]), str(row["baselineC_MAE"])} <= shown
