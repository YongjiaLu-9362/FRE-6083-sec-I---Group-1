# Diff Summary: Current Implementation vs Previous Branch

**Date:** 2026-12-10  
**Comparison:** Current implementation (scripts/01-08) vs Previous Branch (albert_* scripts)

---

## Executive Summary

The current implementation is a **complete, end-to-end pipeline** that addresses all problem statement requirements, including data cleaning, IV calculation, surface/smile analysis, IV vs RV comparison, trading strategy backtest, and forecast accuracy testing. 

The previous branch contains **partial, unexecuted code** focused on data cleaning, IV calculation, ATM IV extraction, and volatility surface/smile visualization, but **lacks critical components** for:
- Historical/realized volatility calculation
- IV vs RV comparison
- Trading strategy backtest
- Forecast accuracy comparison (Diebold-Mariano tests)

**The previous branch appears to have never been fully executed** - no processed parquet files exist in its data folder, meaning the analysis outputs (CSVs, figures) may be from a different environment or incomplete runs.

---

## 1. Project Structure Comparison

### Current Implementation
```
fre_6083_project/
├── data/
│   ├── historical_options/    # Raw Kaggle data
│   ├── processed/             # 6 parquet files (cleaned options, IV, vol, VIX, skew)
│   └── snapshots/             # AAPL stock data from yfinance
├── scripts/
│   ├── 01_clean_options.py    # Data cleaning
│   ├── 02_stock_returns.py    # Returns calculation
│   ├── 03_historical_vol.py   # RV & EWMA
│   ├── 04_implied_vol.py      # BS IV inversion
│   ├── 05_surface_smile.py    # Surface, smile, skew, regimes
│   ├── 06_iv_vs_rv.py         # IV vs RV comparison
│   ├── 07_strategy_backtest.py # Trading strategy
│   ├── 08_forecast_comparison.py # Forecast accuracy
│   ├── download_aapl.py       # Data downloader
│   └── download_historical_options.py
├── results/
│   ├── figures/               # 9 PNG files
│   ├── backtest_summary.csv
│   ├── dm_tests.csv
│   ├── forecast_comparison.csv
│   └── iv_vs_rv_stats.csv
├── logs/
│   └── session_log.md         # Complete execution log
└── report.md                  # Final report
```

### Previous Branch
```
previous_branch/
├── data/
│   └── historical_options/    # Raw Kaggle data ONLY
│       └── aapl_kaggle_v4/
├── scripts/
│   ├── albert_data_cleaning.py
│   ├── albert_iv_solver.py
│   ├── albert_atm_iv.py
│   ├── albert_volatility_surface.py
│   ├── albert_smile_skew.py
│   ├── albert_market_inputs.py # Treasury yields + stock data
│   ├── albert_iv_charts.py
│   ├── albert_sensitivity.py
│   ├── download_aapl.py
│   └── download_historical_options.py
├── outputs/albert/            # 17 CSV files (but no source parquet)
├── figures/albert/            # 26 PNG/PDF files
└── README.md
```

**Key Observation:** Previous branch has `outputs/` and `figures/` but **no `data/processed/` parquet files**. This suggests the scripts were either:
1. Run in a different environment and outputs were copied
2. Never run to completion
3. Processed data was deleted

---

## 2. Script-by-Script Comparison

### 2.1 Data Cleaning

| Aspect | Current (01_clean_options.py) | Previous (albert_data_cleaning.py) |
|--------|-------------------------------|-------------------------------------|
| **Input** | 2 CSVs from Kaggle | 2 CSVs from Kaggle |
| **Output** | `options_clean.parquet` (92 MB) | `aapl_options_cleaned.parquet` (not found) |
| **Method** | PyArrow engine, explicit numeric coercion | pandas with error coercion |
| **Tidy format** | melt into option_type rows | melt into option_type rows |
| **Flags** | 5 quality flags + composite `usable` | Filters applied directly (rows removed) |
| **Retention** | Keeps all rows with flags (89.65% usable) | Removes bad rows (89.65% retention) |
| **Row count** | 3,127,030 tidy rows | 2,803,327 final rows (after filtering) |

