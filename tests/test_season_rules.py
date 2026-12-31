"""The decisions that would quietly change every number if they broke.

Season boundaries, the smoothed peak target, the decision-week cutoff, and the tier
thresholds. Each test states the rule it guards in its own name.
"""

import pytest

import flu_season as fs


class TestSeasonCalendar:
    def test_week_40_starts_the_season_named_after_that_year(self):
        assert fs.season_of(2018, 40) == ("2018-19", 2018)

    def test_weeks_before_40_belong_to_the_season_that_started_last_year(self):
        assert fs.season_of(2019, 39) == ("2018-19", 2018)
        assert fs.season_of(2019, 1) == ("2018-19", 2018)

    def test_week_39_and_week_40_of_the_same_year_are_different_seasons(self):
        assert fs.season_of(2019, 39)[0] != fs.season_of(2019, 40)[0]

    def test_a_53_week_year_stays_in_its_season(self):
        assert fs.season_of(2014, 53) == ("2014-15", 2014)

    def test_season_week_runs_1_to_52_without_a_gap_at_new_year(self):
        assert fs.season_week(40) == 1
        assert fs.season_week(52) == 13
        assert fs.season_week(1) == 14
        assert fs.season_week(39) == 52

    def test_season_week_round_trips(self):
        for week in list(range(40, 53)) + list(range(1, 40)):
            assert fs.mmwr_week(fs.season_week(week)) == week

    def test_a_season_missing_its_first_or_last_week_is_incomplete(self):
        full = [(2018, w) for w in range(40, 53)] + [(2019, w) for w in range(1, 40)]
        assert fs.is_complete_season(full, 2018)
        assert not fs.is_complete_season(full[1:], 2018)   # starts at week 41
        assert not fs.is_complete_season(full[:-1], 2018)  # stops at week 38


class TestPeakTarget:
    """Notebook 02 defines the targets on a 3-week centered mean, to disarm the holiday spike."""

    @staticmethod
    def _season_with_holiday_spike():
        """A season peaking in February, plus one reporting spike in week 52."""
        weeks = list(range(40, 53)) + list(range(1, 40))
        values = []
        for w in weeks:
            sw = fs.season_week(w)
            values.append(round(1.0 + 3.0 * pow(2.718281828, -((sw - 20) ** 2) / 60.0), 3))
        values[weeks.index(52)] = 6.0  # the artifact: one week, far above its neighbours
        return weeks, values

    def test_the_raw_peak_sits_on_the_holiday_spike(self):
        weeks, values = self._season_with_holiday_spike()
        assert fs.peak_raw(weeks, values)[0] == 52

    def test_smoothing_moves_the_peak_off_the_holiday_spike(self):
        weeks, values = self._season_with_holiday_spike()
        assert fs.peak_on_smoothed(weeks, values, 3)[0] != 52

    def test_that_shift_is_flagged_as_a_holiday_shift(self):
        weeks, values = self._season_with_holiday_spike()
        raw_week = fs.peak_raw(weeks, values)[0]
        smoothed_week = fs.peak_on_smoothed(weeks, values, 3)[0]
        assert fs.is_holiday_shift(raw_week, smoothed_week)

    def test_a_peak_that_does_not_move_is_not_a_holiday_shift(self):
        assert not fs.is_holiday_shift(raw_week=52, smoothed_week=52)
        assert not fs.is_holiday_shift(raw_week=6, smoothed_week=7)

    def test_the_smoothed_peak_is_a_mean_of_three_weeks(self):
        weeks = [40, 41, 42, 43, 44]
        values = [1.0, 2.0, 9.0, 2.0, 1.0]
        assert fs.peak_on_smoothed(weeks, values, 3) == (42, round(13 / 3, 3))

    def test_ties_go_to_the_earlier_week(self):
        weeks = [40, 41, 42, 43, 44, 45, 46]
        values = [1.0, 5.0, 1.0, 1.0, 1.0, 5.0, 1.0]
        assert fs.peak_on_smoothed(weeks, values, 3)[0] == 41


class TestDecisionWeekFirewall:
    """Standing at week W, a model may only see weeks 1 to W. This is the project's one hard rule."""

    @staticmethod
    def _season():
        weeks = list(range(40, 53)) + list(range(1, 40))
        season_weeks = [fs.season_week(w) for w in weeks]
        values = [float(sw) for sw in season_weeks]  # rises all season, so later weeks are larger
        return season_weeks, values

    def test_nothing_after_the_decision_week_is_visible(self):
        season_weeks, values = self._season()
        assert fs.through_week(season_weeks, values, 12) == [float(sw) for sw in range(1, 13)]

    def test_a_later_spike_cannot_change_what_week_12_sees(self):
        season_weeks, values = self._season()
        before = fs.running_max(season_weeks, values, 12), fs.cumulative(season_weeks, values, 12)
        values[season_weeks.index(30)] = 99.0
        after = fs.running_max(season_weeks, values, 12), fs.cumulative(season_weeks, values, 12)
        assert before == after

    def test_the_running_max_baseline_is_the_highest_week_seen_so_far(self):
        season_weeks = [1, 2, 3, 4]
        values = [1.0, 4.0, 2.0, 9.0]
        assert fs.running_max(season_weeks, values, 3) == 4.0

    def test_the_cumulative_feature_adds_up_the_weeks_seen_so_far(self):
        season_weeks = [1, 2, 3, 4]
        values = [1.0, 4.0, 2.0, 9.0]
        assert fs.cumulative(season_weeks, values, 3) == 7.0

    def test_asking_before_the_season_starts_is_an_error_not_a_guess(self):
        with pytest.raises(ValueError):
            fs.running_max([5, 6], [1.0, 2.0], 4)


class TestLeaveOneSeasonOut:
    def test_a_season_is_never_in_its_own_training_mean(self):
        values = {"a": 0.0, "b": 10.0, "c": 20.0}
        assert fs.loso_mean(values) == {"a": 15.0, "b": 10.0, "c": 5.0}

    def test_mae_and_rmse_separate_one_big_miss_from_many_small_ones(self):
        actual = {"a": 0.0, "b": 0.0, "c": 0.0, "d": 0.0}
        predicted = {"a": 4.0, "b": 0.0, "c": 0.0, "d": 0.0}
        assert fs.mae(predicted, actual) == 1.0
        assert fs.rmse(predicted, actual) == 2.0


class TestSeverityTiers:
    def test_the_published_cdc_thresholds_are_the_ones_in_the_paper(self):
        assert (fs.IT50, fs.IT90, fs.IT98) == (4.4, 6.6, 8.6)

    @pytest.mark.parametrize(
        "peak, tier",
        [(2.3, "Low"), (4.39, "Low"), (4.4, "Moderate"), (6.59, "Moderate"),
         (6.6, "High"), (8.59, "High"), (8.6, "Very High")],
    )
    def test_a_season_is_tiered_by_its_peak_week(self, peak, tier):
        assert fs.assign_tier(peak) == tier

    def test_the_margin_is_the_distance_to_the_nearest_boundary(self):
        assert fs.tier_margin(4.552) == 0.152
        assert fs.tier_margin(7.628) == 0.972

    def test_a_season_close_to_a_boundary_is_flagged(self):
        assert fs.is_boundary_sensitive(4.552, ["Moderate", "Moderate", "Moderate"])

    def test_variants_that_disagree_flag_a_season_even_far_from_a_boundary(self):
        assert fs.is_boundary_sensitive(7.062, ["High", "Moderate", "High"])
        assert not fs.is_boundary_sensitive(7.062, ["High", "High", "High"])
