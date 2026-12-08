# AAPL implied vs. historical volatility — Member 1

This branch prepares the stock-price and historical-volatility portion of the group project. It does not yet contain market data. The date range is chosen when the script runs.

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
