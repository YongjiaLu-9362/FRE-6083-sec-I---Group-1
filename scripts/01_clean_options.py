"""Step 1: Clean and normalize the Kaggle AAPL historical options CSVs.

Reads the two raw CSVs (bracketed headers, blanks, mixed types), converts
numeric fields explicitly, splits the wide call/put columns into tidy
(option_type) rows, computes mid/spread prices and quality flags, and writes
`data/processed/options_clean.parquet`.

Raw files are preserved untouched. Quote timestamps are kept as both unix
time and date.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "historical_options" / "aapl_kaggle_v4"
OUT_DIR = ROOT / "data" / "processed"
OUT = OUT_DIR / "options_clean.parquet"

RAW_FILES = [RAW / "aapl_2016_2020.csv", RAW / "aapl_2021_2023.csv"]

NUMERIC_COLS = [
    "QUOTE_UNIXTIME", "UNDERLYING_LAST", "EXPIRE_UNIX", "DTE", "STRIKE",
    "STRIKE_DISTANCE", "STRIKE_DISTANCE_PCT",
    "C_DELTA", "C_GAMMA", "C_VEGA", "C_THETA", "C_RHO", "C_IV",
    "C_VOLUME", "C_LAST", "C_BID", "C_ASK",
    "P_DELTA", "P_GAMMA", "P_VEGA", "P_THETA", "P_RHO", "P_IV",
    "P_VOLUME", "P_LAST", "P_BID", "P_ASK",
]

# Columns kept per option leg (greeks kept for reference; IV is vendor-supplied
# and NOT used as our computed IV).
LEG_COLS = ["BID", "ASK", "LAST", "VOLUME", "IV", "DELTA", "GAMMA", "VEGA", "THETA"]


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().strip("[]").strip() for c in df.columns]
    return df


def load_raw(path: Path) -> pd.DataFrame:
    # engine='pyarrow' is much faster on these ~300MB files; utf-8-sig strips BOM.
    df = pd.read_csv(path, engine="pyarrow", encoding="utf-8-sig",
                     dtype_backend="numpy_nullable")
    return normalize_columns(df)


def to_numeric(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def melt_legs(df: pd.DataFrame) -> pd.DataFrame:
    """Wide row (call+put fields) -> two tidy rows per quote."""
    base_cols = ["QUOTE_UNIXTIME", "QUOTE_DATE", "UNDERLYING_LAST",
                 "EXPIRE_DATE", "EXPIRE_UNIX", "DTE", "STRIKE",
                 "STRIKE_DISTANCE", "STRIKE_DISTANCE_PCT"]
    base = df[[c for c in base_cols if c in df.columns]].copy()

    def leg(prefix: str, otype: str) -> pd.DataFrame:
        out = base.copy()
        out["option_type"] = otype
        for suffix in LEG_COLS:
            src = f"{prefix}_{suffix}"
            if src in df.columns:
                out[suffix.lower()] = df[src]
        return out

    calls = leg("C", "call")
    puts = leg("P", "put")
    tidy = pd.concat([calls, puts], ignore_index=True)
    return tidy


def add_derived(df: pd.DataFrame) -> pd.DataFrame:
    df["mid"] = (df["bid"] + df["ask"]) / 2.0
    df["spread"] = df["ask"] - df["bid"]
    df["spread_pct"] = df["spread"] / df["mid"].where(df["mid"] > 0)
    df["quote_date"] = pd.to_datetime(df["QUOTE_DATE"], errors="coerce").dt.date
    df["expire_date"] = pd.to_datetime(df["EXPIRE_DATE"], errors="coerce").dt.date
    df["dte"] = df["DTE"]
    return df


def add_flags(df: pd.DataFrame) -> pd.DataFrame:
    df["flag_zero_bid"] = df["bid"] == 0
    df["flag_missing_bid_ask"] = df["bid"].isna() | df["ask"].isna()
    df["flag_crossed"] = df["bid"] > df["ask"]
    df["flag_dte_nonpositive"] = df["dte"] <= 0
    df["flag_missing_mid"] = df["mid"].isna() | (df["mid"] <= 0)
    # Usable quote: positive uncrossed bid/ask, positive DTE, finite mid.
    df["usable"] = (
        ~df["flag_missing_bid_ask"] & ~df["flag_crossed"]
        & ~df["flag_zero_bid"] & ~df["flag_dte_nonpositive"]
        & ~df["flag_missing_mid"]
    )
    return df


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    for path in RAW_FILES:
        print(f"Reading {path.name} ...", flush=True)
        raw = load_raw(path)
        print(f"  {len(raw):,} rows, {len(raw.columns)} cols")
        raw = to_numeric(raw, NUMERIC_COLS)
        frames.append(raw)

    wide = pd.concat(frames, ignore_index=True)
    print(f"Combined wide rows: {len(wide):,}")

    tidy = melt_legs(wide)
    del wide, frames
    print(f"Tidy rows (call+put): {len(tidy):,}")

    tidy = add_derived(tidy)
    tidy = add_flags(tidy)

    # Final column order
    keep = [
        "QUOTE_UNIXTIME", "quote_date", "UNDERLYING_LAST",
        "expire_date", "EXPIRE_UNIX", "dte", "STRIKE",
        "STRIKE_DISTANCE", "STRIKE_DISTANCE_PCT",
        "option_type", "bid", "ask", "mid", "spread", "spread_pct",
        "last", "volume", "iv", "delta", "gamma", "vega", "theta",
        "flag_zero_bid", "flag_missing_bid_ask", "flag_crossed",
        "flag_dte_nonpositive", "flag_missing_mid", "usable",
    ]
    tidy = tidy[[c for c in keep if c in tidy.columns]]

    tidy.to_parquet(OUT, index=False)
    print(f"Wrote {OUT} ({len(tidy):,} rows)")

    # Summary stats for the log
    summary = {
        "rows": int(len(tidy)),
        "call_rows": int((tidy["option_type"] == "call").sum()),
        "put_rows": int((tidy["option_type"] == "put").sum()),
        "quote_dates": int(tidy["quote_date"].nunique()),
        "first_date": str(tidy["quote_date"].min()),
        "last_date": str(tidy["quote_date"].max()),
        "usable_rows": int(tidy["usable"].sum()),
        "usable_pct": round(100 * tidy["usable"].mean(), 2),
        "flag_counts": {c: int(tidy[c].sum()) for c in tidy.columns if c.startswith("flag_")},
    }
    print(summary)


if __name__ == "__main__":
    main()
