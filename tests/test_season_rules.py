"""The rules in src/flu_season.py, on data small enough to check by hand."""

import numpy as np
import pandas as pd
import pytest

import flu_season as fs


def one_season(values, start=2018):
    """Weekly rows of one season, from a list that starts at week 40."""
    last = 53 if len(values) == 53 else 52
    weeks = [(start, w) for w in range(40, last + 1)] + [(start + 1, w) for w in range(1, 40)]
    d = pd.DataFrame(weeks[:len(values)], columns=["YEAR", "WEEK"])
    d[fs.ILI] = [float(v) for v in values]
    return fs._with_season(d)


class TestSeasonCalendar:
    @pytest.mark.parametrize("year, week, season", [
        (2018, 40, "2018-19"), (2018, 52, "2018-19"), (2019, 1, "2018-19"), (2019, 39, "2018-19"),
        (2019, 40, "2019-20"), (2014, 53, "2014-15"), (2009, 40, "2009-10"),
    ])
    def test_a_season_runs_from_week_40_to_week_39(self, year, week, season):
        assert fs.season_of(year, week)[0] == season

    def test_season_weeks_run_across_new_year_without_a_gap(self):
        weeks = [*range(40, 53), *range(1, 40)]
        assert [fs.sw(w) for w in weeks] == list(range(1, 53))
        assert [fs.sw_to_week(s) for s in range(1, 53)] == weeks

    def test_weeks_53_and_1_share_a_season_week(self):
        """A choice, not an accident: it keeps week 5 at the same place in every season."""
        assert fs.sw(53) == fs.sw(1) == 14

    def test_a_cut_off_season_is_not_complete(self):
        full = one_season([1.0] * 52)
        assert fs.complete_seasons(full) == ["2018-19"]
        assert fs.complete_seasons(full.iloc[1:]) == []   # starts in week 41
        assert fs.complete_seasons(full.iloc[:-1]) == []  # stops in week 38


class TestTargets:
    """The peak is the maximum of a 3-week mean, so that one odd week around New Year cannot set it."""

    @staticmethod
    def spiky():
        """A season that really peaks in week 7, with one reporting spike in week 52."""
        values = [1 + 4 * np.exp(-((i - 19) ** 2) / 30) for i in range(52)]
        values[12] = 6.0
        return one_season(values)

    def test_the_spike_sets_the_raw_peak_but_not_the_target(self):
        t = fs.season_targets(self.spiky()).iloc[0]
        assert t["peak_week_raw"] == 52 and t["peak_ili_pct_raw"] == 6.0
        assert t["peak_week"] == 7
        assert t["holiday_shift"] and t["peak_week_smoothing_sensitive"]

    def test_the_height_is_the_mean_of_three_weeks(self):
        values = [1.0] * 52
        values[20:23] = [2.0, 9.0, 4.0]
        t = fs.season_targets(one_season(values)).iloc[0]
        assert t["peak_ili_pct"] == 5.0
        assert t["peak_week"] == 9 and t["sw_true"] == 22

    def test_a_shift_outside_the_holidays_is_not_called_a_holiday_shift(self):
        values = [1.0] * 52
        values[20:24] = [5.0, 4.9, 4.9, 1.0]
        t = fs.season_targets(one_season(values)).iloc[0]
        assert t["peak_week_smoothing_sensitive"] and not t["holiday_shift"]

    def test_a_flat_top_is_flagged_as_fragile(self):
        clear = [1.0] * 52
        clear[18:25] = [2, 3, 4, 5, 4, 3, 2]
        flat = [1.0] * 52
        flat[18:25] = [2, 5, 5.1, 5, 4.9, 4.9, 4]
        assert not fs.season_targets(one_season(clear)).iloc[0]["fragile_peak_week"]
        assert fs.season_targets(one_season(flat)).iloc[0]["fragile_peak_week"]


