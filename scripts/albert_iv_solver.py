
"""
Albert's - Black-Scholes Implied Volatility Solver

Project: FRE-6083 Quantitative Methods in Finance
Underlying: AAPL
Method: Vectorized Bisection
"""

from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.special import ndtr


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
REPORT = ROOT / "outputs" / "albert"

REPORT.mkdir(parents=True, exist_ok=True)


# ============================================================
# 1. Load datasets
# ============================================================

print("Loading cleaned option quotes ...")

df = pd.read_parquet(
    DATA / "aapl_options_cleaned.parquet"
)

rates = pd.read_parquet(
    DATA / "treasury_yields.parquet"
)

stock = pd.read_parquet(
    DATA / "aapl_market_history.parquet"
)

print(f"Loaded {len(df):,} option records")

# Exclude quotes on dates without a stock trading session
before = len(df)

nontrading_mask = ~df["quote_date"].isin(stock.index)

excluded_nontrading_dates = (
    df.loc[nontrading_mask, "quote_date"]
    .drop_duplicates()
    .sort_values()
    .dt.strftime("%Y-%m-%d")
    .tolist()
)

df = df.loc[~nontrading_mask].copy()
df = df.reset_index(drop=True)

removed_nontrading = before - len(df)

print(
    f"Removed non-trading-day records: "
    f"{removed_nontrading:,}"
)

print(
    "Excluded non-trading dates:",
    excluded_nontrading_dates
)

print(f"Remaining records: {len(df):,}")


# ============================================================
# 2. Calculate precise time to maturity
# ============================================================

df["time_to_maturity"] = (
    df["expire_unix"] - df["quote_unixtime"]
) / (365.0 * 86400)


# ============================================================
# 3. Assign maturity-specific risk-free rates
# ============================================================

print("Assigning risk-free rates ...")

rate_columns = [
    "DGS1MO",
    "DGS3MO",
    "DGS6MO",
    "DGS1",
    "DGS2",
    "DGS3",
]

maturities = np.array([
    1 / 12,
    3 / 12,
    6 / 12,
    1.0,
    2.0,
    3.0,
])

# Use prior-day available rates to avoid timing look-ahead
rate_dates = (
    df["quote_date"] - pd.Timedelta(days=1)
)

rate_values = rates.reindex(
    rate_dates
)[rate_columns].to_numpy()

T = df["time_to_maturity"].to_numpy()

# Linear interpolation between Treasury maturities
T_clip = np.clip(
    T,
    maturities[0],
    maturities[-1]
)

right = np.searchsorted(
    maturities,
    T_clip,
    side="right"
)

right = np.clip(
    right,
    1,
    len(maturities) - 1
)

left = right - 1

row = np.arange(len(df))

weight = (
    T_clip - maturities[left]
) / (
    maturities[right] - maturities[left]
)

r_left = rate_values[row, left]
r_right = rate_values[row, right]

df["risk_free_rate"] = (
    r_left + weight * (r_right - r_left)
)

# Treasury yields are used as an approximation
# to continuously compounded risk-free rates.

del rate_values, row, left, right


# ============================================================
# 4. Calculate historical dividend yield
# ============================================================

print("Calculating dividend yields ...")

stock = stock.sort_index()

stock["dividend_ttm"] = (
    stock["Dividends"]
    .rolling("365D")
    .sum()
)

stock["dividend_yield"] = (
    stock["dividend_ttm"] / stock["Close"]
)

df["dividend_yield"] = (
    stock["dividend_yield"]
    .reindex(df["quote_date"])
    .to_numpy()
)

print(
    "Missing risk-free rates:",
    df["risk_free_rate"].isna().sum()
)

print(
    "Missing dividend yields:",
    df["dividend_yield"].isna().sum()
)


# ============================================================
# 5. Black-Scholes pricing function
# ============================================================

def black_scholes(S, K, T, r, q, sigma, is_call):

    sqrt_T = np.sqrt(T)

    d1 = (
        np.log(S / K)
        + (r - q + 0.5 * sigma**2) * T
    ) / (sigma * sqrt_T)

    d2 = d1 - sigma * sqrt_T

    discounted_S = S * np.exp(-q * T)
    discounted_K = K * np.exp(-r * T)

    call = (
        discounted_S * ndtr(d1)
        - discounted_K * ndtr(d2)
    )

    put = (
        discounted_K * ndtr(-d2)
        - discounted_S * ndtr(-d1)
    )

    return np.where(is_call, call, put)


# ============================================================
# 6. Check model price bounds
# ============================================================

print("Checking Black-Scholes price bounds ...")

S = df["underlying_last"].to_numpy()
K = df["strike"].to_numpy()
T = df["time_to_maturity"].to_numpy()
r = df["risk_free_rate"].to_numpy()
q = df["dividend_yield"].to_numpy()
market = df["mid_price"].to_numpy()

is_call = (
    df["option_type"].eq("call").to_numpy()
)

discounted_S = S * np.exp(-q * T)
discounted_K = K * np.exp(-r * T)

lower_bound = np.where(
    is_call,
    np.maximum(discounted_S - discounted_K, 0),
    np.maximum(discounted_K - discounted_S, 0)
)

upper_bound = np.where(
    is_call,
    discounted_S,
    discounted_K
)

