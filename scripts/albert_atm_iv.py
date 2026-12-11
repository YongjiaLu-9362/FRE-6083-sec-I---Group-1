
"""
Albert's - Historical 30-day ATM Implied Volatility

Methods:
1. Interpolate IV across log-moneyness to obtain ATM IV.
2. Combine call and put ATM IV when both are available.
3. Interpolate total variance across maturities.
4. Construct a constant-maturity 30-day ATM IV series.

No extrapolation is permitted.
"""

from pathlib import Path
import json

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "albert"

OUT.mkdir(parents=True, exist_ok=True)

TARGET_DAYS = 30
TARGET_T = TARGET_DAYS / 365.0

# Maximum distance from ATM for strike interpolation
MAX_LOG_DISTANCE = 0.05


# ============================================================
# 1. Load IV dataset
# ============================================================

print("Loading calculated IV dataset ...")

df = pd.read_parquet(
    DATA / "aapl_options_with_iv.parquet",
    columns=[
        "quote_date",
        "quote_unixtime",
        "expire_date",
        "underlying_last",
        "strike",
        "option_type",
        "time_to_maturity",
        "log_moneyness",
        "calculated_iv",
        "surface_candidate",
    ]
)

all_dates = pd.DatetimeIndex(
    df["quote_date"].unique()
).sort_values()

df = df.loc[
    df["surface_candidate"]
].copy()

# Retain the latest available snapshot for each date
latest = df.groupby(
    "quote_date"
)["quote_unixtime"].transform("max")

df = df.loc[
    df["quote_unixtime"].eq(latest)
].copy()

print(f"Surface records: {len(df):,}")
print(f"Trading dates: {len(all_dates):,}")


# ============================================================
# 2. Interpolate ATM IV across strikes
# ============================================================

def interpolate_atm(group):

    group = group[
        ["log_moneyness", "calculated_iv"]
    ].dropna()

    group = group.groupby(
        "log_moneyness",
        as_index=False
    )["calculated_iv"].median()

    group = group.sort_values("log_moneyness")

    if group.empty:
        return np.nan

    x = group["log_moneyness"].to_numpy()
    y = group["calculated_iv"].to_numpy()

    # Exact ATM observation
    exact = np.isclose(
        x,
        0.0,
        atol=1e-10,
        rtol=0
    )

    if exact.any():
        return float(np.mean(y[exact]))

    # Identify nearest strike below and above ATM
    lower = np.flatnonzero(x < 0)
    upper = np.flatnonzero(x > 0)

    if len(lower) == 0 or len(upper) == 0:
        return np.nan

    i = lower[-1]
    j = upper[0]

    # Do not interpolate from distant strikes
    if (
        abs(x[i]) > MAX_LOG_DISTANCE
        or abs(x[j]) > MAX_LOG_DISTANCE
    ):
        return np.nan

    # Linear interpolation in log-moneyness
    atm_iv = (
        y[i]
        + (0.0 - x[i])
        / (x[j] - x[i])
        * (y[j] - y[i])
    )

    return float(atm_iv)


# ============================================================
# 3. Construct daily ATM term structures
# ============================================================

print("\nConstructing daily ATM term structures ...")

records = []

group_cols = [
    "quote_date",
    "expire_date",
    "option_type"
]

for key, group in df.groupby(group_cols):

    quote_date, expire_date, option_type = key

    atm_iv = interpolate_atm(group)

    if not np.isfinite(atm_iv):
        continue

    records.append({
        "quote_date": quote_date,
        "expire_date": expire_date,
        "option_type": option_type,
        "time_to_maturity": float(
            group["time_to_maturity"].median()
        ),
        "stock_price": float(
            group["underlying_last"].median()
        ),
        "atm_iv": atm_iv,
    })

term = pd.DataFrame(records)

if term.empty:
    raise ValueError("No ATM term structures created.")

term.to_csv(
    OUT / "atm_iv_by_expiration_and_type.csv",
    index=False
)

# Combine calls and puts at each expiration
term = (
    term.groupby(
        ["quote_date", "expire_date"],
        as_index=False
    )
    .agg(
        atm_iv=("atm_iv", "mean"),
        time_to_maturity=(
            "time_to_maturity", "median"
        ),
        stock_price=("stock_price", "median"),
        option_types=("option_type", "nunique"),
    )
)

