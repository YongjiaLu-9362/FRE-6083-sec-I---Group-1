# FRE-6083-sec-I---Group-1

AAPL implied vs. historical volatility: volatility surfaces and trading strategies.

## Historical options dataset

`data/historical_options/aapl_kaggle_v4/` contains Kyle Graupe's Kaggle AAPL historical daily options dataset (version 4):

- `aapl_2016_2020.csv`: 1,015,352 rows, 2016-01-04 through 2020-12-31.
- `aapl_2021_2023.csv`: 548,163 rows, 2021-01-04 through 2023-03-31.
- `source.zip`: original downloaded archive, retained unchanged.
- `source_manifest.json`: dataset URL, version and verified SHA-256.
- `initial_audit.json`: initial row counts, dates, missing values and quote-quality checks.

Total: 1,563,515 rows and 1,823 distinct quote dates. Each row contains BOTH a call and a put for the same strike/expiration. This is not a count of unique contracts.

Source: https://www.kaggle.com/datasets/kylegraupe/aapl-options-data-2016-2020
The publisher lists CC0: Public Domain. Retain source attribution in research.

Raw CSV and ZIP files are stored locally and excluded from Git. The repository tracks the downloader, source manifest and audit only. After cloning, run the command below to obtain the same verified data.

## Reproduce the download

From the project root (Python 3 and curl required; no Python packages needed):

```bash
python3 scripts/download_historical_options.py
```

The script downloads version 4 if the archive is absent, verifies its pinned checksum and extracts the two CSVs. It reuses an existing archive. If the archive changes, it stops rather than silently accepting a different dataset.

To import an already downloaded copy:

```bash
python3 scripts/download_historical_options.py --archive /path/to/downloaded.zip
```

## Fields and initial validation

33 columns include quote timestamps, underlying price, expiration, strike, days to expiry, call/put bid and ask, last price, volume, IV, Greeks and quoted sizes. Open interest is NOT included. IV is supplied by the source, not independently calculated by this project.

Headers have brackets and whitespace. Values can contain blanks; normalize column names and explicitly convert numeric fields. The files are not guaranteed to be date-sorted. Preserve the originals and write cleaned data separately.

Initial checks found no duplicate quote-time/expiration/strike keys within either CSV. Missing values, zero bids and crossed quotes exist. Exchange-calendar completeness, split/contract adjustments, quote timing, pricing consistency and trade-path coverage still require validation before backtesting. Source IV must not be treated as independently verified.

## Research period

Proposed main sample: 2016–2022; optional additional validation: Q1 2023. Instructor acceptance of this older window is not yet confirmed. There are no 2023 Q2–2026 historical options in this dataset.

Companion stock returns, corporate actions, rates and dividend assumptions must be aligned with the historical option sample. The option underlying-price column is not a substitute for a verified adjusted-return series. Future realized-volatility labels need stock data beyond the last option observation.

## Other downloader

