"""Draw the README chart from the committed result files.

Reads results/04_baseline_summary.json, results/05_forecasting_summary.json and
results/06_regression_curve_summary.json and writes docs/severity_error_by_week.png.
No CDC data needed: every number comes from an artifact that is in the repository.

    python tools/make_readme_chart.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "severity_error_by_week.png"

WEEKS = [8, 12, 16]
WEEK_LABELS = ["8\nlate Nov", "12\nlate Dec", "16\nmid Jan"]

INK = "#191919"
MUTED = "#666666"
GRID = "#e3e3e3"
BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"


def load() -> dict[str, list[float]]:
    """Pull the four severity error curves out of the committed results."""
    baselines = {r["baseline"]: r for r in json.loads((RESULTS / "04_baseline_summary.json").read_text())}
    forecasting = json.loads((RESULTS / "05_forecasting_summary.json").read_text())
    regression = json.loads((RESULTS / "06_regression_curve_summary.json").read_text())

    climatology = float(baselines["A_climatology"]["ili_MAE"])
    runmax = [float(baselines[f"C_runmax_W{w}_thru_wk{w + 39 if w <= 13 else w - 13}"]["ili_MAE"]) for w in WEEKS]
    prophet = {r["W"]: float(r["ili_MAE_all19"]) for r in forecasting["metrics"] if r["model"] == "Prophet"}
    univariate = {r["W"]: float(r["uni_MAE"]) for r in regression["univariate"]}

    # The regression notebook re-reads the baselines; if the two ever disagree the chart is wrong.
    for row in regression["univariate"]:
        assert abs(float(row["baselineC_MAE"]) - runmax[WEEKS.index(row["W"])]) < 1e-9
        assert abs(float(row["climatology_MAE"]) - climatology) < 1e-9

    return {
        "climatology": [climatology] * len(WEEKS),
        "runmax": runmax,
        "prophet": [prophet[w] for w in WEEKS],
        "univariate": [univariate[w] for w in WEEKS],
    }


def draw(series: dict[str, list[float]]) -> None:
    import matplotlib  # imported here so `load` works without it, in CI

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12.0, 6.6), dpi=100)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    x = list(range(len(WEEKS)))

    ax.plot(x, series["climatology"], color=MUTED, lw=1.6, ls=(0, (5, 4)), zorder=2)
    ax.plot(x, series["prophet"], color=AQUA, lw=2, marker="o", ms=6.5, mec="white", mew=1.6, zorder=3)
    ax.plot(x, series["runmax"], color=ORANGE, lw=2, marker="o", ms=6.5, mec="white", mew=1.6, zorder=4)
    ax.plot(x, series["univariate"], color=BLUE, lw=2.4, marker="o", ms=7.5, mec="white", mew=1.6, zorder=5)

    labels = [
        ("Prophet, off the shelf", series["prophet"][-1], 0),
        ("guess the historical average", series["climatology"][-1], 0),
        ("my model, from the season so far", series["univariate"][-1], 9),
        ("highest week seen so far", series["runmax"][-1], -10),
    ]
    for text, y, dy in labels:
        ax.annotate(
            f"{text}   {y:.2f}",
            xy=(x[-1], y),
            xytext=(14, dy),
            textcoords="offset points",
            va="center",
            ha="left",
            fontsize=12,
            color=INK,
        )

    ax.annotate(f"{series['univariate'][0]:.2f}", xy=(x[0], series["univariate"][0]), xytext=(0, -16),
                textcoords="offset points", ha="center", fontsize=11, color=INK)

    ax.set_xticks(x)
    ax.set_xticklabels(WEEK_LABELS, fontsize=12, color=INK)
    ax.set_xlim(-0.22, len(WEEKS) - 1 + 1.5)
    ax.set_ylim(0.68, 2.82)
    ax.set_yticks([1.0, 1.5, 2.0, 2.5])
    ax.tick_params(axis="y", labelsize=11, colors=MUTED, length=0)
    ax.tick_params(axis="x", length=0, pad=8)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)

    ax.set_title(
        "How wrong the forecast of a flu season's peak is, by the week it is made",
        fontsize=16, color=INK, pad=46, loc="left",
    )
    ax.text(
        0, 1.085,
        "Average miss on the peak, in percentage points of doctor visits for flu-like illness. Lower is better.",
        transform=ax.transAxes, fontsize=11.5, color=MUTED,
    )
    ax.text(
        0, 1.035,
        "19 US flu seasons, 2003-04 to 2024-25, each season held out in turn.",
        transform=ax.transAxes, fontsize=11.5, color=MUTED,
    )
    ax.set_xlabel("week of the flu season at which the forecast is made (the season starts in early October)",
                  fontsize=11.5, color=MUTED, labelpad=12)

    fig.tight_layout()
    fig.savefig(OUT, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    draw(load())
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB)")