term["dte"] = (
    term["time_to_maturity"] * 365
)

term["total_variance"] = (
    term["atm_iv"] ** 2
    * term["time_to_maturity"]
)

term.to_csv(
    OUT / "daily_atm_term_structure.csv",
    index=False
)

print(
    f"ATM maturity observations: {len(term):,}"
)


# ============================================================
# 4. Interpolate constant-maturity 30-day IV
# ============================================================

print("\nCalculating constant-maturity 30-day ATM IV ...")

daily_records = []

for date, group in term.groupby("quote_date"):

    group = (
        group.sort_values("time_to_maturity")
        .drop_duplicates("time_to_maturity")
    )

    t = group["time_to_maturity"].to_numpy()
    w = group["total_variance"].to_numpy()

    exact = np.isclose(
        t,
        TARGET_T,
        atol=1e-10,
        rtol=0
    )

    if exact.any():

        idx = np.flatnonzero(exact)[0]

        variance = w[idx]
        lower_days = t[idx] * 365
        upper_days = t[idx] * 365

        method = "exact_maturity"

    else:

        lower = np.flatnonzero(t < TARGET_T)
        upper = np.flatnonzero(t > TARGET_T)

        # No extrapolation
        if len(lower) == 0 or len(upper) == 0:
            continue

        i = lower[-1]
        j = upper[0]

        weight = (
            (TARGET_T - t[i])
            / (t[j] - t[i])
        )

        variance = (
            w[i] + weight * (w[j] - w[i])
        )

        lower_days = t[i] * 365
        upper_days = t[j] * 365

        method = "total_variance_interpolation"

    if variance <= 0:
        continue

    iv_30d = np.sqrt(
        variance / TARGET_T
    )

    daily_records.append({
        "date": date,
        "stock_price": float(
            group["stock_price"].median()
        ),
        "atm_iv_30d": float(iv_30d),
        "lower_maturity_days": float(lower_days),
        "upper_maturity_days": float(upper_days),
        "available_maturities": int(len(group)),
        "method": method,
        "sample": (
            "main"
            if date < pd.Timestamp("2023-01-01")
            else "validation"
        )
    })


# ============================================================
# 5. Save daily IV dataset
# ============================================================

daily = pd.DataFrame(daily_records)

if daily.empty:
    raise ValueError("No 30-day ATM IV calculated.")

daily = daily.sort_values("date")

output_path = OUT / "aapl_atm_iv_30d.csv"

daily.to_csv(
    output_path,
    index=False,
    date_format="%Y-%m-%d"
)

missing_dates = all_dates.difference(
    pd.DatetimeIndex(daily["date"])
)

audit = {
    "total_option_dates": int(len(all_dates)),

    "atm_iv_30d_dates": int(len(daily)),

    "missing_dates": int(len(missing_dates)),

    "coverage_rate": float(
        len(daily) / len(all_dates)
    ),

    "first_date": str(daily["date"].min()),

    "last_date": str(daily["date"].max()),

    "mean_iv": float(
        daily["atm_iv_30d"].mean()
    ),

    "median_iv": float(
        daily["atm_iv_30d"].median()
    ),

    "min_iv": float(
        daily["atm_iv_30d"].min()
    ),

    "max_iv": float(
        daily["atm_iv_30d"].max()
    ),

    "method_counts": (
        daily["method"].value_counts().to_dict()
    ),

    "sample_counts": (
        daily["sample"].value_counts().to_dict()
    ),

    "missing_date_list": (
        missing_dates.strftime("%Y-%m-%d").tolist()
    )
}

report_path = OUT / "atm_iv_report.json"

report_path.write_text(
    json.dumps(audit, indent=4, default=int)
)

print("\n=== 30-day ATM IV Report ===")
print(json.dumps(audit, indent=4, default=int))

print("\n=== First 10 observations ===")
print(daily.head(10).to_string(index=False))

print("\n=== ATM IV Statistics ===")
print(daily["atm_iv_30d"].describe())

print("\n=== Interpolation Maturity Statistics ===")
print(
    daily[
        ["lower_maturity_days", "upper_maturity_days"]
    ].describe()
)

print(f"\nDataset saved to:\n{output_path}")
print(f"\nAudit saved to:\n{report_path}")
