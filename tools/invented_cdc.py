"""Invented CDC files, so that the notebooks can run without the real ones.

The weekly numbers below are made up and mean nothing. What is real is one line per season:
the week and height of its peak, read from results/08_tier_validation.json, and its dominant
strain, as shown in figures/05_strain_timeline.png. Results that depend only on those must
come out of the notebooks exactly as committed. Everything else is only good for checking
that the code runs.

The files copy the habits of the real exports that the notebooks have to cope with: title
lines above the header, `X` and `null` for missing values, 53-week years, a disclaimer at the
bottom, and a label that changes in 2023-24.

    write_all(folder)   # writes the seven files into folder
"""

from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YEARS_WITH_53_WEEKS = {2003, 2008, 2014, 2020}
BASE = 1.0  # the summer level every invented season starts from, in % of visits

H1, H3, B = "A(H1N1)", "A(H3N2)", "B"
DOMINANT_STRAIN = {
    "2003-04": H3, "2004-05": B, "2005-06": H3, "2006-07": B, "2007-08": B, "2008-09": H1,
    "2009-10": H1, "2010-11": H3, "2011-12": H3, "2012-13": H3, "2013-14": H1, "2014-15": H3,
    "2015-16": H1, "2016-17": H3, "2017-18": H3, "2018-19": H1, "2019-20": H1, "2020-21": B,
    "2021-22": H3, "2022-23": H3, "2023-24": H1, "2024-25": H1,
}


def real_peaks() -> list[dict]:
    """One row per complete season with the committed peak weeks and heights."""
    path = ROOT / "results" / "08_tier_validation.json"
    return json.loads(path.read_text(encoding="utf-8"))["season_table"]


def season_weeks(start_year: int) -> list[tuple[int, int]]:
    """(year, week) from week 40 to week 39, with a week 53 in the years that have one."""
    last = 53 if start_year in YEARS_WITH_53_WEEKS else 52
    return [(start_year, w) for w in range(40, last + 1)] + [(start_year + 1, w) for w in range(1, 40)]


def season_curve(peak: dict, rng: random.Random) -> list[float]:
    """Invent the weeks of one season around its real peak.

    Three things are fixed: the 3-week mean is highest at `peak_week` and reaches
    `peak_ili_pct`, the single highest week is `season_peak_max_week` at `season_peak_max`,
    and the curve leans so that a 5-week mean is highest at `peak_week_sm5`.
    """
    weeks = [w for _, w in season_weeks(peak["ssy"])]
    top, highest = weeks.index(peak["peak_week"]), weeks.index(peak["season_peak_max_week"])
    lean = weeks.index(peak["peak_week_sm5"]) - top
    height, spike = peak["peak_ili_pct"], peak["season_peak_max"]

    window = [top - 1, top, top + 1]
    shoulder = (3 * height - spike) / 2 if highest in window else height

    def falloff(distance: int) -> float:
        # the side the curve leans to falls off a good week later than the other
        steps = abs(distance) - 1 - (1.25 if distance * lean > 0 else 0.0)
        steps = max(steps, 0.2)
        return math.exp(-0.16 * steps - 0.02 * steps * steps)

    values = []
    for i in range(len(weeks)):
        if i in window:
            values.append(shoulder)
        else:
            wobble = rng.uniform(-0.03, 0.03) if abs(i - top) > 5 else 0.0
            values.append(BASE + (shoulder - BASE) * falloff(i - top) * (1 + wobble) + abs(wobble))
    values[highest] = spike
    return [round(v, 5) for v in values]


def _write(path: Path, preamble: list[str], header: list[str], rows: list[list], footer: list[str] = ()) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.writelines(line + "\n" for line in preamble)
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
        f.writelines(line + "\n" for line in footer)


def write_ilinet(folder: Path, rng: random.Random) -> None:
    header = ["REGION TYPE", "REGION", "YEAR", "WEEK", "% WEIGHTED ILI", "%UNWEIGHTED ILI", "AGE 0-4",
              "AGE 25-49", "AGE 25-64", "AGE 5-24", "AGE 50-64", "AGE 65", "ILITOTAL",
              "NUM. OF PROVIDERS", "TOTAL PATIENTS"]
    title = ["PERCENTAGE OF VISITS FOR INFLUENZA-LIKE-ILLNESS REPORTED BY SENTINEL PROVIDERS (INVENTED DATA)"]

    def row(kind, region, year, week, ili):
        counts = [int(ili * rng.uniform(900, 1100)) for _ in range(5)]
        ages = [counts[0], counts[1], "X", counts[2], counts[3], counts[4]]
        return [kind, region, year, week, round(ili, 5), round(ili * 0.98, 5), *ages, sum(counts), 2000, 1_000_000]

    national, regional = [], []
    level = {n: 0.7 + 0.1 * n for n in range(1, 11)}  # regions differ in their usual level
    for peak in real_peaks():
        for (year, week), ili in zip(season_weeks(peak["ssy"]), season_curve(peak, rng), strict=True):
            national.append(row("National", "X", year, week, ili))
            regional += [row("HHS Regions", f"Region {n}", year, week, ili * level[n] * rng.uniform(0.95, 1.05))
                         for n in level]
    _write(folder / "ILINet.csv", title, header, national)
    _write(folder / "ILINet_regional.csv", title, header, regional)


