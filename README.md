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
