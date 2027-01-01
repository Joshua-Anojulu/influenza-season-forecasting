"""Draw the two README charts from the committed result files.

    python tools/make_readme_charts.py

No CDC data needed: every plotted number comes from results/. A few labels are typed in
(the season count, the year range, the nominal 80%). Writes
docs/severity_error_by_week.png and docs/prophet_range_vs_truth.png.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from flu_season import DECISION_WEEKS, RESULTS_DIR, sw_to_week  # noqa: E402

DOCS = ROOT / "docs"
INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#a6a6a6"
WHEN = {8: "late November", 12: "late December", 16: "mid January"}


def read(name: str):
    return json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))


def severity_errors() -> dict[str, list[float]]:
    """Average miss on the height of the peak at each decision week, over the same 19 seasons."""
    floors = {row["baseline"]: row["ili_MAE"] for row in read("04_baseline_summary.json")}
    prophet = {row["W"]: row["ili_MAE_all19"] for row in read("05_forecasting_summary.json")["metrics"]
               if row["model"] == "Prophet"}
    regression = {row["W"]: row["uni_MAE"] for row in read("06_regression_curve_summary.json")["univariate"]}
    return {
        "regression": [regression[W] for W in DECISION_WEEKS],
        "highest so far": [floors[f"C_runmax_W{W}_thru_wk{sw_to_week(W)}"] for W in DECISION_WEEKS],
        "historical average": [floors["A_climatology"]] * len(DECISION_WEEKS),
        "Prophet": [prophet[W] for W in DECISION_WEEKS],
    }


def prophet_ranges(W: int = 12) -> list[dict]:
    """Prophet's 80% range and the true peak, for every season that had not peaked by week W."""
    rows = [r for r in read("05_audit.json")
            if r["model"] == "Prophet" and r["W"] == W and r["status"] == "forecast"]
    return sorted(({"season": r["season"], "low": r["pi_lo"], "high": r["pi_hi"], "true": r["true_ili"],
                    "hit": r["pi_lo"] <= r["true_ili"] <= r["pi_hi"]} for r in rows), key=lambda r: r["true"])


def _canvas(height: float, title: str, subtitle: list[str]):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # the font that ships with matplotlib, so that the picture is the same on every machine
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    fig, ax = plt.subplots(figsize=(12, height), dpi=100, facecolor="white")
    fig.text(0.03, 1 - 0.36 / height, title, fontsize=17, color=INK, va="center", weight="bold")
    for i, line in enumerate(subtitle):
        fig.text(0.03, 1 - (0.72 + 0.26 * i) / height, line, fontsize=12, color=MUTED, va="center")
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)
    return fig, ax


def draw_severity(path: Path) -> None:
    series = severity_errors()
    fig, ax = _canvas(6.2, "How far off is a forecast of the flu peak?", [
        "Average miss on the height of the peak, in percentage points of doctor visits. Lower is better.",
        "19 US flu seasons between 2003 and 2025. My model uses one number: the season so far, added up."])
    fig.subplots_adjust(left=0.05, right=0.71, top=0.80, bottom=0.12)
    x = range(len(DECISION_WEEKS))

    average = series["historical average"][0]
    ax.axhline(average, color=MUTED, lw=1.5, dashes=(6, 4), zorder=2)
    looks = {"Prophet": (GRAY, 3, 7), "highest so far": (ORANGE, 4, 8), "regression": (BLUE, 5, 9)}
    for name, (color, layer, size) in looks.items():
        ax.plot(x, series[name], color=color, lw=2.4 if name == "regression" else 2, marker="o", ms=size,
                mec="white", mew=2, solid_capstyle="round", zorder=layer)

    labels = [("Prophet, a ready-made model", series["Prophet"][-1], 0, "normal"),
              ("guessing the historical average", average, 0, "normal"),
              ("my model", series["regression"][-1], 8, "bold"),
              ("the highest week so far", series["highest so far"][-1], -9, "normal")]
    for text, value, shift, weight in labels:
        ax.annotate(f"{value:.2f}  {text}", (len(DECISION_WEEKS) - 1, value), xytext=(16, shift),
                    textcoords="offset points", va="center", fontsize=12, color=INK, weight=weight,
                    annotation_clip=False)
    points = [("regression", 0, (0, -18)), ("regression", 1, (0, -18)), ("highest so far", 0, (24, 6))]
    for name, i, shift in points:
        ax.annotate(f"{series[name][i]:.2f}", (i, series[name][i]), xytext=shift, textcoords="offset points",
                    ha="center", va="center", fontsize=12, color=INK,
                    weight="bold" if name == "regression" else "normal")

    ax.set_xlim(-0.12, len(DECISION_WEEKS) - 1 + 0.03)
    ax.set_ylim(0.6, 2.85)
    ax.set_yticks([1.0, 1.5, 2.0, 2.5])
    ax.set_xticks(list(x), [f"forecast made in\n{WHEN[W]}" for W in DECISION_WEEKS])
    ax.tick_params(axis="y", labelsize=11, colors=MUTED)
    ax.tick_params(axis="x", labelsize=12, colors=INK, pad=8)
    ax.grid(axis="y", color=GRID, lw=1)
    fig.savefig(path, facecolor="white")


