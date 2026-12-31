# Influenza Season Forecasting

Every winter flu in the United States rises to a peak and falls again. This project asks how
early, and how well, that peak can be called while the season is still running, using nothing
but the weekly tally of doctor visits that the CDC publishes. It is research I do with
Dr. Subhro Mitra, and it is not finished.

The honest result so far: standing in late December, with half the season still to come, a
one-variable regression on the flu seen so far misses the size of the peak by 1.12, where
guessing the historical average misses by 1.34 (both in percentage points of doctor visits).
Four weeks later the simplest rule in the study, the highest week seen so far, is better than
my model. Nothing I tried can say in advance *when* the peak will come.

![Line chart of average forecast error against the week the forecast is made. My regression on the season so far falls from 1.26 in late November to 0.92 in mid January. The highest week seen so far starts far worse at 2.67, falls steeply, and crosses below my regression between late December and mid January, ending at 0.84. Guessing the historical average is a flat line at 1.34. Prophet stays near 1.9 at every week.](docs/severity_error_by_week.png)

Each line is the average miss over 19 flu seasons, with every season left out of its own
forecast. The blue line is ahead of both naive rules in November and December, and behind the
orange one by mid January. The machinery buys about six weeks of lead time, and after that a
rule you could apply in your head does better.

Try it without downloading anything:

```bash
python -m pytest tests -q          # recomputes the headline numbers from the committed results
python tools/make_readme_chart.py  # redraws the chart above from those same results
```

## What came out

Three findings, in order of how much I trust them.

**1. The off-the-shelf models are not just wrong, they are confidently wrong.** Prophet's 80%
prediction interval should contain the true peak in about 8 seasons out of 10. It contains it in
between 5.9% and 10.5% of them, depending on the week. The reason is visible in the picture
below: Prophet extrapolates the rise and pins its interval near the highest ILI ever recorded,
so at decision week 12, 14 of 17 seasons peak *below* the bottom of the interval, a median 2.20
points below it. I report this as the project's main affirmative contribution: a planner reading
that interval would brace for a near-record season almost every year.

![Six panels of Prophet forecasts made at season week 12. In each, the red forecast line keeps rising to the end of the season while the grey actual line turns over and falls, and the true peak sits far below the shaded 80% interval.](figures/10_D1_forecast_overlay.png)

**2. Peak size is somewhat forecastable, and the credit belongs to one feature.** Fitting peak
ILI on cumulative ILI through the decision week gives an error of 1.26, 1.12 and 0.92 at weeks
8, 12 and 16, against 1.34 for climatology at every week. Adding the dominant circulating strain
and vaccine coverage to a ridge makes it worse at every week (1.28, 1.19, 0.98), so at this
sample size those two carry no severity signal beyond the ILI curve itself. A symmetric Gaussian
curve fit is worse than climatology everywhere.

The limit of that finding is the orange line in the chart. At week 16 the running maximum scores
0.84 against the regression's 0.92, so my model loses to the plainest baseline exactly where the
numbers look best. Part of the reason is that by week 16 the peak has already happened in 7 of
the 19 seasons: the running maximum is no longer forecasting those seasons, it is reading them.

