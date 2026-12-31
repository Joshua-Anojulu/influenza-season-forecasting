"""The rules the notebooks share, in one place, so they can be tested.

Every rule here is the one the notebooks apply: the MMWR season calendar from 02, the
smoothed peak targets from 02, the within-season baselines from 04, and the CDC-anchored
severity tiers from 08. The notebooks still carry their own copies of this logic (the
refactor is on the list), so this module is a reference implementation, not an import the
notebooks use. What ties the two together are the tests in `tests/`, which recompute the
committed numbers in `results/` with the functions below and fail when they disagree.

Standard library only, on purpose: the tests must run without pandas, Prophet or the CDC
files, none of which are in the repository.
"""

from __future__ import annotations

import math
from typing import Iterable, Mapping, Sequence

# CDC published ILI intensity thresholds, Biggerstaff et al., Am J Epidemiol 2018,
# doi:10.1093/aje/kwx334. Percent of outpatient visits for ILI, all ages.
IT50, IT90, IT98 = 4.4, 6.6, 8.6
TIER_LABELS = ("Low", "Moderate", "High", "Very High")

# Pandemic (2009 H1N1, COVID) and pandemic-adjacent seasons, held out of every model.
EXCLUDED_SEASONS = ("2008-09", "2009-10", "2020-21")


def season_of(year: int, week: int) -> tuple[str, int]:
    """Map an MMWR (year, week) to its flu season label and start year.

    A season runs from week 40 of its start year through week 39 of the next one.
    """
    start_year = year if week >= 40 else year - 1
    return f"{start_year}-{str(start_year + 1)[2:]}", start_year


def season_week(week: int) -> int:
    """Season week: MMWR week 40 is season week 1, week 52 is 13, week 1 is 14, week 39 is 52."""
    return week - 39 if week >= 40 else week + 13


def mmwr_week(sw: int) -> int:
    """The inverse of `season_week`."""
    return sw + 39 if sw <= 13 else sw - 13


def is_complete_season(weeks: Iterable[tuple[int, int]], start_year: int) -> bool:
    """True when a season's (year, week) pairs start at week 40 and run through week 39.

    Notebook 02 drops any season missing either boundary: the truncated 2003 start and the
    season currently in progress.
    """
    start_part = sorted(w for y, w in weeks if y == start_year)
    end_part = sorted(w for y, w in weeks if y == start_year + 1)
    return bool(start_part and start_part[0] == 40 and end_part and end_part[0] == 1 and end_part[-1] == 39)


def centered_moving_average(values: Sequence[float], window: int) -> list[float | None]:
    """Centered moving average, `None` where the window runs off the end (as pandas does)."""
    if window % 2 == 0:
        raise ValueError("the notebooks only use odd windows (3 and 5)")
    half = window // 2
    out: list[float | None] = []
    for i in range(len(values)):
        if i < half or i + half >= len(values):
            out.append(None)
        else:
            out.append(sum(values[i - half: i + half + 1]) / window)
    return out


def peak_on_smoothed(weeks: Sequence[int], values: Sequence[float], window: int = 3) -> tuple[int, float]:
    """The (MMWR week, value) of the smoothed maximum, rounded as notebook 02 rounds it.

    `weeks` and `values` must already be in season order. Ties go to the first week, which
    is what pandas' idxmax does.
    """
    smoothed = centered_moving_average(values, window)
    best = max((v for v in smoothed if v is not None), default=None)
    if best is None:
        raise ValueError("season too short to smooth")
    i = smoothed.index(best)
    return int(weeks[i]), round(float(best), 3)


def peak_raw(weeks: Sequence[int], values: Sequence[float]) -> tuple[int, float]:
    """The (MMWR week, value) of the unsmoothed maximum. This is what CDC classifies on."""
    best = max(values)
    return int(weeks[values.index(best)]), round(float(best), 3)


def is_holiday_shift(raw_week: int, smoothed_week: int) -> bool:
    """The year-end reporting artifact actually moved the label: raw peak in week 51, 52 or 1."""
    return raw_week in (51, 52, 1) and raw_week != smoothed_week


def through_week(season_weeks: Sequence[int], values: Sequence[float], w: int) -> list[float]:
    """Only the weeks a forecaster standing at decision week `w` has seen.

    This is the leakage firewall. Everything the models use at week `w` goes through here.
    """
    return [v for sw, v in zip(season_weeks, values) if sw <= w]


def running_max(season_weeks: Sequence[int], values: Sequence[float], w: int) -> float:
    """Baseline C: predict the season's peak as the highest week seen so far."""
    seen = through_week(season_weeks, values, w)
    if not seen:
        raise ValueError(f"nothing observed through season week {w}")
    return max(seen)


def cumulative(season_weeks: Sequence[int], values: Sequence[float], w: int) -> float:
    """The feature the severity regression uses: total ILI through decision week `w`."""
    return float(sum(through_week(season_weeks, values, w)))


def loso_mean(values_by_season: Mapping[str, float]) -> dict[str, float]:
    """Leave-one-season-out climatology: each season's prediction is the mean of the others."""
    out = {}
    for season in values_by_season:
        others = [v for s, v in values_by_season.items() if s != season]
        out[season] = sum(others) / len(others)
    return out


def mae(predicted: Mapping[str, float], actual: Mapping[str, float]) -> float:
    return sum(abs(predicted[s] - actual[s]) for s in actual) / len(actual)


def rmse(predicted: Mapping[str, float], actual: Mapping[str, float]) -> float:
    return math.sqrt(sum((predicted[s] - actual[s]) ** 2 for s in actual) / len(actual))


def assign_tier(season_peak_max: float) -> str:
    """CDC-anchored severity tier of a season, from its peak weekly raw % WEIGHTED ILI.

    An ILI-only approximation of CDC's framework, which is a 2-of-3 vote over ILI,
    hospitalisation and mortality. Boundaries are inclusive at the bottom: a season sitting
    exactly on IT50 is Moderate.
    """
    if season_peak_max < IT50:
        return "Low"
    if season_peak_max < IT90:
        return "Moderate"
    if season_peak_max < IT98:
        return "High"
    return "Very High"


def tier_margin(season_peak_max: float) -> float:
    """Distance to the nearest tier boundary."""
    return round(min(abs(season_peak_max - t) for t in (IT50, IT90, IT98)), 3)


def is_boundary_sensitive(season_peak_max: float, variant_tiers: Iterable[str]) -> bool:
    """A season whose tier is fragile: within 0.2 of a boundary, or the variants disagree.

    `variant_tiers` are the tiers of the three statistics notebook 08 computes: the raw
    weekly maximum, the smoothed maximum, and the geometric mean of the three highest weeks.
    """
    return tier_margin(season_peak_max) < 0.2 or len(set(variant_tiers)) > 1