def draw_ranges(path: Path) -> None:
    rows = prophet_ranges()
    hits = sum(r["hit"] for r in rows)
    fig, ax = _canvas(7.0, "Prophet's 80% range for the peak, and where the peak really was", [
        "Forecasts made in late December, for the 17 seasons that had not peaked yet.",
        f"A range that deserves the name 80% would catch about {round(0.8 * len(rows))} of the {len(rows)} peaks. "
        f"This one caught {hits}."])
    assert len(rows) == 17
    fig.subplots_adjust(left=0.10, right=0.96, top=0.82, bottom=0.10)
    for y, r in enumerate(rows):
        ax.plot([r["low"], r["high"]], [y, y], color=BLUE, lw=7, solid_capstyle="butt", zorder=3)
        ax.plot(r["true"], y, "o", color=ORANGE, ms=10, mec="white", mew=2, zorder=4)

    first, last = rows[0], len(rows) - 1
    ax.annotate("the range Prophet gave", (first["high"], 0), xytext=(8, 0),
                textcoords="offset points", va="center", fontsize=12, color=INK)
    ax.annotate("the real peak", (first["true"], 0), xytext=(12, 0), textcoords="offset points", va="center",
                fontsize=12, color=INK)
    for y, r in enumerate(rows):
        if r["hit"]:
            ax.annotate("the only one it caught", (r["low"], y), xytext=(-12, 0), textcoords="offset points",
                        ha="right", va="center", fontsize=12, color=INK)
        elif min(abs(r["true"] - r["low"]), abs(r["true"] - r["high"])) < 0.05:
            ax.annotate("just outside", (r["true"], y), xytext=(10, 0), textcoords="offset points",
                        va="center", fontsize=12, color=INK)
    ax.set_yticks(range(len(rows)), [r["season"] for r in rows])
    ax.set_ylim(-0.7, last + 0.7)
    ax.set_xlim(1.8, 8.3)
    ax.set_xticks(range(2, 9), [f"{v}%" for v in range(2, 9)])
    ax.tick_params(axis="both", labelsize=11, colors=MUTED)
    ax.set_xlabel("height of the peak: share of doctor visits that are for flu-like illness", fontsize=12,
                  color=MUTED, labelpad=10)
    ax.grid(axis="x", color=GRID, lw=1)
    fig.savefig(path, facecolor="white")


CHARTS = {"severity_error_by_week.png": draw_severity, "prophet_range_vs_truth.png": draw_ranges}

if __name__ == "__main__":
    for name, draw in CHARTS.items():
        draw(DOCS / name)
        print(f"wrote docs/{name} ({(DOCS / name).stat().st_size / 1024:.0f} KB)")
