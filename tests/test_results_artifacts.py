"""The committed results, recomputed and cross-checked.

The CDC source files are not in the repository, so these tests do not re-run the pipeline.
They do the next most useful thing: they recompute what the artifacts contain enough
information to recompute, check the notebooks against each other where they report the same
quantity, and check that the README quotes the numbers the results actually hold.
"""

import re

import flu_season as fs

WEEKS = (8, 12, 16)


def _modeled(tiers):
    return [r for r in tiers["season_table"] if not r["excluded_from_modeling"]]


class TestTheSeasonSet:
    def test_three_seasons_are_held_out_and_nineteen_remain(self, tiers):
        rows = tiers["season_table"]
        excluded = sorted(r["season"] for r in rows if r["excluded_from_modeling"])
        assert excluded == sorted(fs.EXCLUDED_SEASONS)
        assert len(rows) == 22
        assert len(_modeled(tiers)) == 19

    def test_every_notebook_scored_the_same_nineteen_seasons(self, forecasting, regression, tiers):
        assert forecasting["eval_seasons"] == len(_modeled(tiers))
        assert regression["eval_seasons"] == len(_modeled(tiers))

    def test_the_held_out_seasons_are_the_pandemic_ones(self, tiers):
        assert fs.EXCLUDED_SEASONS == ("2008-09", "2009-10", "2020-21")


class TestTheNaiveFloors:
    def test_the_climatology_floor_recomputes_from_the_season_table(self, baselines, tiers):
        """results/04 says 1.341 and 1.617. The season peaks in results/08 must produce them."""
        actual = {r["season"]: r["peak_ili_pct"] for r in _modeled(tiers)}
        predicted = fs.loso_mean(actual)
        assert round(fs.mae(predicted, actual), 3) == baselines["A_climatology"]["ili_MAE"]
        assert round(fs.rmse(predicted, actual), 3) == baselines["A_climatology"]["ili_RMSE"]

    def test_the_running_max_floor_falls_as_the_season_is_observed(self, baselines):
        errors = [baselines[f"C_runmax_W{w}_thru_wk{fs.mmwr_week(w)}"]["ili_MAE"] for w in WEEKS]
        assert errors == sorted(errors, reverse=True)

    def test_the_two_notebooks_agree_about_the_floors(self, baselines, regression):
        """Notebook 06 re-reads 04's floors to compare against. They must still be 04's."""
        for row in regression["univariate"]:
            name = f"C_runmax_W{row['W']}_thru_wk{fs.mmwr_week(row['W'])}"
            assert row["baselineC_MAE"] == baselines[name]["ili_MAE"]
            assert row["climatology_MAE"] == baselines["A_climatology"]["ili_MAE"]


class TestTheSeverityRegression:
    def test_its_error_recomputes_from_the_per_season_errors(self, regression, features):
        """06 reports the mean; 07 reports every season. They are the same model."""
        by_week = {row["W"]: row["uni_MAE"] for row in regression["univariate"]}
        for w in WEEKS:
            season_errors = [r["cum_ili_abs_error"] for r in features["h1"]["paired_errors"] if r["W"] == w]
            assert len(season_errors) == 19
            assert round(sum(season_errors) / len(season_errors), 3) == by_week[w]

    def test_it_beats_the_historical_average_at_every_decision_week(self, regression):
        for row in regression["univariate"]:
            assert row["uni_MAE"] < row["climatology_MAE"]

    def test_but_the_running_max_beats_it_once_january_is_in(self, regression):
        """The honest limit of the headline result. If this ever flips, the README must change."""
        at_16 = next(row for row in regression["univariate"] if row["W"] == 16)
        assert at_16["baselineC_MAE"] < at_16["uni_MAE"]
        assert next(r for r in regression["severity_skill_vs_baselineC"] if r["W"] == 16)["univariate_skill"] < 0

    def test_strain_and_vaccine_coverage_add_nothing(self, regression):
        for row in regression["ridge"]:
            assert row["ridge_ili_strain_MAE"] > row["univariate_MAE"]


class TestTheNegativeResults:
    def test_no_model_lands_within_one_week_more_often_than_the_floor(self, baselines, forecasting):
        floor = max(b["pw_within1_all"] for b in baselines.values() if b["pw_within1_all"] is not None)
        for row in forecasting["metrics"]:
            assert row["pw_within1_fc"] <= floor

    def test_by_mid_january_a_third_of_seasons_have_already_peaked(self, forecasting, tiers):
        """Why the running max wins at W=16: for those seasons it is reading, not forecasting."""
        peaked = {w: sum(1 for r in _modeled(tiers) if fs.season_week(r["peak_week"]) <= w) for w in WEEKS}
        for row in forecasting["metrics"]:
            assert row["n_detection"] == peaked[row["W"]]
            assert row["n_forecast"] + row["n_detection"] == 19
        assert peaked[16] == 7

    def test_prophets_intervals_are_an_order_of_magnitude_overconfident(self, forecasting):
        for row in forecasting["prophet_calibration"]:
            assert row["nominal"] == 80.0
            assert row["empirical_coverage"] < 15.0
            assert row["verdict"] == "over-confident"

    def test_the_firewall_audit_found_no_leak(self, forecasting):
        assert forecasting["leak_flagged"] == []
        assert forecasting["skips"] == []

    def test_every_single_fit_stopped_at_its_decision_week(self, audit):
        """The claim the whole of notebook 05 rests on, checked fit by fit rather than in summary."""
        assert len(audit) == 2 * 19 * len(WEEKS)
        for record in audit:
            assert record["last_obs_sw"] <= record["W"], record
            assert record["peak_read_sw"] > record["W"], record

    def test_the_gaussian_curve_fit_is_reported_as_a_failure(self, regression):
        climatology = regression["univariate"][0]["climatology_MAE"]
        assert all(row["sev_MAE"] > climatology for row in regression["gaussian"])


