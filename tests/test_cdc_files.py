"""Reading the CDC exports, whose habits cost real time to find out. The files here are invented,
their habits are the real ones: title lines, `X` and `null`, footers, a label that changes."""

import pandas as pd
import pytest

import flu_season as fs


@pytest.fixture(scope="module")
def ili(invented):
    return fs.load_ilinet(invented / "ILINet.csv")


def test_ilinet_is_read_past_its_title_and_without_gaps(ili):
    assert len(ili) == 1148 and ili[fs.ILI].notna().all()
    assert (ili["YEAR"].iloc[0], ili["WEEK"].iloc[0]) == (2003, 40)
    assert (ili["YEAR"].iloc[-1], ili["WEEK"].iloc[-1]) == (2025, 39)
    assert ili["AGE 25-64"].isna().all()  # `X` in the export


def test_the_weeks_of_a_season_are_in_order_across_new_year(ili):
    season = ili[ili["season"] == "2014-15"]
    assert list(season["WEEK"]) == [*range(40, 54), *range(1, 40)]


def test_there_are_22_complete_seasons_and_19_are_modeled(ili):
    seasons = fs.complete_seasons(ili)
    assert len(seasons) == 22
    assert len([s for s in seasons if s not in fs.EXCLUDED]) == 19


def test_strains_are_stitched_from_two_files_at_the_2015_break(invented):
    table = fs.strain_by_season(fs.load_strain_weeks(invented)).set_index("season")
    assert table.index.is_unique and len(table) == 22
    assert table.loc["2014-15", "source"] == "Combined"
    assert table.loc["2015-16", "source"] == "PublicHealthLabs"
    assert list(table.loc[["2014-15", "2015-16", "2016-17"], "dominant_strain"]) == ["A(H3N2)", "A(H1N1)", "A(H3N2)"]


def test_the_older_h1n1_and_the_2009_virus_are_counted_together(invented, tmp_path):
    for name in ("ICL_NREVSS_Combined_prior_to_2015_16.csv", "ICL_NREVSS_Public_Health_Labs.csv"):
        (tmp_path / name).write_text((invented / name).read_text())
    path = tmp_path / "ICL_NREVSS_Combined_prior_to_2015_16.csv"
    title, table = path.read_text().split("\n", 1)
    from io import StringIO
    d = pd.read_csv(StringIO(table))
    d["A (H1)"], d["A (2009 H1N1)"], d["A (H3)"], d["B"] = 10, 5, 12, 1
    path.write_text(title + "\n" + d.to_csv(index=False))
    week = fs.load_strain_weeks(tmp_path).iloc[0]
    assert week["A(H1N1)"] == 15 and week["A(H3N2)"] == 12


def test_hospital_rates_drop_the_footer_and_keep_blank_weeks_blank(invented):
    hospital = fs.load_hospitalizations(invented / "FluSurveillance_Custom_Download_Data.csv")
    assert hospital["season"].nunique() == 16
    assert hospital.loc[hospital["season"] == "2020-21", "rate"].isna().all()
    assert hospital.loc[hospital["season"] != "2020-21", "rate"].notna().all()


def test_vaccine_coverage_survives_the_new_label_and_is_cumulative(invented):
    vaccine = fs.load_vaccine_coverage(invented / "FluVaxView.csv")
    assert vaccine["season"].nunique() == 16, "2023-24 changed its label and must not drop out"
    early, late = (fs.vaccine_coverage(vaccine, "2023-24", W) for W in (8, 16))
    assert 0 < early < late


def test_an_unknown_vaccine_label_is_an_error_and_not_an_empty_table(invented, tmp_path):
    changed = (invented / "FluVaxView.csv").read_text().replace("6 Months", "half a year")
    (tmp_path / "FluVaxView.csv").write_text(changed)
    with pytest.raises(ValueError, match="label may have changed"):
        fs.load_vaccine_coverage(tmp_path / "FluVaxView.csv")
