"""The notebooks themselves, really run, in a throw-away copy on invented CDC files.

The invented weeks carry the real peaks (tools/invented_cdc.py). So whatever depends on the
peaks alone has to come out of the notebooks exactly as it is committed in results/.
Without --notebooks only 02, 04 and 06 run, which takes seconds.
"""

import ast
import json

import numpy as np
import pytest

import dry_run
import flu_season as fs


def notebooks(root):
    return sorted((root / "notebooks").glob("*.ipynb"))


def written(dry, name):
    """A file the dry run wrote, or a skip if this run left its notebook out."""
    if not list(dry.glob(f"{name[:2]}_*.log")):
        pytest.skip("run pytest with --notebooks for this one")
    return (dry / "results" / name).read_text(encoding="utf-8")


class TestWhatDependsOnlyOnTheRealPeaks:
    def test_notebook_04_gives_the_committed_naive_floors(self, dry, baselines):
        ran = {row["baseline"]: row for row in json.loads(written(dry, "04_baseline_summary.json"))}
        for name in ("A_climatology", "B_persistence", "D_climatology_by_strain (exploratory)"):
            assert ran[name] == baselines[name]
        # and it is this run's file, not the committed one: the weekly numbers are invented
        assert ran["C_runmax_W8_thru_wk47"] != baselines["C_runmax_W8_thru_wk47"]

    def test_notebook_05_counts_the_committed_number_of_open_seasons(self, dry, forecasting):
        ran = json.loads(written(dry, "05_forecasting_summary.json"))
        for now, committed in zip(ran["metrics"], forecasting["metrics"], strict=True):
            for key in ("model", "W", "n_forecast", "n_detection"):
                assert now[key] == committed[key]

    def test_notebook_08_writes_the_committed_tier_report_word_for_word(self, dry, root):
        committed = (root / "results" / "08_tier_validation.md").read_text(encoding="utf-8")
        assert written(dry, "08_tier_validation.md") == committed


class TestTheSeverityRegressionOfNotebook06:
    @pytest.mark.parametrize("W", fs.DECISION_WEEKS)
    def test_it_agrees_with_the_same_sum_done_by_hand(self, dry, W):
        """The headline model once more, without pandas and without src/: add up, fit, predict, average."""
        lines = (dry / "data" / "raw" / "ILINet.csv").read_text(encoding="utf-8").splitlines()[2:]
        weeks = [line.split(",") for line in lines]
        total, peak = {}, {}
        series = {}
        for cells in weeks:
            year, week, ili = int(cells[2]), int(cells[3]), float(cells[4])
            start = year if week >= 40 else year - 1
            series.setdefault(start, []).append(ili)
            if (week - 39 if week >= 40 else week + 13) <= W:
                total[start] = total.get(start, 0.0) + ili
        for start, x in series.items():
            peak[start] = round(max(sum(x[i - 1:i + 2]) / 3 for i in range(1, len(x) - 1)), 3)
        modeled = [s for s in series if s not in (2008, 2009, 2020)]
        misses = []
        for left_out in modeled:
            x = np.array([total[s] for s in modeled if s != left_out])
            y = np.array([peak[s] for s in modeled if s != left_out])
            slope = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
            misses.append(abs(y.mean() + slope * (total[left_out] - x.mean()) - peak[left_out]))
        ran = json.loads(written(dry, "06_regression_curve_summary.json"))["univariate"]
        assert next(row for row in ran if row["W"] == W)["uni_MAE"] == round(float(np.mean(misses)), 3)


class TestTheLeakAudit:
    def test_every_fit_of_notebook_05_stopped_at_its_decision_week(self, dry):
        audit = json.loads(written(dry, "05_audit.json"))
        assert len(audit) == 2 * 19 * 3
        assert all(r["last_obs_sw"] == r["W"] < r["peak_read_sw"] for r in audit)


class TestTheNotebookFiles:
    def test_every_committed_result_and_figure_is_written_by_a_notebook(self, dry, root, request):
        if not request.config.getoption("--notebooks"):
            pytest.skip("run pytest with --notebooks for this one")
        for folder in ("results", "figures"):
            assert {p.name for p in (dry / folder).iterdir()} == {p.name for p in (root / folder).iterdir()}

    def test_no_notebook_has_its_own_copy_of_a_shared_rule(self, root):
        """There used to be seven copies. A change to one of them would have gone unnoticed."""
        shared = {n.name for n in ast.parse((root / "src" / "flu_season.py").read_text(encoding="utf-8")).body
                  if isinstance(n, ast.FunctionDef)}
        for notebook in notebooks(root):
            defined = {n.name for n in ast.walk(ast.parse(dry_run.code_of(notebook))) if isinstance(n, ast.FunctionDef)}
            assert not defined & shared, f"{notebook.name} redefines {sorted(defined & shared)}"

    def test_they_are_committed_without_outputs(self, root):
        for notebook in notebooks(root):
            for cell in json.loads(notebook.read_text(encoding="utf-8"))["cells"]:
                assert not cell.get("outputs") and cell.get("execution_count") is None, notebook.name
