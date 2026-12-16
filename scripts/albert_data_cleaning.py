
"""
Albert's - Historical Options Data Cleaning

Project: FRE-6083 Quantitative Methods in Finance
Underlying asset: AAPL
Sample: January 2016 - March 2023
"""

from pathlib import Path
import json

import numpy as np
import pandas as pd


# ============================================================
# 1. Project paths
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = (
    ROOT / "data" / "historical_options" / "aapl_kaggle_v4"
)

OUT_DIR = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "outputs" / "member2"

OUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

FILES = [
    RAW_DIR / "aapl_2016_2020.csv",
    RAW_DIR / "aapl_2021_2023.csv",
]


# ============================================================
# 2. Load and normalize raw data
# ============================================================

def load_data(path):

    print(f"Loading {path.name} ...")

    df = pd.read_csv(
        path,
        skipinitialspace=True,
        low_memory=False
    )

    # Remove brackets and whitespace from column names
    df.columns = (
        df.columns
        .str.strip()
        .str.strip("[]")
        .str.strip()
        .str.lower()
    )

    # Convert blank strings to missing values
    df = df.replace(r"^\s*$", np.nan, regex=True)

    # Convert date columns
    for col in ["quote_date", "expire_date", "quote_readtime"]:
        df[col] = pd.to_datetime(
            df[col],
            errors="coerce"
        )

    # Convert numeric columns
    excluded = {
        "quote_date",
        "expire_date",
        "quote_readtime",
        "c_size",
        "p_size",
    }

    for col in df.columns:

        if col not in excluded:

            df[col] = pd.to_numeric(
                df[col],
                errors="coerce"
            )

    print(f"Loaded {len(df):,} raw rows")

    return df


# ============================================================
# 3. Convert wide format to long format
# ============================================================

def reshape_options(df):

    common_columns = [
        "quote_unixtime",
        "quote_readtime",
        "quote_date",
        "quote_time_hours",
        "underlying_last",
        "expire_date",
        "expire_unix",
        "dte",
        "strike",
    ]

    option_fields = [
        "bid",
        "ask",
        "last",
        "volume",
        "iv",
        "delta",
        "gamma",
        "vega",
        "theta",
        "rho",
        "size",
    ]

    frames = []

    for prefix, option_type in [
        ("c", "call"),
        ("p", "put")
    ]:

        specific_columns = [
            f"{prefix}_{field}"
            for field in option_fields
        ]

        option_df = df[
            common_columns + specific_columns
        ].copy()

        option_df = option_df.rename(
            columns={
                f"{prefix}_{field}": field
                for field in option_fields
            }
        )

        option_df["option_type"] = option_type

        # Preserve source IV for later comparison
        option_df = option_df.rename(
            columns={"iv": "vendor_iv"}
        )

        frames.append(option_df)

    return pd.concat(
        frames,
        ignore_index=True
    )


# ============================================================
# 4. Filter invalid market quotes
# ============================================================

def clean_options(df):

    audit = {
        "initial_quote_records": int(len(df))
    }

    def apply_filter(frame, condition, label):

        before = len(frame)

        frame = frame.loc[condition].copy()

        audit[label] = int(before - len(frame))

        return frame

    # Missing essential fields
    required = [
        "quote_date",
        "quote_unixtime",
        "expire_date",
        "underlying_last",
        "strike",
        "dte",
        "bid",
        "ask",
    ]

    df = apply_filter(
        df,
        df[required].notna().all(axis=1),
        "removed_missing_required_fields"
    )

    # Non-finite numeric values
    numeric_required = [
        "quote_unixtime",
        "underlying_last",
        "strike",
        "dte",
        "bid",
        "ask",
    ]

    df = apply_filter(
        df,
        np.isfinite(df[numeric_required]).all(axis=1),
        "removed_nonfinite_values"
    )

    # Invalid underlying price or strike
    df = apply_filter(
        df,
        (df["underlying_last"] > 0)
        & (df["strike"] > 0),
        "removed_invalid_stock_or_strike"
    )

    # Expired contracts
    df = apply_filter(
        df,
        (df["dte"] > 0)
        & (df["expire_date"] > df["quote_date"]),
        "removed_expired_contracts"
    )

    # Zero or negative bid
    df = apply_filter(
        df,
        df["bid"] > 0,
        "removed_nonpositive_bid"
    )

    # Crossed quotes
    df = apply_filter(
        df,
        df["ask"] >= df["bid"],
        "removed_crossed_quotes"
    )

    # Remove exact duplicate records only
    before = len(df)

    df = df.drop_duplicates()

    audit["removed_exact_duplicates"] = int(
        before - len(df)
    )

    # Flag conflicting records sharing the same quote key
    quote_key = [
        "quote_unixtime",
        "expire_date",
        "strike",
        "option_type",
    ]

    audit["conflicting_key_records"] = int(
        df.duplicated(
            subset=quote_key,
            keep=False
        ).sum()
    )

    # Calculate market midpoint
    df["mid_price"] = (
        df["bid"] + df["ask"]
    ) / 2

    # Calculate bid-ask spread
    df["bid_ask_spread"] = (
        df["ask"] - df["bid"]
    )

    df["relative_spread"] = (
        df["bid_ask_spread"] / df["mid_price"]
    )

    # Preliminary time to maturity
    df["time_to_maturity"] = (
    df["expire_unix"] - df["quote_unixtime"]
) / (365.0 * 86400)

    # Calculate moneyness (K/S)
    df["moneyness"] = (
        df["strike"] / df["underlying_last"]
    )

    df["log_moneyness"] = np.log(
        df["moneyness"]
    )

    # Main sample versus additional validation sample
    df["sample"] = np.where(
        df["quote_date"] < pd.Timestamp("2023-01-01"),
        "main",
        "validation"
    )

    audit["final_quote_records"] = int(len(df))

    audit["retention_rate"] = float(
        len(df) / audit["initial_quote_records"]
    )

    return df, audit


# ============================================================
# 5. Main execution
# ============================================================

def main():

    frames = []

    for path in FILES:

        raw = load_data(path)

        options = reshape_options(raw)

        frames.append(options)

        del raw, options

    df = pd.concat(
        frames,
        ignore_index=True
    )

    del frames

    print(f"\nTotal option quotes: {len(df):,}")

    df, audit = clean_options(df)

    df = df.sort_values([
        "quote_date",
        "expire_date",
        "strike",
        "option_type",
        "quote_unixtime",
    ]).reset_index(drop=True)

    # Save cleaned data
    output_path = (
        OUT_DIR / "aapl_options_cleaned.parquet"
    )

    df.to_parquet(
        output_path,
        index=False,
        compression="snappy"
    )

    audit["first_date"] = str(df["quote_date"].min())
    audit["last_date"] = str(df["quote_date"].max())

    audit["unique_dates"] = int(
        df["quote_date"].nunique()
    )

    audit["option_type_counts"] = (
        df["option_type"]
        .value_counts()
        .to_dict()
    )

    audit["sample_counts"] = (
        df["sample"]
        .value_counts()
        .to_dict()
    )

    audit["missing_vendor_iv"] = int(
        df["vendor_iv"].isna().sum()
    )

    report_path = (
        REPORT_DIR / "data_cleaning_report.json"
    )

    report_path.write_text(
        json.dumps(audit, indent=4, default=int)
    )

    print("\nData Cleaning Report")
    print("=" * 50)

    print(
        json.dumps(audit, indent=4, default=int)
    )

    print(f"\nCleaned data saved to:\n{output_path}")

    print(f"\nAudit report saved to:\n{report_path}")


if __name__ == "__main__":
    main()