**Differences:**
- Current keeps all rows with flags for auditability; previous filters rows out
- Current uses PyArrow for faster loading on large files
- Both achieve similar usable rates (~89.65%)

### 2.2 Market Inputs

| Aspect | Current | Previous (albert_market_inputs.py) |
|--------|---------|------------------------------------|
| **Script** | Integrated in `02_stock_returns.py` | Separate script |
| **Treasury yields** | NOT used (flat r=2%) | Downloads from FRED (DGS1MO-DGS3) |
| **Dividend yield** | Flat q=0.6% | Calculated from yfinance dividends |
| **Stock data** | yfinance (adjusted close) | yfinance (with dividends/splits) |
| **Risk-free approach** | Simplified (flat rate) | More sophisticated (term structure interpolation) |

**Assessment:** Previous branch has a more sophisticated market inputs approach (time-varying rates, interpolated yields), but current implementation uses a reasonable simplification (flat 2% rate, 0.6% dividend yield) which is common for short-dated equity options where rate sensitivity is small.

### 2.3 Stock Returns

| Aspect | Current (02_stock_returns.py) | Previous |
|--------|-------------------------------|----------|
| **Script** | EXISTS | N/A (no equivalent) |
| **Output** | `returns_daily.parquet` | N/A |
| **Method** | Log returns from adjusted close | N/A |
| **Alignment** | Checks option quote dates vs trading calendar | N/A |

**Missing in Previous:** No dedicated stock returns calculation script. This is critical for:
- Historical volatility calculation
- Forward realized volatility labels
- Strategy backtest

### 2.4 Historical Volatility

| Aspect | Current (03_historical_vol.py) | Previous |
|--------|-------------------------------|----------|
| **Script** | EXISTS | N/A (no equivalent) |
| **Output** | `vol_daily.parquet` | N/A |
| **Metrics** | RV 10/20/60d, EWMA(0.94), fwd 21d RV | N/A |
| **Bug fix** | Fixed fwd_rv_21d off-by-20 error | N/A |

**Missing in Previous:** No historical volatility calculation. This is a **critical gap** for:
- IV vs RV comparison
- Trading strategy signal generation
- Forecast accuracy testing

### 2.5 Implied Volatility

| Aspect | Current (04_implied_vol.py) | Previous (albert_iv_solver.py) |
|--------|-------------------------------|--------------------------------|
| **Method** | Newton-Raphson (vectorized) | Bisection (vectorized, batched) |
| **Rate/Div** | Flat r=2%, q=0.6% | Time-varying (interpolated from Treasury, calculated from dividends) |
| **Convergence** | 60 iterations, tol=1e-4 | 45 iterations, tol=1e-6 |
| **Bounds check** | Intrinsic + upper bound | Intrinsic + upper bound |
| **Output** | `options_iv.parquet` (2.8M rows) | `aapl_options_with_iv.parquet` (not found) |
| **Success rate** | 82.2% iv_ok | 94.8% solved (per report, but data missing) |
| **IV range** | Median 33.1%, p5 21.0%, p95 61.5% | N/A (data missing) |

**Differences:**
- Previous uses more sophisticated rate/div inputs
- Previous uses bisection (slower but guaranteed convergence) vs Newton-Raphson (faster)
- Previous reports higher success rate (94.8% vs 82.2%), but this cannot be verified without the parquet file
- Current uses flat assumptions (documented as reasonable for short-dated options)

### 2.6 ATM IV Extraction

