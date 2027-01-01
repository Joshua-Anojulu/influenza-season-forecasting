"""The rules notebooks 02 to 08 share, in one place. Notebook 01 predates it and imports nothing from here.

Words used throughout the project:

    ILI    `% WEIGHTED ILI`: the share of doctor visits that are for flu-like illness
    sw     season week. MMWR week 40 is 1, week 52 is 13, week 1 is 14, week 39 is 52
    W      the decision week. A forecaster standing at W has seen the weeks with sw <= W
    LOSO   leave one season out: every season is predicted by a model that never saw it
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw"
RESULTS_DIR = ROOT / "results"
FIG_DIR = ROOT / "figures"

ILI = "% WEIGHTED ILI"
STRAINS = ["A(H1N1)", "A(H3N2)", "B"]
DECISION_WEEKS = [8, 12, 16]
HOLIDAY_WEEKS = {51, 52, 1}

# Held out of every model, and scored separately where they are scored at all.
PANDEMIC_SEASONS = ["2009-10", "2020-21"]
PANDEMIC_ADJACENT = {"2008-09": "pandemic-adjacent (2009 H1N1 emergence)"}
EXCLUDED = {*PANDEMIC_SEASONS, *PANDEMIC_ADJACENT}


# ---------------------------------------------------------------- the season calendar

def season_of(year: int, week: int) -> tuple[str, int]:
    """The season an MMWR week belongs to, as (label, start year): week 40 to week 39."""
    start = year if week >= 40 else year - 1
    return f"{start}-{str(start + 1)[2:]}", start


def sw(week: int) -> int:
    """Season week of an MMWR week, so that week 52 and week 1 are neighbours.

    In a year with 53 weeks, weeks 53 and 1 share season week 14.
    """
    return week - 39 if week >= 40 else week + 13


def sw_to_week(s: int) -> int:
    """The MMWR week of a season week."""
    return s + 39 if s <= 13 else s - 13


def _with_season(d: pd.DataFrame) -> pd.DataFrame:
    """Add season label, start year (ssy), running order and season week to weekly rows."""
    seasons = [season_of(int(y), int(w)) for y, w in zip(d["YEAR"], d["WEEK"], strict=True)]
    d["season"] = [label for label, _ in seasons]
    d["ssy"] = [start for _, start in seasons]
    d["order"] = [w if w >= 40 else w + 100 for w in d["WEEK"]]
    d["sw"] = [sw(w) for w in d["WEEK"]]
    return d


# ---------------------------------------------------------------- the CDC files

def load_ilinet(path: Path = DATA_DIR / "ILINet.csv") -> pd.DataFrame:
    """Weekly ILI in season order. Line 1 of the export is a title, `X` marks missing values."""
    d = _with_season(pd.read_csv(path, skiprows=1, na_values=["X"]))
    d[ILI] = pd.to_numeric(d[ILI], errors="coerce")
    return d.sort_values(["ssy", "order"]).reset_index(drop=True)


def load_strain_weeks(folder: Path = DATA_DIR) -> pd.DataFrame:
    """Weekly specimen counts per strain, stitched across the 2015-16 reporting break.

    Until 2014-15 the Combined file has the subtypes, from 2015-16 on the Public Health Labs
    file does. The Clinical Labs file has none and is not used.
    """
    def counts(name: str, source: str) -> pd.DataFrame:
        d = _with_season(pd.read_csv(folder / name, skiprows=1, na_values=["X", "XX"]))

        def column(label):
            return d[label] if label in d.columns else 0

        return pd.DataFrame({
            "season": d["season"], "ssy": d["ssy"], "sw": d["sw"], "source": source,
            "A(H1N1)": column("A (H1)") + column("A (2009 H1N1)"),
            "A(H3N2)": column("A (H3)"),
            "B": column("B") + column("BVic") + column("BYam"),
        })

    combined = counts("ICL_NREVSS_Combined_prior_to_2015_16.csv", "Combined")
    public = counts("ICL_NREVSS_Public_Health_Labs.csv", "PublicHealthLabs")
    return pd.concat([combined[combined["ssy"] <= 2014], public[public["ssy"] >= 2015]]).reset_index(drop=True)


def load_hospitalizations(path: Path = DATA_DIR / "FluSurveillance_Custom_Download_Data.csv") -> pd.DataFrame:
    """Weekly FluSurv-NET rate for the whole network. Filtering also drops the disclaimer footer."""
    d = pd.read_csv(path, skiprows=2, na_values=["null"])
    d.columns = [c.strip() for c in d.columns]
    keep = d["CATCHMENT"] == "Entire Network"
    for category in ("AGE CATEGORY", "SEX CATEGORY", "RACE CATEGORY", "VIRUS TYPE CATEGORY"):
        keep &= d[category] == "Overall"
    d = d[keep]
    week = pd.to_numeric(d["WEEK"], errors="raise").astype(int)
    out = pd.DataFrame({
        "season": d["YEAR"].astype(str), "year": d["YEAR.1"], "week": week,
        "order": [w if w >= 40 else w + 100 for w in week], "sw": [sw(w) for w in week],
        "rate": pd.to_numeric(d["WEEKLY RATE"], errors="coerce"),
    })
    assert not out.duplicated(["season", "year", "week"]).any(), "a week appears twice in FluSurv-NET"
    return out


# The all-ages label changed in 2023-24. Accept both, or that season silently drops out.
ALL_AGES = [">=6 Months", "Greater than 6 Months flu"]
# Month to approximate mid-month season week.
MONTH_SW = {9: -1, 10: 3, 11: 7, 12: 11, 1: 15, 2: 19, 3: 24, 4: 28, 5: 32, 6: 36, 7: 40, 8: 44}


def load_vaccine_coverage(path: Path = DATA_DIR / "FluVaxView.csv") -> pd.DataFrame:
    """National all-ages vaccine coverage by month, cumulative within a season."""
    keep = []
    for chunk in pd.read_csv(path, chunksize=200_000, dtype=str):  # the real file is 30 MB
        match = chunk[(chunk["Geography"] == "United States") & (chunk["Dimension Type"] == "Age")
                      & (chunk["Dimension"].isin(ALL_AGES))]
        if len(match):
            keep.append(match)
    if not keep:
        raise ValueError("No FluVaxView rows matched the national all-ages filter; "
                         "the Dimension label may have changed again (extend ALL_AGES).")
    d = pd.concat(keep)
    return pd.DataFrame({
        "season": d["Season/Survey Year"],
        "sw": pd.to_numeric(d["Month"], errors="coerce").map(MONTH_SW),
        "coverage": pd.to_numeric(d["Estimate (%)"], errors="coerce"),
    })


# ---------------------------------------------------------------- the two targets

def complete_seasons(ili: pd.DataFrame) -> list[str]:
    """Seasons that run from week 40 to week 39. Drops a cut-off start and the season in progress."""
    complete = []
    for season, g in ili.groupby("season"):
        start = int(g["ssy"].iloc[0])
        autumn = sorted(g.loc[g["YEAR"] == start, "WEEK"])
        spring = sorted(g.loc[g["YEAR"] == start + 1, "WEEK"])
        if autumn and autumn[0] == 40 and spring and spring[0] == 1 and spring[-1] == 39:
            complete.append(season)
    return complete


def season_targets(weekly: pd.DataFrame) -> pd.DataFrame:
    """One row per season with its peak, defined on a 3-week centered mean.

    peak_week, peak_ili_pct          the two targets: week and height of the smoothed maximum
    peak_week_raw, peak_ili_pct_raw  the single highest week, which the holiday spike can set
    peak_week_sm5                    the peak week of a 5-week mean, to test how certain it is
    holiday_shift                    the raw peak sat in week 51, 52 or 1 and smoothing moved it
    fragile_peak_week                the 3-week and the 5-week mean disagree about the week
    """
    rows = []
    for season, g in weekly.groupby("season"):
        g = g.sort_values("order")
        raw = g[ILI]
        sm3 = raw.rolling(3, center=True).mean()
        sm5 = raw.rolling(5, center=True).mean()
        rows.append({
            "season": season, "ssy": int(g["ssy"].iloc[0]),
            "peak_week": int(g.loc[sm3.idxmax(), "WEEK"]), "peak_ili_pct": round(float(sm3.max()), 3),
            "peak_week_raw": int(g.loc[raw.idxmax(), "WEEK"]), "peak_ili_pct_raw": round(float(raw.max()), 3),
            "peak_week_sm5": int(g.loc[sm5.idxmax(), "WEEK"]),
        })
    t = pd.DataFrame(rows).sort_values("ssy").reset_index(drop=True)
    t["peak_week_smoothing_sensitive"] = t["peak_week"] != t["peak_week_raw"]
    t["holiday_shift"] = t["peak_week_raw"].isin(HOLIDAY_WEEKS) & t["peak_week_smoothing_sensitive"]
    t["fragile_peak_week"] = t["peak_week"] != t["peak_week_sm5"]
    t["sw_true"] = [sw(w) for w in t["peak_week"]]
    return t


# ---------------------------------------------------------------- what is known at week W

def through_week(weeks: pd.DataFrame, season: str, W: int) -> pd.DataFrame:
    """The rows of one season with sw <= W. This is the leakage firewall.

    Almost everything a model or a naive rule learns about the season it predicts comes through
    here. The exception is baseline D, which uses the whole season's dominant strain; see
    strain_by_season.
    It cuts by week, not by publication date: the CDC revises its numbers, and strain,
    hospital and vaccine data are published late. See "Limits" in the README.
    """
    return weeks[(weeks["season"] == season) & (weeks["sw"] <= W)]


def wreck_after(weeks: pd.DataFrame, W: int, columns: list[str]) -> pd.DataFrame:
    """A copy with nonsense in every week after W. A feature that changes on it has looked ahead.

    Each column gets a different nonsense, or a leader among several columns would stay the leader.
    """
    wrecked = weeks.copy()
    for i, column in enumerate(columns, start=1):
        wrecked.loc[wrecked["sw"] > W, column] = i * 1_000_000
    return wrecked


def peak_so_far(weekly: pd.DataFrame, season: str, W: int) -> tuple[int, float]:
    """Baseline C: the highest week seen so far, as (season week, ILI)."""
    seen = through_week(weekly, season, W)
    best = seen[ILI].idxmax()
    return int(seen.loc[best, "sw"]), float(seen.loc[best, ILI])


def cumulative_ili(weekly: pd.DataFrame, season: str, W: int) -> float:
    """All ILI of the season up to W, added up. The one feature of the severity regression."""
    return float(through_week(weekly, season, W)[ILI].sum())


def ili_lags(weekly: pd.DataFrame, season: str, W: int, n: int = 4) -> list[float]:
    """ILI at W, W-1, ... newest first. Of weeks 53 and 1, which share a season week, week 1 counts."""
    seen = through_week(weekly, season, W).sort_values("order").drop_duplicates("sw", keep="last")
    by_week = seen.set_index("sw")[ILI]
    return [float(by_week.loc[W - k]) for k in range(n)]


def dominant_strain(strain_weeks: pd.DataFrame, season: str, W: int) -> str:
    """The strain with most specimens up to W, or "none" before the first specimen."""
    total = through_week(strain_weeks, season, W)[STRAINS].sum()
    return "none" if total.sum() <= 0 else str(total.idxmax())


def vaccine_coverage(vaccine: pd.DataFrame, season: str, W: int) -> float:
    """The highest coverage reported for a month up to W, or NaN."""
    seen = through_week(vaccine, season, W)["coverage"].dropna()
    return float(seen.max()) if len(seen) else np.nan


def hospital_rate(hospital: pd.DataFrame, season: str, W: int) -> float:
    """The hospitalization rate of the latest week up to W, or NaN if that week is blank."""
    seen = through_week(hospital, season, W).sort_values(["sw", "order"])
    return float(seen["rate"].iloc[-1]) if len(seen) else np.nan


def strain_by_season(strain_weeks: pd.DataFrame) -> pd.DataFrame:
    """Specimens per strain and the dominant strain over whole seasons.

    Whole seasons, so this is NOT cut at W. It is used for description, and by baseline D in
    notebook 04, which is a naive rule and not a forecast.
    """
    t = strain_weeks.groupby(["season", "ssy", "source"])[STRAINS].sum().reset_index()
    t["total_subtyped"] = t[STRAINS].sum(axis=1)
    t["dominant_strain"] = t[STRAINS].idxmax(axis=1)
    return t.sort_values("ssy").reset_index(drop=True)


# ---------------------------------------------------------------- models and errors

def loso_line(x, y) -> np.ndarray:
    """The severity regression: a straight line through the other seasons, read at the one left out."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    predictions = []
    for i in range(len(x)):
        others = np.arange(len(x)) != i
        slope, intercept = np.polyfit(x[others], y[others], 1)
        predictions.append(float(intercept + slope * x[i]))
    return np.array(predictions)


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float) -> dict:
    """Closed-form ridge on standardized columns. The intercept is not penalized."""
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Xs = (X - mu) / sd
    yb = y.mean()
    w = np.linalg.solve(Xs.T @ Xs + lam * np.eye(Xs.shape[1]), Xs.T @ (y - yb))
    return {"w": w, "b": yb, "mu": mu, "sd": sd}


