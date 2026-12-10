"""Step 2: Build the AAPL daily return series aligned to option quote dates.

Uses the AAPL market history from market inputs (aapl_market_history.parquet)
which is consistent with the rates/dividends used in IV calculation.
The yfinance data includes split- and dividend-adjusted close for total returns.

Each trading day's return r_t = ln(AdjClose_t / AdjClose_{t-1}) is
stamped with its calendar date.

Alignment convention: options are quoted at ~16:00 ET, essentially at the
same instant as the daily close, so each option quote date maps to the
same-day close-to-close return (i.e., the return ending on that date).
Forward-looking realized-vol labels will be built in Step 3.

Outputs:
- data/processed/returns_daily.parquet  (one row per trading day)
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
STOCK = PROC / "aapl_market_history.parquet"
OUT = PROC / "returns_daily.parquet"


def main() -> None:
    PROC.mkdir(parents=True, exist_ok=True)

    # Load stock history from market inputs (consistent with IV calculation)
    px = pd.read_parquet(STOCK)
    px.index.name = "date"
    px = px.reset_index()
    px["date"] = pd.to_datetime(px["date"]).dt.date
    px = px.sort_values("date").reset_index(drop=True)

    # Total-return log returns from dividend/split-adjusted close.
    px["log_ret"] = np.log(px["Close"] / px["Close"].shift(1))
    px["ret"] = px["Close"].pct_change()

    rets = px[["date", "Open", "High", "Low", "Close", "Volume",
               "Dividends", "Stock Splits", "log_ret", "ret"]].copy()
    rets.to_parquet(OUT, index=False)
    print(f"Wrote {OUT}: {len(rets):,} trading days "
          f"({rets['date'].min()} -> {rets['date'].max()})")

    # --- Alignment check against option quote dates ---
    opts = pd.read_parquet(
        PROC / "options_clean.parquet",
        columns=["quote_date"],
    ).drop_duplicates()
    px_dates = set(rets["date"])
    opt_dates = set(opts["quote_date"])
    missing = sorted(opt_dates - px_dates)
    print(f"Option quote dates: {len(opt_dates):,}; "
          f"missing from price calendar: {len(missing)}")
    if missing:
        print("  first missing:", missing[:10])

    # Coverage of the aligned window
    aligned = sorted(d for d in opt_dates if d in px_dates)
    print(f"Aligned window: {aligned[0]} -> {aligned[-1]} "
          f"({len(aligned):,} option dates with price data)")

    summary = {
        "trading_days": int(len(rets)),
        "first_date": str(rets["date"].min()),
        "last_date": str(rets["date"].max()),
        "mean_log_ret": float(rets["log_ret"].mean()),
        "daily_vol": float(rets["log_ret"].std()),
        "option_dates_total": len(opt_dates),
        "option_dates_missing_prices": len(missing),
        "aligned_first": str(aligned[0]),
        "aligned_last": str(aligned[-1]),
    }
    print(summary)


if __name__ == "__main__":
    main()
