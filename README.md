# Market Cycle Clock

[Explore the clock on The Imbalance](https://theimbalance.net/cycle-clock/)

This independent reconstruction follows U.S. growth and inflation pressure and describes subsequent stock returns. It uses a nine-zone framework inspired by Renaissance Macro Research. The choices of data, calculations and presentation are independent. There is no affiliation or endorsement.

## Read the clock

Use the month picker, keyboard, timeline or replay button. The Returns grid shows annualized monthly returns and the count of matched months. The border follows the selected reading. Switch to Path to locate the selected month on two historical percentile scales. Its path covers the previous year where available. Each axis is divided at one third and two thirds. Select any zone to compare its market outcomes with all three zones in its inflation row and with all readings.

The clock records historical associations. Data can be revised, and the latest reading can move as new reports arrive. Historical readings are reconstructions using the current vintage. They do not constitute a live trading record. See [FRED's guide to vintages](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html).

## Data and construction

1. `fetch_data.py` checks the FRED tables or API and the Kenneth R. French Data Library. It validates dates, coverage, series identities, source formats, numerical ranges and history. A failed download can use a verified local snapshot within the freshness limits. `output/feeds.json` records checks, observation dates, revisions, cache status and hashes. The site shows the source dates and status.
2. `clock.py` computes annual changes in industrial production, payrolls, income excluding transfers, real sales, three-month-average housing starts, claims and the unemployment rate. Unemployment is measured in percentage points. Claims and unemployment are inverted for scoring. Claims require all weeks ending in a calendar month. Real personal income and manufacturing and trade sales enter one month later. The two Philadelphia Fed factory survey indexes are three-month means with half weight each.
3. The price axis includes the six-month change in annual growth of headline and core CPI, commodity PPI and hourly earnings of private production and nonsupervisory workers. It also includes the annual growth rate of WTI crude. Inflation pressure is distinct from a CPI inflation rate.
4. Each transformed series is ranked against earlier valid observations, counting ties as half and requiring 36 earlier values. Monthly ranks are averaged using available weights only. Missing inputs remain missing. Growth requires six of nine observations and the price axis requires three of five. Before January 1973 the growth minimum is five for calibration. After three-month smoothing, each axis is ranked against its own earlier history with at least 60 prior observations. Scores are available from January 1973. The same coordinates determine the chart and historical groups.
5. `audit.py` verifies that removing later data does not change earlier scores. It checks the sensitivity of each month by excluding one of the available indicators from its full three-month window while holding the original reference distribution fixed.
6. `outcomes.py` reserves month `t+1` for releases and compounds returns for 3, 6 or 12 months starting in `t+2`. A 12-month outcome for November therefore runs January through December of the next year. Only complete matching stock and bill windows count. A decline of at least 10% is measured from a running peak at month ends, including starting wealth. Windows overlap. Runs count distinct unbroken stretches of eligible months. Transitions count all observations with a reading at `t+h` and consequently have their own denominators.
7. `build_page.py` publishes a self-contained fragment and a standalone page. `tools/check_outputs.py` independently verifies sources, history, integrity of ranks, groups, window counts and transitions before weekly publication.

## Overlap and long episodes

Each eligible reading has equal weight in the main results. An episode lasting many months therefore has more influence than a short one. The second calculation (`runMean`) averages returns within each continuous stretch of a given zone or row, then averages the stretch means. Only readings in the selected sample with complete return windows count. A continuous stretch that straddles the start or end of a sample is trimmed to that sample.

The maximum count of disjoint holding periods (`disjoint`) picks the earliest eligible window, skips all later windows that would reuse a return month, and repeats. A second calculation works backward from the latest window to check the count. Neither separate episodes nor disjoint windows guarantee statistical independence. The comparison download includes both diagnostics. The all-month benchmark is a single continuous series, so no separate stretch mean is shown there.

## Annualized monthly returns

Each reading contributes one calendar month of broad U.S. stock market total return from the French Data Library. We leave a month for publication, so a November reading contributes only the following January return. The sample starts on the **reading date** in January 1973 or January 2000. The last eligible reading is two months before the latest return. We require complete stock and Treasury bill data for the paired month.

The `monthly` table in `output/clock.json` groups these pairs by sample (`all` or `2000`), then by zone (`00` through `22`), inflation row (`row0`, `row1`, `row2`) or all readings (`all`). Each eligible month has equal weight. For decimal returns `r`, the reported rates are percentages rounded to two decimal places after calculation.

- `annualized` is `100 × (exp(12 × mean(log(1 + r))) − 1)`. It expresses the geometric average monthly return at a yearly rate.
- `mean` is the arithmetic average one-month return, `100 × mean(r)`.
- `positive` is the percentage of months with a gain. Flat months stay in the denominator.
- `n` counts paired months. `spells` counts distinct consecutive stretches of readings in the group with at least one measured outcome. Empty groups have zero counts and null rates.

The annualized rate combines individual months that can be years apart. It can magnify a handful of unusual returns. Use the separate 12-month outcomes to see actual cumulative returns over complete years following a reading. Neither calculation represents a trading record.

## Sources

- [FRED, Federal Reserve Bank of St. Louis](https://fred.stlouisfed.org/). Series IDs and direct links are in the dashboard and `output/feeds.json`. Recession dates use the [USREC](https://fred.stlouisfed.org/series/USREC) series and can be updated retrospectively.
- [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html). The [U.S. research factors](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html) provide the value-weighted U.S. market excess return and one-month Treasury bill return. Adding these gives the stock total return. The build downloads these inputs locally and publishes only aggregate comparisons. Keep the monthly market file out of version control.
- Source providers retain their rights to the underlying data. The code license applies to the project's code.

## Rebuild

```sh
python -m pip install -r requirements.txt
python fetch_data.py data
python -m unittest discover
python clock.py data output/clock.json
python audit.py data output/audit.json
python build_page.py --prev prev_clock.json
python build_page.py --prev prev_clock.json --standalone --out docs/index.html
python tools/check_outputs.py prev_clock.json output/clock.json
```

See [UPDATE.md](UPDATE.md) for refresh and recovery. Rebuild both editions whenever the interface changes. The public site picks up `output/cycle_clock.html` and `output/clock.json` on the next site build.

## Changes to earlier editions

The previous full-sample calibration and the separate real-time column have been replaced by one expanding calculation. Current values never supply earlier months with missing data. The public page focuses on historical distributions, including downside outcomes, and drops the old trading stances, backtests, sector rankings and claims of forecasting confidence. Statistics from earlier editions are not directly comparable.