| Aspect | Current | Previous (albert_atm_iv.py) |
|--------|---------|----------------------------|
| **Script** | Integrated in 05_surface_smile.py | Separate script |
| **Method** | OTM options, |mny|<=0.02 for ATM | Interpolate across strikes, combine call/put |
| **Term structure** | DTE buckets, interpolation | Total variance interpolation across maturities |
| **Output** | Daily ATM IV series in `iv_skew_daily.parquet` | `aapl_atm_iv_30d.csv` (exists in outputs) |
| **Coverage** | 1,823 dates | 1,813 dates (per report) |
| **Mean IV** | 27.9% | 27.8% (per report) |

**Similarity:** Both produce 30-day ATM IV series with similar mean values. The approaches differ but yield comparable results.

### 2.7 Volatility Surface

| Aspect | Current (05_surface_smile.py) | Previous (albert_volatility_surface.py) |
|--------|-------------------------------|----------------------------------------|
| **Method** | Heatmap of average IV by mny/DTE bucket | 3D surface plots via scipy.interpolate.griddata |
| **Dates shown** | 4 example dates | 3 scenario dates (low vol, high vol, validation) |
| **Output** | `surface_mean_iv.png` (heatmap) | Multiple 3D surface PNGs/PDFs |
| **OTM filter** | Yes (ITM IV excluded) | Yes (OTM preferred) |

**Differences:**
- Current uses 2D heatmap; previous uses 3D surface visualization
- Both filter to OTM options (correct approach)
- Visual style differs but both show volatility surface

### 2.8 Smile and Skew

| Aspect | Current (05_surface_smile.py) | Previous (albert_smile_skew.py) |
|--------|-------------------------------|--------------------------------|
| **Method** | Smile slices by moneyness, skew = put-wing - ATM | Interpolate fixed-maturity smiles, skew = IV_90 - IV_110 |
| **Regimes** | Based on VIX quartiles | Based on ATM IV quartiles |
| **Output** | `smile_examples.png`, `skew_timeseries.png`, `regime_smiles.png` | Multiple smile PNGs/PDFs, regime comparison |
| **Curvature** | Not calculated | Calculated (curvature = (IV_90+IV_110)/2 - IV_100) |
| **Sensitivity** | N/A | `albert_sensitivity.py` for narrow vs wide skew |

**Differences:**
- Previous has more detailed skew/curvature analysis with sensitivity checks
- Current uses VIX for regime definition (more market-based); previous uses ATM IV
- Previous has curvature metric which current lacks

### 2.9 IV vs RV Comparison

| Aspect | Current (06_iv_vs_rv.py) | Previous |
|--------|----------------------------|----------|
| **Script** | EXISTS | N/A (no equivalent) |
| **Output** | `iv_vs_rv_stats.csv`, time series & scatter plots | N/A |
| **Metrics** | IV vs fwd_rv_21d spread, volatility risk premium | N/A |
| **Findings** | Mean spread +0.7 vol pts, IV > RV 62.7% of days | N/A |

**Missing in Previous:** No IV vs RV comparison. This is a **critical gap** for:
- Understanding volatility risk premium
- Informing trading strategy design
- Problem statement requirement

### 2.10 Trading Strategy Backtest

| Aspect | Current (07_strategy_backtest.py) | Previous |
|--------|-----------------------------------|----------|
| **Script** | EXISTS | N/A (no equivalent) |
| **Strategy** | Short strangle when IV - rv_20d > margin | N/A |
| **Output** | `backtest_summary.csv`, `equity_curve.png` | N/A |
| **Metrics** | Sharpe, max DD, win rate, total return | N/A |
| **Findings** | Strategy unprofitable (negative Sharpe) | N/A |
| **Bug fixes** | 4 critical bugs fixed (split, expiry, valuation) | N/A |

**Missing in Previous:** No trading strategy backtest. This is a **critical gap** for:
- Problem statement requirement
- Evaluating volatility trading opportunities
- Risk-adjusted performance assessment

### 2.11 Forecast Accuracy Comparison

