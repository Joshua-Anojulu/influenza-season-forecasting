# Influenza Season Forecasting

Flu comes back almost every winter in the United States, but not equally hard. In the worst week of a
season, between 2% and 8% of all doctor visits are for flu-like illness. This project asks how early one
can tell how high that peak will be, and in which week it will come, from the numbers that the CDC
publishes every week.

It is ongoing research, advised by Dr. Subhro Mitra. It studies past seasons and is not a flu forecast
to act on.

**The result so far:** in late December, a model that only adds up the flu seen so far misses the
height of the peak by 1.12 percentage points of doctor visits on average. Always guessing the
historical average misses by 1.34. By mid January an even simpler rule, taking the highest week so far,
beats my model with 0.84 against 0.92. And nothing I tried can say in which week the peak will come.

![Line chart of the average miss on the height of the flu peak, for forecasts made in late November, late December and mid January. My model goes from 1.26 to 1.12 to 0.92. The highest week so far starts at 2.67, falls steeply and ends just below my model at 0.84. Guessing the historical average is a flat dashed line at 1.34. Prophet, a ready-made model, stays near 1.9.](docs/severity_error_by_week.png)

My model (blue) is ahead of both simple rules in November and December. In mid January 7 of the 19
seasons have already peaked. For those, the highest week so far (orange) no longer has to forecast, it
only has to look.

## Try it

The CDC files are not in this repo. Nothing here needs them:

```bash
pip install -r requirements.txt   # Python 3.14
python -m pytest tests -q         # the rules, the results and the numbers this page pins
python tools/dry_run.py           # all eight notebooks on invented data, under a minute
```

To repeat the study with the real files, follow [START_HERE.md](START_HERE.md).

## What came out

Three findings, and two smaller ones.

**1. Prophet is far too sure of itself.** Prophet is a widely used ready-made forecasting model. Its 80%
range for the height of the peak should catch about 8 of 10 real peaks. It caught between 5.9% and
10.5% of them, depending on the week. The reason is that it prolongs the rise it has seen, so most
of its ranges end up near the highest peak of the other seasons. In late December 14 of 17 seasons
peaked below the range, and the median gap was 2.20 points.

![For each of 17 seasons a blue bar shows the range Prophet gave in late December and an orange dot shows the real peak. Most bars sit between 7% and 7.5% of doctor visits, while the dots are spread from 2.3% to 7.5%. Only the 2017-18 dot lies inside its bar. The dots of 2007-08 and 2024-25 are just outside.](docs/prophet_range_vs_truth.png)

**2. The height of the peak can be forecast a little, from one number.** A straight line on the sum of the
season so far misses by 1.26, 1.12 and 0.92 points in late November, late December and mid January,
against 1.34 for the historical average. Nothing I added helped in a way I trust:

- The dominant virus strain made it worse every time (1.28, 1.19, 0.98), and so did strain together
  with vaccine coverage, which exists for 14 seasons.
- The last four weeks instead of the whole sum were better in late November (1.12) and worse after
  that (1.19, 1.07).
- A bell curve fitted to the season so far was worse than the historical average.
- Wider models reach lower errors at some weeks, for example 0.58 in mid January. But that one puts 11
  columns on 14 seasons and uses numbers that are published late, so I report it and do not rely on it.

**3. The week of the peak cannot, at least not here.** The best simple rules miss it by 3.3 to 3.8 weeks
and land within one week of it in at most 37% of seasons. No model beats that in a way that holds up.
Prophet names the last week of the season in all 57 fits, because its curve never turns down. ARIMA seems
to win in mid January, 3.0 weeks off against 6.0 for the highest week so far. But it only names a week in
7 of the 12 seasons that are still open, and the 5 it leaves out have a higher mean peak, 5.75 against
4.29. Against the historical average on the same 7 seasons its lead is 0.29 weeks. The full account is in
[results/05_survivorship.md](results/05_survivorship.md).

**Two smaller ones.** I sorted the seasons into low, moderate and high with thresholds the CDC has
published (4.4, 6.6 and 8.6% of visits). That is an approximation: the CDC also counts hospital stays and
deaths, and I have hospital stays only from 2009 and no deaths. It gives the CDC's own label in 9 of 12
seasons, and in 9 of 10 without the 2009 pandemic season and the one before it. And a random forest that
predicts the label shows no demonstrated advantage over putting the thresholds on the straight line. The
bootstrap interval of the difference
includes zero in late December and mid January, and in late November it starts at +0.003.

## How it works

A forecast is made at week 8, 12 or 16 of the season, which starts in early October. It may use the season
up to that week and nothing after it. The straight line for a season is fitted on the other seasons only.
ARIMA and Prophet are fitted on the season itself, up to that week, and take nothing but an upper limit
from the others.

Three decisions carry the study:

- **The peak is measured on a 3-week average.** Around New Year the share of flu visits jumps for one
  week, because of how visits are reported over the holidays. In 5 of 22 seasons that one week was the
  raw maximum and would have set the date of the peak.