class TestTheFirewall:
    """Whoever stands at week W may see weeks 1 to W. The one rule that everything rests on."""

    season = one_season(range(1, 53))  # rises to the end, so any later week would show

    def test_through_week_stops_at_w(self):
        assert list(fs.through_week(self.season, "2018-19", 12)[fs.ILI]) == list(range(1, 13))

    def test_the_features_of_a_rising_season(self):
        assert fs.cumulative_ili(self.season, "2018-19", 4) == 1 + 2 + 3 + 4
        assert fs.ili_lags(self.season, "2018-19", 12) == [12, 11, 10, 9]
        assert fs.peak_so_far(self.season, "2018-19", 12) == (12, 12)

    @pytest.mark.parametrize("feature", [fs.cumulative_ili, fs.ili_lags, fs.peak_so_far])
    @pytest.mark.parametrize("W", fs.DECISION_WEEKS)
    def test_no_feature_notices_when_the_future_is_wrecked(self, feature, W):
        wrecked = fs.wreck_after(self.season, W, [fs.ILI])
        assert wrecked[fs.ILI].max() == 1_000_000
        assert feature(wrecked, "2018-19", W) == feature(self.season, "2018-19", W)

    def test_the_sabotage_exposes_a_feature_that_looks_one_week_ahead(self):
        wrecked = fs.wreck_after(self.season, 12, [fs.ILI])
        for feature in (fs.cumulative_ili, fs.ili_lags, fs.peak_so_far):
            assert feature(wrecked, "2018-19", 13) != feature(self.season, "2018-19", 13)

    def test_the_sabotage_exposes_a_strain_that_looks_one_week_ahead(self):
        strains = self.season.assign(**{"A(H1N1)": 1, "A(H3N2)": 9, "B": 2})
        wrecked = fs.wreck_after(strains, 12, fs.STRAINS)
        assert fs.dominant_strain(wrecked, "2018-19", 12) == fs.dominant_strain(strains, "2018-19", 12) == "A(H3N2)"
        assert fs.dominant_strain(wrecked, "2018-19", 13) != "A(H3N2)"

    def test_ties_go_to_the_first_week(self):
        assert fs.peak_so_far(one_season([1, 5, 2, 5, 1]), "2018-19", 5) == (2, 5)

    def test_in_a_53_week_year_the_lag_at_new_year_is_week_1(self):
        long = one_season(range(1, 54), start=2014)
        assert fs.ili_lags(long, "2014-15", 14, n=3) == [15, 13, 12]  # week 1, then 52, 51


class TestTheModels:
    def test_the_line_never_sees_the_season_it_predicts(self):
        x, y = np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 4.0, 6.0, 100.0])
        assert fs.loso_line(x, y)[3] == pytest.approx(8.0)  # what the other three say, not 100

    def test_ridge_without_penalty_is_least_squares_and_with_a_huge_one_is_the_mean(self):
        X, y = np.array([[1.0], [2.0], [3.0], [5.0]]), np.array([3.0, 5.0, 7.0, 11.0])
        assert fs.ridge_pred(fs.ridge_fit(X, y, 0.0), np.array([[4.0]]))[0] == pytest.approx(9.0)
        assert fs.ridge_pred(fs.ridge_fit(X, y, 1e12), np.array([[4.0]]))[0] == pytest.approx(y.mean())

    def test_the_two_errors_weigh_one_big_miss_differently(self):
        assert fs.mae([4, 0, 0, 0], [0, 0, 0, 0]) == 1.0
        assert fs.rmse([4, 0, 0, 0], [0, 0, 0, 0]) == 2.0


class TestSeverityTiers:
    def test_the_thresholds_are_the_published_ones(self):
        assert fs.CDC_ILI_IT == {"IT50": 4.4, "IT90": 6.6, "IT98": 8.6}

    @pytest.mark.parametrize("peak, tier", [
        (2.3, "Low"), (4.39, "Low"), (4.4, "Moderate"), (6.59, "Moderate"), (6.6, "High"), (8.59, "High"),
        (8.6, "Very High"), (float("nan"), None),
    ])
    def test_a_season_on_a_threshold_gets_the_higher_tier(self, peak, tier):
        assert fs.tier_of(peak) == tier

    def test_the_margin_is_the_distance_to_the_nearest_threshold(self):
        assert fs.tier_margin(4.552) == 0.152
        assert fs.tier_margin(7.628) == 0.972


def test_missing_values_become_empty_cells_in_a_table():
    table = fs.to_md(pd.DataFrame({"model": ["a", "b"], "error": [1.5, np.nan]}))
    assert table == "| model | error |\n| --- | --- |\n| a | 1.5 |\n| b |  |"