| Aspect | Current (08_forecast_comparison.py) | Previous |
|--------|------------------------------------|----------|
| **Script** | EXISTS | N/A (no equivalent) |
| **Output** | `forecast_comparison.csv`, `dm_tests.csv` | N/A |
| **Metrics** | RMSE, MAE, correlation, bias | N/A |
| **Statistical test** | Diebold-Mariano (Newey-West) | N/A |
| **Findings** | IV significantly better than HV (DM-significant) | N/A |

**Missing in Previous:** No forecast accuracy comparison. This is a **critical gap** for:
- "Additional challenge" in problem statement
- Determining if IV is a better forecast than HV
- Formal statistical testing

### 2.12 Visualization Scripts

| Aspect | Current | Previous (albert_iv_charts.py) |
|--------|---------|--------------------------------|
| **Script** | Integrated in analysis scripts | Separate dedicated script |
| **Output** | 9 PNGs in results/figures/ | 26 PNGs/PDFs in figures/albert/ |
| **Content** | Surface, smiles, term structure, skew, regimes, equity curve, forecast comparison | ATM IV history, smiles, surfaces, regime comparisons |

**Comparison:** Previous has more extensive visualization (26 files vs 9), but current has figures for the missing components (backtest, forecast comparison).

---

## 3. Data Files Comparison

### Current Implementation - Processed Data
```
data/processed/
├── options_clean.parquet        # 92 MB, 3.1M rows
├── options_iv.parquet           # 37 MB, 2.8M rows
├── returns_daily.parquet        # 164 KB, 2,095 rows
├── vol_daily.parquet            # 134 KB, 2,095 rows
├── vix_daily.parquet            # 64 KB, 2,105 rows
└── iv_skew_daily.parquet        # 99 KB, 1,823 rows
```

### Previous Branch - Processed Data
```
data/processed/  # DOES NOT EXIST
```

**Critical Issue:** The previous branch has **no processed parquet files**. The scripts reference files like:
- `aapl_options_cleaned.parquet`
- `aapl_options_with_iv.parquet`
- `treasury_yields.parquet`
- `aapl_market_history.parquet`
- `aapl_fixed_maturity_smiles.parquet`

But these files are **not present** in the `previous_branch/data/` folder. This means:
1. The scripts were never run in this environment
2. The outputs in `outputs/albert/` and `figures/albert/` were generated elsewhere
3. The code cannot be reproduced without the intermediate parquet files

### Current Implementation - Results
```
results/
├── figures/
│   ├── surface_mean_iv.png
│   ├── smile_examples.png
│   ├── term_structure.png
│   ├── skew_timeseries.png
│   ├── regime_smiles.png
│   ├── iv_vs_rv_scatter.png
│   ├── iv_vs_vol_timeseries.png
│   ├── equity_curve.png
│   └── forecast_comparison.png
├── backtest_summary.csv
├── dm_tests.csv
├── forecast_comparison.csv
└── iv_vs_rv_stats.csv
```

### Previous Branch - Outputs
```
outputs/albert/ (17 CSV files)
├── aapl_atm_iv_30d.csv
├── aapl_daily_smile_skew.csv
├── aapl_surface_*_observations.csv (3 files)
├── atm_iv_by_expiration_and_type.csv
├── daily_atm_term_structure.csv
├── atm_iv_report.json
├── data_cleaning_report.json
├── iv_solver_report.json
├── market_regime_skew_summary.csv
├── sensitivity_analysis_summary.csv
├── smile_skew_report.json
├── volatility_surface_summary.csv
└── annual_atm_iv_statistics.csv

figures/albert/ (26 PNG/PDF files)
├── aapl_30day_atm_iv_history.png/pdf
├── aapl_average_smile_by_regime.png/pdf
├── aapl_curvature_by_regime.png/pdf
├── aapl_skew_by_regime.png/pdf
├── aapl_smile_*.png/pdf (4 dates)
├── aapl_smile_comparison.png/pdf
├── aapl_surface_*.png/pdf (3 dates)
└── aapl_surface_comparison.png/pdf
```