def ridge_pred(model: dict, X: np.ndarray) -> np.ndarray:
    return (X - model["mu"]) / model["sd"] @ model["w"] + model["b"]


def onehot_strain(strains) -> np.ndarray:
    return np.array([[1.0 if s == strain else 0.0 for strain in STRAINS] for s in strains])


def mae(predicted, true) -> float:
    return float(np.mean(np.abs(np.asarray(predicted, float) - np.asarray(true, float))))


def rmse(predicted, true) -> float:
    return float(np.sqrt(np.mean((np.asarray(predicted, float) - np.asarray(true, float)) ** 2)))


# ---------------------------------------------------------------- severity tiers

# CDC's published ILI intensity thresholds, in % of visits, all ages: Biggerstaff M, et al.
# Am J Epidemiol. 2018;187(5):1040-1050. doi:10.1093/aje/kwx334
CDC_ILI_IT = {"IT50": 4.4, "IT90": 6.6, "IT98": 8.6}
BOUNDARY_MARGIN = 0.30


def tier_of(peak: float) -> str | None:
    """Severity tier of a season's highest raw week. A season exactly on a threshold gets the higher tier.

    An approximation from ILI alone. CDC's own classification is a vote over ILI,
    hospitalizations and deaths.
    """
    if peak is None or np.isnan(peak):
        return None
    if peak < CDC_ILI_IT["IT50"]:
        return "Low"
    if peak < CDC_ILI_IT["IT90"]:
        return "Moderate"
    if peak < CDC_ILI_IT["IT98"]:
        return "High"
    return "Very High"


def tier_margin(peak: float) -> float:
    """Distance to the nearest threshold."""
    return round(min(abs(peak - t) for t in CDC_ILI_IT.values()), 4)


# ---------------------------------------------------------------- output

def to_md(df: pd.DataFrame) -> str:
    """A markdown table. Missing values become empty cells."""
    lines = [list(df.columns), ["---"] * len(df.columns)]
    lines += [["" if pd.isna(v) else str(v) for v in row] for row in df.itertuples(index=False)]
    return "\n".join("| " + " | ".join(cells) + " |" for cells in lines)