valid_inputs = (
    np.isfinite(S)
    & np.isfinite(K)
    & np.isfinite(T)
    & np.isfinite(r)
    & np.isfinite(q)
    & np.isfinite(market)
    & (S > 0)
    & (K > 0)
    & (T > 0)
    & (market > 0)
)

valid_bounds = (
    valid_inputs
    & (market > lower_bound + 1e-8)
    & (market < upper_bound - 1e-8)
)

n = len(df)

calculated_iv = np.full(n, np.nan)
model_price = np.full(n, np.nan)

status = np.full(
    n,
    "invalid_inputs",
    dtype=object
)

status[valid_inputs] = "outside_bs_bounds"
status[valid_bounds] = "not_bracketed"


# ============================================================
# 7. Vectorized bisection IV solver
# ============================================================

print("Solving implied volatility ...")

indices = np.flatnonzero(valid_bounds)

BATCH_SIZE = 200_000
MIN_VOL = 0.000001
MAX_VOL = 10.0
ITERATIONS = 45

for start in range(0, len(indices), BATCH_SIZE):

    idx = indices[start:start + BATCH_SIZE]

    s = S[idx]
    k = K[idx]
    t = T[idx]
    rate = r[idx]
    div = q[idx]
    price = market[idx]
    call = is_call[idx]

    low = np.full(len(idx), MIN_VOL)
    high = np.full(len(idx), MAX_VOL)

    low_price = black_scholes(
        s, k, t, rate, div, low, call
    )

    high_price = black_scholes(
        s, k, t, rate, div, high, call
    )

    bracketed = (
        (low_price <= price)
        & (high_price >= price)
    )

    for _ in range(ITERATIONS):

        mid = (low + high) / 2

        theoretical = black_scholes(
            s, k, t, rate, div, mid, call
        )

        increase_vol = theoretical < price

        low = np.where(
            increase_vol, mid, low
        )

        high = np.where(
            increase_vol, high, mid
        )

    solution = (low + high) / 2

    fitted_price = black_scholes(
        s, k, t, rate, div, solution, call
    )

    converged = (
        bracketed
        & (np.abs(fitted_price - price) <= 1e-6)
    )

    status[idx[bracketed]] = "pricing_error"

    valid_idx = idx[converged]

    calculated_iv[valid_idx] = solution[converged]
    model_price[valid_idx] = fitted_price[converged]

    status[valid_idx] = "solved"

    print(
        f"Processed "
        f"{min(start + BATCH_SIZE, len(indices)):,}"
        f" / {len(indices):,}"
    )


# ============================================================
# 8. Save IV calculation results
# ============================================================

df["calculated_iv"] = calculated_iv
df["bs_model_price"] = model_price

df["pricing_error"] = (
    df["bs_model_price"] - df["mid_price"]
)

df["iv_status"] = status

df["iv_difference"] = (
    df["calculated_iv"] - df["vendor_iv"]
)

# Preliminary volatility surface eligibility

df["surface_candidate"] = (
    df["iv_status"].eq("solved")
    & df["dte"].between(7, 365)
    & df["moneyness"].between(0.8, 1.2)
    & (df["relative_spread"] <= 0.25)
    & (df["mid_price"] >= 0.05)
    & df["calculated_iv"].between(0.01, 3.0)
)

output_path = (
    DATA / "aapl_options_with_iv.parquet"
)

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)


# ============================================================
# 9. Generate IV calculation audit
# ============================================================

solved = df["iv_status"].eq("solved")

candidate = df["surface_candidate"]

audit = {
    "records_before_calendar_filter": int(before),

    "removed_nontrading_records": int(
        removed_nontrading
    ),

    "excluded_nontrading_dates": (
        excluded_nontrading_dates
    ),

    "total_records": int(len(df)),

    "solved_records": int(solved.sum()),

    "solver_success_rate": float(solved.mean()),

    "status_counts": (
        df["iv_status"].value_counts().to_dict()
    ),

    "missing_risk_free_rate": int(
        df["risk_free_rate"].isna().sum()
    ),

    "missing_dividend_yield": int(
        df["dividend_yield"].isna().sum()
    ),

    "surface_candidate_records": int(
        candidate.sum()
    ),

    "surface_candidate_dates": int(
        df.loc[candidate, "quote_date"].nunique()
    ),

    "mean_absolute_pricing_error": float(
        df.loc[solved, "pricing_error"]
        .abs().mean()
    ),

    "maximum_absolute_pricing_error": float(
        df.loc[solved, "pricing_error"]
        .abs().max()
    ),
}

report_path = REPORT / "iv_solver_report.json"

report_path.write_text(
    json.dumps(audit, indent=4, default=int)
)

print("\n=== IV Solver Report ===")

print(
    json.dumps(audit, indent=4, default=int)
)

print("\n=== Calculated IV Statistics ===")

print(
    df.loc[solved, "calculated_iv"]
    .describe(
        percentiles=[0.01, 0.05, 0.5, 0.95, 0.99]
    )
)

print("\n=== Surface Candidate IV Statistics ===")

print(
    df.loc[candidate, "calculated_iv"]
    .describe(
        percentiles=[0.01, 0.05, 0.5, 0.95, 0.99]
    )
)

print("\n=== Market Input Statistics ===")

print(
    df[["risk_free_rate", "dividend_yield"]]
    .describe()
)

print(f"\nIV dataset saved to:\n{output_path}")
print(f"\nAudit report saved to:\n{report_path}")
