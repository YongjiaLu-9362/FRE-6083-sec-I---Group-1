"""Step 3: Historical volatility measures and forward realized-vol labels.

Builds a daily vol series on the trading-day grid from `returns_daily.parquet`:

- Rolling-window realized vol: std of daily log returns over trailing
  10/20/60 days, annualized by sqrt(252).
- EWMA vol: RiskMetrics-style exponentially weighted variance with
  lambda = 0.94 (alpha = 0.06), annualized by sqrt(252).
- Forward realized vol label: annualized realized vol over the NEXT 21
  trading days, sqrt(252/21 * sum(r^2)) — the forecast target used by the
  IV-vs-HV comparison and the trading strategy.

All series share the same date index so downstream steps can join on `date`.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RETURNS = ROOT / "data" / "processed" / "returns_daily.parquet"
OUT_DIR = ROOT / "data" / "processed"
OUT = OUT_DIR / "vol_daily.parquet"

TRADING_DAYS = 252
ROLL_WINDOWS = [10, 20, 60]
EWMA_LAMBDA = 0.94
FWD_HORIZON = 21


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    rets = pd.read_parquet(RETURNS, columns=["date", "log_ret"])
    rets = rets.sort_values("date").reset_index(drop=True)
    r = rets["log_ret"]

    out = rets[["date"]].copy()
    out["log_ret"] = r

    # Trailing rolling realized vol (annualized std of daily log returns)
    for w in ROLL_WINDOWS:
        out[f"rv_{w}d"] = r.rolling(w, min_periods=w).std() * np.sqrt(TRADING_DAYS)

    # EWMA variance (RiskMetrics lambda), annualized
    var = r.ewm(alpha=1 - EWMA_LAMBDA, adjust=False, min_periods=ROLL_WINDOWS[0]).var()
    out["ewma_vol"] = np.sqrt(var * TRADING_DAYS)

    # Forward realized vol over next FWD_HORIZON days:
    # sqrt(252/h * sum_{i=t+1..t+h} r_i^2)
    # r2[i] = r^2[i+1]; rolling(21).sum() at index t+20 covers r2[t..t+20]
    # = r^2[t+1..t+21], so shift(-20) places that sum on row t.
    r2 = (r ** 2).shift(-1)
    fwd_ss = r2.rolling(FWD_HORIZON, min_periods=FWD_HORIZON).sum().shift(-20)
    out["fwd_rv_21d"] = np.sqrt(TRADING_DAYS / FWD_HORIZON * fwd_ss)

    out.to_parquet(OUT, index=False)
    print(f"Wrote {OUT}: {len(out):,} rows "
          f"({out['date'].min()} -> {out['date'].max()})")

    valid = out.dropna(subset=["rv_20d", "ewma_vol"])
    summary = {
        "rows": int(len(out)),
        "first_date": str(out["date"].min()),
        "last_date": str(out["date"].max()),
        "rows_with_rv20_ewma": int(len(valid)),
        "mean_rv20d": round(float(valid["rv_20d"].mean()), 4),
        "mean_rv60d": round(float(out["rv_60d"].mean()), 4),
        "mean_ewma": round(float(valid["ewma_vol"].mean()), 4),
        "mean_fwd_rv21d": round(float(out["fwd_rv_21d"].mean()), 4),
        "corr_rv20_vs_fwd": round(float(valid["rv_20d"].corr(out.loc[valid.index, "fwd_rv_21d"])), 4),
        "corr_ewma_vs_fwd": round(float(valid["ewma_vol"].corr(out.loc[valid.index, "fwd_rv_21d"])), 4),
    }
    print(summary)


if __name__ == "__main__":
    main()
