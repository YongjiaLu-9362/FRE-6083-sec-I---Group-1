"""Download AAPL prices and produce reproducible historical volatility outputs."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf


def calculate_volatility(prices: pd.DataFrame, ewma_lambda: float = 0.94) -> pd.DataFrame:
    """Use adjusted close; all volatility estimates are annualized with 252 days."""
    if not 0 < ewma_lambda < 1:
        raise ValueError("ewma_lambda must lie between 0 and 1")
    if "Adj Close" not in prices:
        raise ValueError("Input needs an 'Adj Close' column")
    out = prices.copy().sort_index()
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    out = out.loc[~out.index.duplicated(keep="last")]
    out["Adj Close"] = pd.to_numeric(out["Adj Close"], errors="coerce")
    out = out.loc[out["Adj Close"].gt(0)].copy()
    if out.empty:
        raise ValueError("No positive adjusted close prices")
    out["log_return"] = np.log(out["Adj Close"] / out["Adj Close"].shift(1))
    for window in (21, 63, 252):
        out[f"hv_{window}"] = out["log_return"].rolling(window, min_periods=window).std(ddof=1) * np.sqrt(252)
    # RiskMetrics-style EWMA variance: today's estimate uses returns through today.
    squared = out["log_return"].pow(2)
    out["ewma_vol"] = np.sqrt(squared.ewm(alpha=1 - ewma_lambda, adjust=False, min_periods=21).mean() * 252)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="Inclusive date, YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="Exclusive date, YYYY-MM-DD")
    parser.add_argument("--lambda-ewma", type=float, default=0.94)
    parser.add_argument("--input-csv", type=Path, help="Use a local CSV with Date and Adj Close instead of downloading")
    args = parser.parse_args()
    start, end = pd.Timestamp(args.start), pd.Timestamp(args.end)
    if end <= start:
        parser.error("--end must be later than --start")
    if args.input_csv:
        prices = pd.read_csv(args.input_csv, index_col="Date", parse_dates=True)
    else:
        prices = yf.download("AAPL", start=args.start, end=args.end, auto_adjust=False, progress=False, multi_level_index=False)
    if prices.empty:
        raise SystemExit("No price data returned. Check dates, network, or --input-csv.")
    prices = prices.loc[(prices.index >= start) & (prices.index < end)]
    result = calculate_volatility(prices, args.lambda_ewma)
    raw_dir, processed_dir, output_dir = Path("data/raw"), Path("data/processed"), Path("outputs")
    for directory in (raw_dir, processed_dir, output_dir):
        directory.mkdir(parents=True, exist_ok=True)
    prices.to_csv(raw_dir / "aapl_daily_prices.csv", index_label="Date")
    result.to_csv(processed_dir / "aapl_historical_volatility.csv", index_label="Date")

    ax = result["Adj Close"].plot(figsize=(11, 4), title="AAPL adjusted close")
    ax.set_ylabel("USD")
    ax.figure.tight_layout()
    ax.figure.savefig(output_dir / "aapl_price.png", dpi=160)
    plt.close(ax.figure)

    ax = result[["hv_21", "hv_63", "hv_252", "ewma_vol"]].plot(figsize=(11, 5), title="AAPL annualized historical volatility")
    ax.set_ylabel("Volatility")
    ax.figure.tight_layout()
    ax.figure.savefig(output_dir / "aapl_volatility.png", dpi=160)
    plt.close(ax.figure)

    # Identify high/low periods using 21-day volatility quantiles, retaining dates.
    hv = result["hv_21"].dropna()
    if not hv.empty:
        thresholds = hv.quantile([0.1, 0.9])
        periods = pd.concat([
            hv.loc[hv <= thresholds.loc[0.1]].rename("hv_21").to_frame().assign(regime="low"),
            hv.loc[hv >= thresholds.loc[0.9]].rename("hv_21").to_frame().assign(regime="high"),
        ]).sort_index()
        periods.to_csv(processed_dir / "aapl_volatility_regimes.csv", index_label="Date")
    print(f"Saved {len(result)} daily rows, {result.index.min().date()} through {result.index.max().date()}")


if __name__ == "__main__":
    main()