**3. Peak timing is near the noise floor here.** Every naive rule lands 3.3 to 3.8 weeks from
the true peak week, and hits within one week in at most 37% of seasons (climatology: 3.68 weeks,
26.3%). Nothing I fitted beats that. Prophet's trend never turns over, so its predicted peak is
the last week of the season, 0% within one week. ARIMA appears to win at week 16 (3.00 weeks
against baseline C's 6.00), but peak-week metrics only score forecasts with a locatable peak,
ARIMA locates one in 7 of 12 seasons, and the 5 it drops are the severe ones (mean peak ILI 5.75
against 4.29 for the ones it keeps). Scored against climatology on the same 7 seasons its edge
is 0.29 weeks. The accounting is in `results/05_survivorship.md`; the headline number is not
usable without it.

Two smaller results. Season severity tiers anchored to CDC's published ILI intensity thresholds
(IT50 4.4, IT90 6.6, IT98 8.6, from Biggerstaff et al. 2018) reproduce CDC's own published
classification on 9 of the 12 seasons I could compare against, and 9 of 10 once the two pandemic
seasons are set aside as non-comparable. A random forest on those tiers shows no advantage over
thresholding the regression above: the paired bootstrap interval includes zero at weeks 12 and
16, and its apparent edge is largest at week 8, the week with the least information, which is
what noise looks like.

## How it works

The task is posed as within-season forecasting. Stand at a fixed decision week W, use only the
data a forecaster would have had on that date, forecast the rest of the trajectory, and read the
predicted peak week and peak height off it. Repeating this at W = 8, 12 and 16 (late November,
late December, mid January) gives accuracy against lead time. Validation is leave-one-season-out
over the same 19 seasons throughout.

Three decisions carry the whole thing, so they are the ones the tests guard:

- **Season targets are defined on a 3-week centered mean**, not on the raw weekly series. The ILI
  percentage jumps for a single week around New Year, an artifact of how visits are reported over
  the holidays. In 5 of 22 seasons that single week was the raw maximum and smoothing moved the
  label, so the peak week was being set by the calendar rather than by flu. The raw values are
  kept alongside, and every statement about severity tiers reports both.
- **Features are cut off at the decision week, fit by fit.** `results/05_audit.json` records all
  114 fits with the last week each one saw and the week its peak was read from; no fit saw past
  its cutoff, and no predicted peak was read from the observed region. Cumulative-season features
  are the obvious trap here and the reason this is audited rather than asserted.
- **Every model is compared to the naive rule at its own lead time.** A model at week 12 is
  measured against the within-season baseline at week 12, never against a cross-sectional floor
  that had less information. Every comparison here that looked like a win and then failed that
  test is still reported, with the arithmetic that killed it.

Of 22 complete seasons (2003-04 through 2024-25), 19 are modeled. 2009-10 and 2020-21 (pandemic)
and 2008-09 (the 2009 H1N1 emergence) are held out as labeled special cases and scored separately
in `results/05_special_cases.md` as structural-break stress tests, never pooled with the rest.

## Data

All of it is public CDC surveillance data. This project is not affiliated with the CDC. Every
model is national; regional data enters one figure and nothing else. The raw files are not in the
repository (they are large and the CDC revises them), so `data/raw/` is gitignored and notebook 01
documents the filenames and the loading quirks.

| Source | What it gives | Role | Coverage |
|---|---|---|---|
| FluView / ILINet | outpatient ILI, `% WEIGHTED ILI` | the target | 2003-04 to 2024-25, weekly |
| NREVSS (Combined + Public Health Labs) | circulating strain mix | feature | 2003+, weekly |
| FluSurv-NET | lab-confirmed hospitalization rates | feature | 2009-10+, weekly |
| FluVaxView | vaccine coverage, national, all ages | feature | 2009-10+, monthly |
| ILINet regional | ILI by HHS region | one figure | 2003+, weekly |
| WHO FluNet | strain composition | excluded: 2022+ only, global, redundant with NREVSS | not used |

Two quirks cost me real time and are worth knowing before anyone repeats this. NREVSS changed its
subtype reporting in 2015-16, so a continuous strain series has to be stitched from the Combined
file through 2014-15 and the Public Health Labs file from 2015-16 on; the Clinical Labs file
carries positivity only and is not a subtype source. FluVaxView's all-ages label changed in
2023-24, and coverage is cumulative within a season, so the season value is the maximum over
months and not the latest month number.

## The notebooks

Run in order. Each one reconstructs the cleaned data from notebook 02's logic, and they are
committed without execution outputs.

| | |
|---|---|
| `01_data_inventory.ipynb` | load and audit every source, record the quirks and the exclusions |
| `02_cleaning.ipynb` | MMWR season alignment, smoothed targets, holiday and fragility flags, strain stitch |
| `03_eda.ipynb` | trajectories, peak distributions, strain timeline, missingness map |
| `04_baselines.ipynb` | climatology, persistence, within-season running maximum, strain climatology |
| `05_forecasting.ipynb` | ARIMA and Prophet under the firewall, interval calibration, the audit |
| `06_regression_and_curve.ipynb` | the univariate severity regression, the explanatory ridge, a Gaussian curve fit |
| `07_features_and_hypothesis.ipynb` | lag and rolling features, the recent-ILI hypothesis, grouped ablations |
| `08_severity_tiers.ipynb` | CDC-anchored tiers, the 3-class classifier, the regional heatmap |

`results/` holds every summary as both markdown and JSON, `figures/` the generated figures,
`slides/` the findings deck, `src/flu_season.py` the shared rules in testable form, `tests/` the
checks, `tools/make_readme_chart.py` the chart at the top of this page.

## How this is checked

`python -m pytest tests -q` runs the whole suite in under a second, with no CDC download and no
model fitting. It does two jobs. The first is unit tests of the decisions above: the season
calendar, the smoothed peak target (including a synthetic season with a planted holiday spike),
the decision-week cutoff, and the tier thresholds. The second is recomputing the committed results
from each other: the climatology floor is recomputed from the per-season peaks, the regression's
error from the per-season errors in notebook 07, the tiers from the published thresholds, the
firewall from all 114 audit records, and every number quoted on this page from the JSON it came
from. If a result file and this README ever disagree, the suite fails.

What the suite does not do: it does not re-run the pipeline. Without the CDC files it cannot, so
it cannot catch a bug that is identical in a notebook and in the artifact that notebook wrote.
Re-running is still manual:

```bash
pip install -r requirements.txt
# put the CDC source files in data/raw/ (notebook 01 lists them)
# run notebooks 01 through 08 in order
```

## What this does not settle

The binding constraint is 22 seasons, 19 after the pandemic exclusions. With a sample that small
every comparison here is descriptive: three decision weeks were inspected, the bootstrap intervals
are wide, and I do not claim a ranking of features. Notebook 07's second panel in particular puts
11 columns on 14 seasons, which is reported as high-variance description and nothing more.

Known gaps, in the order they bother me:

- The regression loses to the running maximum at week 16, and I do not have a model that fixes
  that. Capturing the turnover would need a mechanistic model rather than a curve fit, because at
  realistic lead times the peak has not happened yet.
- `src/flu_season.py` is a tested reference implementation of the shared rules, but the notebooks
  still carry their own copies of that logic. Making them import it is the refactor I owe this
  repository.
- Two template deviations are deliberate. `season_week` has no variance as a season-level
  predictor at a fixed W, so it stays the within-season time axis. ARIMA produces no prediction
  intervals in this implementation, so the interval work is Prophet only.
- The decision week to headline (8, 12 or 16) is still open.

## Background

- Reich NG et al. (2019). A collaborative multiyear, multimodel assessment of seasonal influenza forecasting in the United States. *PNAS* 116(8), 3146-3154.
- Biggerstaff M et al. (2018). Results from the second year of a collaborative effort to forecast influenza seasons in the United States. *Epidemics* 24, 26-33.
- Biggerstaff M et al. (2018). Systematic assessment of multiple routine and near real-time indicators to classify the severity of influenza seasons and pandemics in the United States. *Am J Epidemiol* 187(5), 1040-1050. doi:10.1093/aje/kwx334
- Viboud C & Vespignani A. (2019). The future of influenza forecasts. *PNAS* 116(8), 2802-2804.

## Acknowledgment

Advised by Dr. Subhro Mitra. The analysis, the code and the mistakes are mine.
