# Implied vs. Historical Volatility: AAPL Volatility Surface and Trading Strategies

**FRE-6083-sec-I — Group 1**

## 1. Data

| Dataset | Source | Coverage |
|---|---|---|
| AAPL historical options (call+put quotes, bid/ask, vendor IV/Greeks) | Kaggle `kylegraupe/aapl-options-data-2016-2020` v4 (CC0) | 2016-01-04 → 2023-03-31, 1,563,515 quote rows (3.13M option legs) |
| AAPL daily OHLCV + dividends/splits | Yahoo Finance via `yfinance` | 2015-01-02 → 2023-04-28 |
| VIX daily close | Yahoo Finance via `yfinance` | 2015-01 → 2023-05 |

After cleaning (bracketed headers, blanks, crossed/zero quotes), **2.80M usable option legs** across **1,823 quote dates**; **1,811 days** have full alignment with the return/vol series (10 option dates fall on market holidays and drop out).

Pipeline: `scripts/01`–`08` produce `data/processed/*.parquet`; figures in `results/figures/`; metrics in `results/*.csv`. Full run log: `logs/session_log.md`.

## 2. Methodology

- **Historical volatility**: rolling 10/20/60-day realized vol (annualized std of daily log returns, √252) and EWMA (RiskMetrics λ=0.94), computed on dividend/split-adjusted closes.
- **Implied volatility**: own Black-Scholes inversion (Newton-Raphson on mid prices, flat r=2%, q=0.6%, T=DTE/365). 82.2% of usable quotes converge; failures concentrate in deep-ITM/low-vega contracts, so all surface/strategy work uses **OTM options only**.
- **Surface conventions**: moneyness `ln(K/S)`; ATM = |ln(K/S)| ≤ 0.02; wings = 0.08–0.25; DTE buckets 0-30/30-60/60-90/90-180/180-365/365+.
- **Forward realized vol label**: √(252/21 · Σ r²) over the next 21 trading days.
- **Corporate action**: AAPL 4:1 split (2020-08-31) handled explicitly — dataset lists strikes in then-current terms; trades spanning the split are matched at strike/4 with P&L converted to post-split units.

## 3. Volatility surface, smile and skew

- The average surface (`surface_mean_iv.png`) shows the classic equity shape: IV rises steeply in the put wing, a mild call-wing slope, and a term structure that is typically upward- or humped.
- Smiles steepen sharply in stressed regimes: 2020-03-18 median IV was **58%** vs ~33% in calm periods (`smile_examples.png`, `term_structure.png`).
- **Skew is persistent**: OTM put-wing IV exceeds ATM by ~8 vol points on average (`skew_timeseries.png`). In high-VIX regimes (≥23) the whole smile shifts up and steepens relative to low-VIX regimes (≤13) (`regime_smiles.png`).

## 4. IV vs HV/RV

Over 1,811 days (2016-2023):

- Mean vols: IV 27.9% | RV20 27.1% | EWMA 27.8% | forward RV 27.2%.
- **Variance risk premium**: IV exceeds forward realized vol on **62.7%** of days (median spread +2.4 vol pts; mean +0.7 dragged by crash days).
- IV correlates more tightly with *current* vol (corr vs RV20 = 0.74, vs EWMA = 0.77) but also leads it: corr(IV, fwd RV) = **0.64** vs 0.50 for both HV measures.

## 5. Trading strategy backtest

**Strategy**: when ATM IV (~30d) exceeds trailing 20d RV by a margin, sell a 30-DTE OTM strangle (nearest strikes, expiry closest to 30d), hold 21 days or to expiry, one position at a time. Conservative fills: sell at **bid**, buy back at **ask**.

| margin (vol pts) | trades | win% | avg ret/trade | total return | Sharpe | max DD |
|---|---|---|---|---|---|---|
| 0 | 68 | 38% | -1.28% | -61.2% | -0.82 | -63.2% |
| 2 | 64 | 42% | -1.05% | -52.3% | -0.67 | -56.7% |
| 3 | 61 | 44% | -0.79% | -42.2% | -0.50 | -48.4% |
| 5 | 56 | 48% | -0.50% | -28.1% | -0.33 | -36.8% |

Mid-price fills (margin 3) still lose (-37.9%, Sharpe -0.43), so the result is not a cost artifact. Worst trades cluster around the COVID crash — unhedged short vol has a fat left tail that the ~0.7-vol-pt average premium does not compensate for on a single name.

## 6. Additional challenge: does IV forecast RV better than HV?

Predicting next-21d realized vol (n=1,811):

| predictor | RMSE | MAE | corr |
|---|---|---|---|
| **IV (ATM ~30d)** | **0.101** | **0.067** | **0.636** |
| RV 10d | 0.140 | 0.101 | 0.512 |
| RV 20d | 0.133 | 0.093 | 0.496 |
| RV 60d | 0.140 | 0.095 | 0.343 |
| EWMA (0.94) | 0.127 | 0.089 | 0.490 |

Diebold–Mariano tests (Newey-West, lag 20): IV significantly outperforms every HV benchmark (p = 0.0002–0.011). **Yes — implied volatility is a materially better forecast of future realized volatility than historical volatility.**

## 7. Limitations

- **HV's poor forecastability**: trailing windows react slowly to vol regime shifts; EWMA helps but still lags. IV embeds the market's forward-looking information (supply/demand, skew, event risk).
- **VRP ≠ free money**: IV exceeding RV on average reflects a risk premium for bearing crash/vol-spike risk, not an arbitrage. The backtest shows naive harvesting loses to tail events.
- **Model/data caveats**: flat r/q assumptions; vendor IV/Greeks unverified (we recompute IV); no open interest; 10 holiday quote dates dropped; American early exercise and assignment ignored; intrinsic fallback for expired/unquoted legs; no delta hedging; single-underlying concentration; sample ends 2023-03 (no 2022-rate-shock/Q4-2023+ regimes in options data).
- **Strategy scope**: results apply to this simple signal; defined-risk structures, delta hedging, or regime filters could change conclusions.

## 8. Reproduce

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements-data.txt scipy matplotlib
python scripts/download_historical_options.py
python scripts/download_aapl.py --start 2015-01-01 --end 2023-05-01
python scripts/01_clean_options.py && python scripts/02_stock_returns.py \
  && python scripts/03_historical_vol.py && python scripts/04_implied_vol.py \
  && python scripts/05_surface_smile.py && python scripts/06_iv_vs_rv.py \
  && python scripts/07_strategy_backtest.py && python scripts/08_forecast_comparison.py
```