class TestTheSeverityTiers:
    def test_every_tier_recomputes_from_the_published_thresholds(self, tiers):
        for row in tiers["season_table"]:
            assert fs.assign_tier(row["season_peak_max"]) == row["tier_max"]
            assert fs.tier_margin(row["season_peak_max"]) == row["tier_margin"]

    def test_the_fragile_seasons_are_the_ones_flagged(self, tiers):
        for row in tiers["season_table"]:
            variants = [row["tier_max"], row["tier_smoothed"], row["tier_gm3"]]
            assert fs.is_boundary_sensitive(row["season_peak_max"], variants) == row["tier_boundary_sensitive"]

    def test_the_holiday_artifact_moved_five_season_labels(self, tiers, readme):
        """The reason the targets are smoothed at all, recounted from the committed season table."""
        moved = [r["season"] for r in tiers["season_table"]
                 if r["season_peak_max_week"] in (51, 52, 1)
                 and r["season_peak_max_week"] != r["peak_week"]]
        assert moved == ["2003-04", "2005-06", "2012-13", "2013-14", "2019-20"]
        assert f"{len(moved)} of {len(tiers['season_table'])} seasons" in readme

    def test_the_tier_counts_match_the_season_table(self, tiers):
        counted = {}
        for row in _modeled(tiers):
            counted[row["tier_assigned"]] = counted.get(row["tier_assigned"], 0) + 1
        assert counted == tiers["tier_counts_modeling_19"]

    def test_no_season_reaches_the_top_tier(self, tiers):
        assert all(row["tier_max"] != "Very High" for row in tiers["season_table"])

    def test_the_agreement_with_cdc_is_counted_the_way_it_is_reported(self, tiers):
        table = tiers["validation"]["table"]
        overall = sum(1 for r in table if r["agrees"])
        comparable = [r for r in table if r["comparable"]]
        assert tiers["validation"]["overall"] == f"{overall}/{len(table)}"
        assert tiers["validation"]["comparable_only"] == f"{sum(1 for r in comparable if r['agrees'])}/{len(comparable)}"


class TestTheMarkdownMatchesTheJson:
    """The markdown tables are what a reader sees. They are written from the JSON, so they must agree."""

    @staticmethod
    def _numbers(text: str) -> set[str]:
        return set(re.findall(r"-?\d+\.\d+", text))

    def test_the_baseline_table(self, root, baselines):
        text = (root / "results" / "04_baseline_summary.md").read_text(encoding="utf-8")
        shown = self._numbers(text)
        for row in baselines.values():
            for key in ("ili_MAE", "ili_RMSE", "pw_MAE_all"):
                if row[key] is not None:
                    assert str(row[key]) in shown

    def test_the_regression_table(self, root, regression):
        text = (root / "results" / "06_regression_curve_summary.md").read_text(encoding="utf-8")
        shown = self._numbers(text)
        for row in regression["univariate"]:
            assert str(row["uni_MAE"]) in shown
            assert str(row["baselineC_MAE"]) in shown


class TestTheReadme:
    """Every number the front page quotes has to be a number the results hold."""

    def test_the_severity_numbers_are_quoted_as_computed(self, readme, regression, baselines):
        quoted = [f"{row['uni_MAE']:.2f}" for row in regression["univariate"]]
        quoted.append(f"{baselines['A_climatology']['ili_MAE']:.2f}")
        quoted.append(f"{baselines[f'C_runmax_W16_thru_wk{fs.mmwr_week(16)}']['ili_MAE']:.2f}")
        for number in quoted:
            assert number in readme, f"README does not quote {number}"

    def test_the_calibration_numbers_are_quoted_as_computed(self, readme, forecasting):
        coverage = [row["empirical_coverage"] for row in forecasting["prophet_calibration"]]
        assert f"{min(coverage):.1f}" in readme
        assert f"{max(coverage):.1f}" in readme

    def test_the_timing_floor_is_quoted_as_computed(self, readme, baselines):
        assert str(baselines["A_climatology"]["pw_MAE_all"]) in readme

    def test_the_picture_is_the_one_the_results_produce(self, root, baselines, regression, forecasting):
        import sys

        sys.path.insert(0, str(root / "tools"))
        from make_readme_chart import OUT, load  # noqa: PLC0415

        assert OUT.exists(), "run python tools/make_readme_chart.py"
        series = load()
        assert series["univariate"] == [row["uni_MAE"] for row in regression["univariate"]]
        assert series["climatology"][0] == baselines["A_climatology"]["ili_MAE"]
        prophet = [r["ili_MAE_all19"] for r in forecasting["metrics"] if r["model"] == "Prophet"]
        assert series["prophet"] == prophet