---

## 4. Problem Statement Coverage

| Requirement | Current | Previous | Gap? |
|-------------|---------|----------|------|
| Download historical stock and option data | ✅ Yes | ✅ Yes | No |
| Calculate historical volatility (rolling & EWMA) | ✅ Yes | ❌ No | **Yes** |
| Calculate implied volatility (Black-Scholes) | ✅ Yes | ✅ Yes | No |
| Construct implied volatility surface | ✅ Yes | ✅ Yes | No |
| Analyze volatility smile and skew | ✅ Yes | ✅ Yes | No |
| Compare implied vs historical/realized volatility | ✅ Yes | ❌ No | **Yes** |
| Develop volatility-based trading strategy | ✅ Yes | ❌ No | **Yes** |
| Backtest strategy (Sharpe, max DD, returns) | ✅ Yes | ❌ No | **Yes** |
| Discuss limitations of historical volatility | ✅ Yes (in report.md) | ❌ No | **Yes** |
| Additional: IV vs HV forecast comparison | ✅ Yes (DM test) | ❌ No | **Yes** |

**Summary:** Current implementation covers **all 10 requirements**. Previous branch covers only **4/10 requirements** (40% coverage).

---

## 5. Key Differences in Methodology

### 5.1 Risk-Free Rate and Dividend Yield

| Aspect | Current | Previous |
|--------|---------|----------|
| **Risk-free rate** | Flat 2% (period average) | Time-varying, interpolated from Treasury yields (DGS1MO-DGS3) |
| **Dividend yield** | Flat 0.6% (continuous) | Calculated from TTM dividends / stock price |
| **Justification** | Simplified, reasonable for short-dated options | More sophisticated, matches market conditions |

**Assessment:** Previous approach is more theoretically sound, but current simplification is acceptable for short-dated equity options where rate sensitivity is small. The IV difference from this assumption is likely minimal.

### 5.2 IV Solver Method

| Aspect | Current | Previous |
|--------|---------|----------|
| **Algorithm** | Newton-Raphson | Bisection |
| **Iterations** | 60 | 45 |
| **Tolerance** | 1e-4 price | 1e-6 price |
| **Batching** | Vectorized | Vectorized (200k batches) |
| **Convergence** | 82.2% success | 94.8% success (reported) |

**Assessment:** Newton-Raphson is faster but may fail on flat vega (deep ITM). Bisection is slower but more robust. The higher reported success rate in previous cannot be verified without data.

### 5.3 ATM IV Construction

| Aspect | Current | Previous |
|--------|---------|----------|
| **Method** | Filter OTM, |mny|<=0.02 for ATM | Interpolate across strikes, combine call/put |
| **Term structure** | DTE buckets with interpolation | Total variance interpolation |
| **No extrapolation** | Yes | Yes |
| **Coverage** | 1,823 dates | 1,813 dates |

**Assessment:** Both approaches are valid. Previous uses more sophisticated interpolation (total variance), which is theoretically better for term structure.

### 5.4 Market Regime Definition

| Aspect | Current | Previous |
|--------|---------|----------|
| **Metric** | VIX quartiles | ATM IV quartiles |
| **Justification** | Market-wide volatility measure | Asset-specific volatility |

**Assessment:** VIX is more representative of market regime; ATM IV is more asset-specific. Both are reasonable choices.

---

## 6. Bugs and Issues Identified

### Current Implementation - Bugs Fixed (from session_log.md)

