
"""
Albert's - Historical Market Inputs

Download Treasury yields from FRED
and AAPL stock/dividend history from Yahoo Finance.
"""

from pathlib import Path

import pandas as pd
import yfinance as yf


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"

OUT.mkdir(parents=True, exist_ok=True)

START = "2015-01-01"
END = "2023-05-01"


# ============================================================
# 1. Download historical Treasury yields
# ============================================================

SERIES = [
    "DGS1MO",
    "DGS3MO",
    "DGS6MO",
    "DGS1",
    "DGS2",
    "DGS3",
]

frames = []

for series in SERIES:

    print(f"Downloading {series} ...")

    url = (
        "https://fred.stlouisfed.org/graph/fredgraph.csv"
        f"?id={series}&cosd={START}&coed={END}"
    )

    rate = pd.read_csv(url)

    rate.columns = ["date", series]

    rate["date"] = pd.to_datetime(rate["date"])

    rate[series] = pd.to_numeric(
        rate[series],
        errors="coerce"
    )

    rate = rate.set_index("date")

    frames.append(rate)


rates = pd.concat(
    frames,
    axis=1
).sort_index()

# Convert percentage values to decimals
rates = rates / 100

rates.to_csv(
    OUT / "treasury_yields_raw.csv"
)

# Fill non-publication days using past observations only
calendar = pd.date_range(
    START,
    END,
    freq="D"
)

rates = rates.reindex(calendar).ffill()

rates.index.name = "date"

rates.to_parquet(
    OUT / "treasury_yields.parquet"
)

print("\n=== Treasury Yields ===")
print(rates.tail())

print("\nMissing values:")
print(rates.isna().sum())

print("\n=== Treasury Yield Statistics ===")
print(rates.describe())


# ============================================================
# 2. Download historical stock and dividend data
# ============================================================

print("\nDownloading AAPL history ...")

ticker = yf.Ticker("AAPL")

stock = ticker.history(
    start=START,
    end=END,
    auto_adjust=False,
    actions=True,
    raise_errors=True
)

if stock.empty:
    raise ValueError("No AAPL stock data returned.")

if stock.index.tz is not None:
    stock.index = stock.index.tz_localize(None)

stock.index.name = "date"

stock.to_parquet(
    OUT / "aapl_market_history.parquet"
)

print("\n=== AAPL Stock History ===")
print(stock.tail())

print("\n=== AAPL Dividend History ===")
print(
    stock.loc[
        stock["Dividends"] > 0,
        ["Close", "Dividends", "Stock Splits"]
    ].to_string()
)

print("\n=== Stock Split Events ===")
print(
    stock.loc[
        stock["Stock Splits"] > 0,
        ["Close", "Stock Splits"]
    ].to_string()
)

print("\n=== Market Input Download Completed ===")
print(f"Output directory: {OUT}")