def write_nrevss(folder: Path, rng: random.Random) -> None:
    """Strain counts. Until 2014-15 one combined file, after that the public health labs file."""
    combined, public, clinical = [], [], []
    for season, strain in DOMINANT_STRAIN.items():
        start = int(season[:4])
        for year, week in season_weeks(start):
            n = {s: rng.randint(60, 90) if s == strain else rng.randint(5, 40) for s in (H1, H3, B)}
            place = ["National", "X", year, week]
            if start <= 2014:
                old_h1 = n[H1] if start < 2009 else 0  # the 2009 virus replaced the older H1N1
                combined.append([*place, 1000, 12.5, n[H1] - old_h1, old_h1, n[H3], 30, 1, n[B], 0, "X"])
            else:
                public.append([*place, 1000, n[H1], n[H3], 5, n[B] - 2, 1, 1, 0, 0])
                clinical.append([*place, 5000, n[H1] + n[H3], n[B], 4.0, 3.0, 1.0])
    note = ['"*Beginning for the 2015-16 season, laboratories are presented separately (INVENTED DATA)."']
    place = ["REGION TYPE", "REGION", "YEAR", "WEEK", "TOTAL SPECIMENS"]
    _write(folder / "ICL_NREVSS_Combined_prior_to_2015_16.csv", note,
           [*place, "PERCENT POSITIVE", "A (2009 H1N1)", "A (H1)", "A (H3)", "A (Subtyping not Performed)",
            "A (Unable to Subtype)", "B", "H3N2v", "A (H5)"], combined)
    _write(folder / "ICL_NREVSS_Public_Health_Labs.csv", note,
           [*place, "A (2009 H1N1)", "A (H3)", "A (Subtyping not Performed)", "B", "BVic", "BYam", "H3N2v",
            "A (H5)"], public)
    _write(folder / "ICL_NREVSS_Clinical_Labs.csv", note,
           [*place, "TOTAL A", "TOTAL B", "PERCENT POSITIVE", "PERCENT A", "PERCENT B"], clinical)


def write_flusurv(folder: Path, rng: random.Random) -> None:
    """Hospitalization rates from 2009-10 on. The whole 2020-21 season is `null`, as in the real file."""
    rows = []
    for start in range(2009, 2025):
        season, total = f"{start}-{str(start + 1)[2:]}", 0.0
        for year, week in season_weeks(start)[:31]:
            rate = round(rng.uniform(0.1, 6.0), 1)
            total = round(total + rate, 1)
            shown = ["null", "null"] if season == "2020-21" else [total, rate]
            for age in ("Overall", "0-4 yr"):
                rows.append(["Entire Network", "FluSurv-NET", season, year, week, age, "Overall", "Overall",
                             "Overall", *shown])
    _write(folder / "FluSurveillance_Custom_Download_Data.csv",
           ['"Influenza Hospitalization Rates (per 100,000 population) (INVENTED DATA)"',
            "Influenza Division - Centers for Disease Control and Prevention."],
           ["CATCHMENT", "NETWORK", "YEAR", "YEAR", "WEEK", "AGE CATEGORY", "SEX CATEGORY", "RACE CATEGORY",
            "VIRUS TYPE CATEGORY", "CUMULATIVE RATE", "WEEKLY RATE"],
           rows,
           ['"*FluSurv-NET results are preliminary and may change."', "Contact the CDC for more information."])


def write_fluvaxview(folder: Path, rng: random.Random) -> None:
    """Vaccine coverage by month, cumulative within a season. The all-ages label changes in 2023-24."""
    rows = []
    for start in range(2009, 2025):
        all_ages = ">=6 Months" if start < 2023 else "Greater than 6 Months flu"
        season_end = rng.uniform(42, 52)
        for step, month in enumerate([8, 9, 10, 11, 12, 1, 2, 3, 4, 5], start=1):
            coverage = round(season_end * (1 - math.exp(-0.5 * step)), 1)
            for place, dimension in (("United States", all_ages), ("United States", "6 Months - 17 Years"),
                                     ("Texas", all_ages)):
                rows.append(["Seasonal Influenza", "States/Local Areas", place, "0",
                             f"{start}-{str(start + 1)[2:]}", month, "Age", dimension, coverage, "", 100000])
    _write(folder / "FluVaxView.csv", [],
           ["Vaccine", "Geography Type", "Geography", "FIPS", "Season/Survey Year", "Month", "Dimension Type",
            "Dimension", "Estimate (%)", "95% CI (%)", "Sample Size"], rows)


def write_all(folder: Path, seed: int = 0) -> None:
    """Write all seven files the notebooks look for in data/raw. Same seed, same files."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    for write in (write_ilinet, write_nrevss, write_flusurv, write_fluvaxview):
        write(folder, rng)