1. **Forward RV calculation (Step 3):** Off-by-20 error in `fwd_rv_21d` sum window. Fixed via `.shift(-20)`.
2. **BS price vectorization (Step 4):** Used `if is_call:` on array. Fixed with `np.where`.
3. **Date type mismatch (Step 5):** `quote_date` is `datetime.date` but example dates were strings.
4. **Operator precedence (Step 5):** Missing parens in otm condition.
5. **Pandas 3.x compatibility (Step 5):** `Interval.interval` doesn't exist.
6. **VIX MultiIndex (Step 5):** VIX parquet has MultiIndex columns.
7. **AAPL 4:1 split (Step 7):** Strike/underlying mismatch across 2020-08-31 split.
8. **Expiry tie (Step 7):** Multiple expiries share a strike in DTE band.
9. **Expired-contract valuation (Step 7):** Used exit-date spot instead of expiry spot.
10. **P&L booking date (Step 7):** Booked at exit instead of min(exit, expiry).

### Previous Branch - Potential Issues

1. **No processed data files:** Scripts reference parquet files that don't exist in the folder.
2. **No historical volatility:** Missing Step 3 equivalent makes IV vs RV comparison impossible.
3. **No stock returns:** Missing Step 2 equivalent makes RV calculation impossible.
4. **No trading strategy:** Missing backtest logic.
5. **No forecast comparison:** Missing Diebold-Mariano testing.
6. **Unverified outputs:** CSV/JSON reports exist but cannot be verified against source data.

---

## 7. What Previous Branch Got Right

1. **More sophisticated market inputs:** Treasury yield interpolation and dividend yield calculation.
2. **More robust IV solver:** Bisection method with higher reported success rate.
3. **Better ATM IV construction:** Total variance interpolation is theoretically superior.
4. **More extensive visualization:** 26 figures vs 9, including curvature analysis.
5. **Sensitivity analysis:** Narrow vs wide skew comparison.
6. **Curvature metric:** Measures smile convexity.

---

## 8. What Previous Branch Got Wrong (Missing)

1. **No historical volatility calculation:** Critical for IV vs RV comparison.
2. **No stock returns calculation:** Required for RV and forward RV.
3. **No IV vs RV comparison:** Required by problem statement.
4. **No trading strategy backtest:** Required by problem statement.
5. **No forecast accuracy comparison:** Required by "additional challenge".
6. **No processed data files:** Scripts cannot be reproduced.
7. **No final report:** No comprehensive writeup.
8. **No session log:** No execution tracking.

---

## 9. Recommendations

### For Previous Branch to be Complete

1. **Run the data cleaning script** to generate `aapl_options_cleaned.parquet`
2. **Run the market inputs script** to generate treasury yields and stock history
3. **Run the IV solver** to generate `aapl_options_with_iv.parquet`
4. **Add stock returns calculation** (equivalent to Step 2)
5. **Add historical volatility calculation** (equivalent to Step 3)
6. **Add IV vs RV comparison** (equivalent to Step 6)
7. **Add trading strategy backtest** (equivalent to Step 7)
8. **Add forecast accuracy comparison** (equivalent to Step 8)
9. **Write a final report** covering all problem statement requirements

### For Current Implementation to Incorporate Previous Branch Strengths

1. **Consider time-varying rates:** Replace flat r=2% with interpolated Treasury yields.
2. **Consider dynamic dividend yield:** Replace flat q=0.6% with calculated TTM yield.
3. **Add curvature metric:** Calculate smile convexity as in previous branch.
4. **Add sensitivity analysis:** Compare narrow vs wide skew.
5. **Use total variance interpolation:** For term structure construction.

---

## 10. Conclusion

The **current implementation is complete and addresses all problem statement requirements**, while the **previous branch is incomplete and missing critical components**. The previous branch has more sophisticated approaches for certain aspects (market inputs, IV solver, ATM IV construction), but these advantages are undermined by:

1. Missing execution (no processed data files)
2. Missing key components (historical vol, backtest, forecast comparison)
3. Inability to reproduce results

The current implementation, while using some simplifications (flat rates/dividends), provides a **fully reproducible, end-to-end pipeline** that delivers all required analyses and results.

**Verdict:** Use the current implementation as the primary deliverable. Consider incorporating the more sophisticated market inputs and interpolation methods from the previous branch as future enhancements.