`scripts/download_aapl.py` remains available for Yahoo daily stock prices and CURRENT option chains. It does not retrieve historical options. Install its dependencies with:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-data.txt
python scripts/download_aapl.py --start 2015-01-01 --end 2023-05-01
```

The end date applies only to stock prices and is exclusive; options are always current. This command creates a new timestamped `data/snapshots/` directory. The initial `2026-12-10T035521Z` snapshot was removed from this project at the user's request.

---

## Member 1: historical volatility

This branch prepares the stock-price and historical-volatility portion of the group project. The date range is chosen when the script runs.

## Set up

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run a 10-year example (the end date is exclusive):

```bash
python historical_volatility.py --start 2016-12-07 --end 2026-12-08
```

If Yahoo is unavailable, export a CSV with `Date` and `Adj Close` columns and run:

```bash
python historical_volatility.py --start 2016-12-07 --end 2026-12-08 --input-csv path/to/aapl.csv
```

The script saves the downloaded/loaded prices in `data/raw/`, analysis columns and high/low volatility dates in `data/processed/`, and two PNG charts in `outputs/`. The current CSV and PNG deliverables are included in this branch so the team can reproduce and inspect the analysis.

## Calculations

- Adjusted close accounts for splits and dividends. Daily log return is `ln(P_t / P_(t-1))`.
- `hv_21`, `hv_63`, and `hv_252` are sample standard deviations of trailing daily log returns multiplied by `sqrt(252)`. The first complete estimate appears after the specified number of returns.
- `ewma_vol` is `sqrt(252 × EWMA(r_t²))`, with decay `lambda = 0.94` by default and a 21-return warm-up. Change it using `--lambda-ewma`. This zero-mean version is common in risk measurement; document any alternative used by the group.
- `aapl_volatility_regimes.csv` flags dates in the bottom/top decile of 21-day volatility within the selected sample. These are descriptive labels, not independent predictions.
- Values are decimal annualized volatility (for example, `0.25` means 25%). The estimate dated *t* includes the return on *t*; shift it one trading day when using it to forecast or trade at *t*.

## Historical option data needed by Members 2–4

For a true historical IV series and options backtest, obtain **dated option chains**, not today's chain. Request 5–10 years of AAPL daily quotes with at least: quote date/time, contract identifier, call/put, strike, expiration, bid, ask, volume, open interest, underlying price at the same snapshot, and corporate-action/contract-adjustment information. Risk-free rates and dividend assumptions are also needed for Black–Scholes IV. Keep raw vendor files and a data dictionary; align option and stock timestamps before analysis.

**Recommended access path:** Ask the instructor or NYU library which historical options product the class can use, including Bloomberg terminal export or Cboe DataShop. NYU's WRDS access FAQ currently says NYU's OptionMetrics subscription was cancelled, so WRDS eligibility alone does not establish access to that dataset. Cboe DataShop's *Option EOD Summary* offers historical end-of-day bid/ask snapshots and a sample download, but full history is a paid product. Yahoo/yfinance exposes currently listed expirations and their chains; it does not provide the historical daily chain needed for this backtest. A current chain may help demonstrate a one-day surface, but cannot be treated as a 5–10 year IV history.

Once a source is chosen, Member 2 can filter crossed/zero/stale quotes, use `(bid + ask)/2`, and calculate IV. Members 3–4 need the quote-date series and historical option prices for forecast tests and executable backtests.

To save a **current one-day sample** of listed AAPL option chains for Member 2's initial surface work, run `python current_option_chain.py`. It records the retrieval timestamp, expiration, and option type. It is not a substitute for historical quotes, and `lastTradeDate` is the last trade time rather than the quote observation time.

Sources: [NYU WRDS FAQ](https://guides.nyu.edu/wrds/faqs), [Cboe Option EOD Summary](https://datashop.cboe.com/option-eod-summary), [OptionMetrics data description](https://wrds-www.wharton.upenn.edu/pages/about/data-vendors/optionmetrics/), [yfinance option-chain implementation](https://github.com/ranaroussi/yfinance/blob/main/yfinance/ticker.py).

## Member 3: aligned IV and historical volatility

Run `python scripts/align_member3.py` from the configured Python environment. It reuses the stock-price cache; `--refresh-prices` downloads it again.

Main input for Member 3: `data/processed/joyce/aapl_iv_hv_aligned.csv`.
It contains 1,813 matched dates from 2016-01-04 through 2023-03-31: 1,751 main-sample dates in 2016–2022 and 62 validation dates in Q1 2023. Original Member 1 and Member 2 files remain unchanged.

The price cache in `data/raw/joyce/` spans 2014-12-01 through 2023-05-31, supplying a 252-return warm-up and a buffer for future realized-volatility labels. Rolling sample standard deviations and zero-mean EWMA (lambda 0.94) follow Member 1's formulas. EWMA differs initially from the original output because it is initialized using earlier history; small rolling-HV differences can arise from refreshed adjusted prices.

All volatility columns are annualized decimals. Estimates dated t use returns through the close of t, so future forecast labels must begin after t. Albert's `atm_iv_30d` targets 30 CALENDAR days; a 21-trading-day realized-volatility target is only an approximation and requires explicit treatment. Retained `stock_price` is in the original option quote price basis, while `adjusted_close` is for returns; do not mix these price levels for option valuation.

There are 11 stock dates without a corresponding IV observation, listed in `data/processed/joyce/stock_dates_without_iv.csv`. These are excluded, not forward-filled. `alignment_report.json` records coverage and checks. The full stock/HV history is retained in `aapl_hv_with_warmup.csv`; calculate future returns on this full trading-date series rather than on the IV-filtered rows. Date alignment does not independently validate Member 2's IV model or complete Member 3's forecasting analysis.

## Member 3: forecasting results

Create an isolated environment and install `requirements-member3.txt`, then run:

```bash
python scripts/align_member3.py
python scripts/member3_forecasting.py
```

Read `outputs/joyce/member3_report.md` for methods, results and a four-slide presentation outline. The main comparison dataset includes ex-post future RV and must NOT be supplied directly as a trading signal. Give Member 4 `outputs/joyce/member4_forecast_handoff.csv` instead. Figures (PNG/PDF) are under `figures/joyce/`. No profitability claims or Member 4 backtests are included.