- **The cut-off is one function**, `through_week` in [src/flu_season.py](src/flu_season.py). The features
  read a season through it, and notebooks 06 to 08 test it by sabotage: they overwrite every value after
  the cut-off with nonsense, build the features again, and stop if one has changed. For ARIMA and Prophet,
  [results/05_audit.json](results/05_audit.json) lists the last week that each of the 114 fits has seen.
- **A model has to beat a rule that knows as much as it does.** In week 12 its rival is the highest of
  the 12 weeks seen so far, and not only the historical average, which knows nothing about the season.

Of 22 complete seasons, 19 are modeled. The 2009 pandemic season, the season before it and 2020-21 are
held out and scored on their own in [results/05_special_cases.md](results/05_special_cases.md).

## The notebooks

Eight notebooks with pandas, statsmodels, Prophet and scikit-learn, and one module with the rules they
share. They are committed without outputs. What they found is in the files on the right.

| Notebook | What it does | Results |
|---|---|---|
| [01 data inventory](notebooks/01_data_inventory.ipynb) | reads the six national sources and writes down their quirks | |
| [02 cleaning](notebooks/02_cleaning.ipynb) | season calendar, peaks, virus strains | |
| [03 eda](notebooks/03_eda.ipynb) | pictures of the data | [all seasons](figures/01b_trajectory_small_multiples.png), [holiday spike](figures/02_holiday_correction_qc.png) |
| [04 baselines](notebooks/04_baselines.ipynb) | the simple rules every model has to beat | [table](results/04_baseline_summary.md) |
| [05 forecasting](notebooks/05_forecasting.ipynb) | ARIMA and Prophet, Prophet's ranges, the audit | [tables](results/05_forecasting_summary.md), [forecasts](figures/10_D1_forecast_overlay.png) |
| [06 regression and curve](notebooks/06_regression_and_curve.ipynb) | the straight line, the ridge, the bell curve | [tables](results/06_regression_curve_summary.md), [chart](figures/09_severity_by_W.png) |
| [07 features and hypothesis](notebooks/07_features_and_hypothesis.ipynb) | recent weeks against the whole sum, wider models | [tables](results/07_features_summary.md) |
| [08 severity tiers](notebooks/08_severity_tiers.ipynb) | low, moderate, high, the classifier, a regional map | [tiers](results/08_tier_validation.md), [classifier](results/08_severity_classifier.md), [map](figures/12_D2_severity_heatmap.png) |

[slides/](slides) holds the findings deck, [docs/plans/](docs/plans) the plans and reviews behind notebooks
05 to 08.

## How it is checked

GitHub runs the whole suite on every push to `main`: `python -m pytest tests -q --notebooks`.

- The shared rules are tested on seasons small enough to check by hand.
- The committed results are recomputed from each other, and the numbers on this page are compared with them.
- All eight notebooks are run on invented CDC files. The invented weeks carry the real peak of every
  season. So whatever depends on the peaks alone has to come out as committed, for example the 1.34 of
  the historical average and the whole report on the severity tiers.

What this cannot show is that the numbers from the real weekly data are right. That takes the CDC files
and a new run.

## Limits

- There are 19 seasons to learn from. Everything here is descriptive, three decision weeks were looked
  at, and the intervals are wide.
- The CDC corrects its numbers for weeks after it first publishes them. I use the corrected ones. A
  forecaster in December had a first version, and got strain, hospital and vaccine numbers even later.
- Leaving one season out also means learning from later seasons, which a real forecaster cannot do.
- I have no model I trust that beats the highest week so far in mid January. A curve that is fitted before
  the peak cannot see the turn. That would take a model of how the flu spreads.
- ARIMA gives no ranges in this setup, so everything about ranges is about Prophet.
- Which of the three weeks to put first is still an open decision.

## Data

All of it is public CDC data, and this project is not affiliated with the CDC. The models are national.

| Source | What it gives | From |
|---|---|---|
| FluView / ILINet | share of doctor visits for flu-like illness, the target | 2003, weekly |
| NREVSS | which virus strains the labs found | 2003, weekly |
| FluSurv-NET | hospitalization rates | 2009, weekly |
| FluVaxView | vaccine coverage | 2009, monthly |
| ILINet by region | one figure, no model | 2003, weekly |

Two quirks to know before repeating this. NREVSS changed its reporting in 2015-16, so the strain series
has to be stitched from two files. And FluVaxView changed the name of its all-ages group in 2023-24, so a
filter on the old name silently loses the newest seasons.

## Background

- Reich NG et al. (2019). A collaborative multiyear, multimodel assessment of seasonal influenza forecasting in the United States. *PNAS* 116(8), 3146-3154.
- Biggerstaff M et al. (2018). Results from the second year of a collaborative effort to forecast influenza seasons in the United States. *Epidemics* 24, 26-33.
- Biggerstaff M et al. (2018). Systematic assessment of multiple routine and near real-time indicators to classify the severity of influenza seasons and pandemics in the United States. *Am J Epidemiol* 187(5), 1040-1050. doi:10.1093/aje/kwx334. The source of the severity thresholds.
- Viboud C & Vespignani A. (2019). The future of influenza forecasts. *PNAS* 116(8), 2802-2804.

## Acknowledgment

Research project advised by Dr. Subhro Mitra.
