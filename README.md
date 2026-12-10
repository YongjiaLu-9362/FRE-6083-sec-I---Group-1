# FRE-6083-sec-I---Group-1

AAPL implied vs. historical volatility: volatility surfaces and trading strategies.

## Data acquisition

The project includes a reusable Yahoo Finance downloader using `yfinance`, plus the data already downloaded and checked. No API key is required. Python 3.12 was used for the initial download.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-data.txt
python scripts/download_aapl.py
```

To select a stock-history date range (end is exclusive):

```bash
python scripts/download_aapl.py --start 2016-12-09 --end 2026-12-10
```

The date arguments apply only to stock prices. Options are always the current available chain when the command runs. Each execution creates a new UTC timestamped directory under `data/snapshots/`, preserving previous snapshots. Network access is required. Partial failures are recorded in the report and return a nonzero exit code; inspect the report before using a snapshot.

## Included snapshot

Directory: `data/snapshots/2026-12-10T035521Z/`.
Acquisition began on December 9, 2026 at 10:55:21 PM America/New_York (December 10 UTC).

- Daily stock prices: 2016-12-09 through 2026-12-09, 2,513 rows.
- Current options: 2,813 contracts across 22 expirations (2026-12-11 through 2029-01-19).
- Calls: 1,469; puts: 1,344.
- No duplicate stock dates, missing OHLCV values, or duplicate option contract symbols were found.
- 459 option contracts have zero bids and need filtering before IV estimation.

## Files and conventions

- `aapl_daily_unadjusted.csv/.parquet`: Yahoo OHLCV, Adj Close, dividends and stock splits with `auto_adjust=False`. Yahoo prices may already be split-adjusted; these are not original as-traded prices.
- `aapl_daily_adjusted.csv/.parquet`: OHLC multiplied by Adj Close / Close. Volume and corporate-action columns are retained unchanged.
- `aapl_current_options.csv/.parquet`: contract symbol, strike, last price, bid, ask, volume, open interest, vendor implied volatility, last trade timestamp, option type, expiration and retrieval timestamp. IV is a decimal, not a percentage.
- `aapl_option_expirations.csv`: expirations available during retrieval.
- `download_report.json`: source version, retrieval time, row counts, basic validation and errors.
- `requirements-data.txt`: dependency versions from the successful download environment.

CSV and Parquet contain the same datasets. Stock timestamps retain the exchange timezone; option retrieval timestamps are UTC. Chains are fetched sequentially and are not a simultaneous market snapshot. Last trade time is not bid/ask quote time.

## Research limitations

This download supplies long-term stock prices and a current options snapshot, not 5–10 years of historical option chains. The option IV column comes from Yahoo and has not been independently calculated using Black–Scholes. Quotes may be stale, zero or illiquid; apply suitable filters before constructing a volatility surface. Basic validation does not establish trading-calendar completeness or quote freshness. Yahoo Finance data accessed through yfinance are intended for research and educational use.

The workflow was prepared using the `yfinance-data` skill from https://github.com/himself65/finance-skills/tree/main/plugins/market-analysis/skills/yfinance-data. Running this script does not require the skill to be installed on each teammate's machine.
