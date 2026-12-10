"""Step 4: Implied volatility via Black-Scholes inversion (ENHANCED).

Inverts the Black-Scholes-Merton model on option MID prices for every
`usable` row in options_clean.parquet. Vendor IV columns are ignored.

ENHANCEMENTS from previous branch:
- Time-varying risk-free rates: interpolated from Treasury yields (DGS1MO-DGS3)
- Time-varying dividend yields: calculated from TTM dividends

Model assumptions:
- T = DTE / 365, S = UNDERLYING_LAST (same-day underlying quote), K = STRIKE
- Risk-free rate r: interpolated from Treasury yields based on option maturity
- Dividend yield q: from aapl_market_history (TTM dividends / stock price)

Solver: vectorized Newton-Raphson on sigma with analytic vega, clamped to
[1e-4, 5.0], up to 60 iterations. Rows whose mid price is below intrinsic
value or above the no-arb upper bound cannot be inverted and are flagged.

Output: data/processed/options_iv.parquet
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "processed" / "options_clean.parquet"
OUT_DIR = ROOT / "data" / "processed"
OUT = OUT_DIR / "options_iv.parquet"

DAYS_PER_YEAR = 365.0
SIG_MIN, SIG_MAX = 1e-4, 5.0
MAX_ITER = 60
TOL = 1e-4  # price tolerance in dollars

# Treasury maturities for interpolation
RATE_COLUMNS = ["DGS1MO", "DGS3MO", "DGS6MO", "DGS1", "DGS2", "DGS3"]
MATURITIES = np.array([1/12, 3/12, 6/12, 1.0, 2.0, 3.0])


def bs_price(sigma, S, K, T, r, q, is_call):
    """Vectorized Black-Scholes price. sigma array, others broadcastable."""
    sigma = np.maximum(sigma, 1e-8)
    sqrtT = np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * sqrtT)
    d2 = d1 - sigma * sqrtT
    call = S * np.exp(-q * T) * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
    put = K * np.exp(-r * T) * norm.cdf(-d2) - S * np.exp(-q * T) * norm.cdf(-d1)
    return np.where(is_call, call, put)


def bs_vega(sigma, S, K, T, r, q):
    sigma = np.maximum(sigma, 1e-8)
    sqrtT = np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * sqrtT)
    return S * np.exp(-q * T) * sqrtT * norm.pdf(d1)


def implied_vol_newton(mid, S, K, T, r, q, is_call):
    """Vectorized Newton-Raphson solver. Returns (iv, status_array)."""
    n = len(mid)
    iv = np.full(n, np.nan)
    status = np.full(n, "ok", dtype=object)

    valid = np.isfinite(mid) & np.isfinite(S) & np.isfinite(K) & np.isfinite(r) & np.isfinite(q) & (T > 0) & (S > 0) & (K > 0) & (mid > 0)
    status[~valid] = "bad_input"
    idx = np.where(valid)[0]
    if len(idx) == 0:
        return iv, status

    m = mid[idx]; s = S[idx]; k = K[idx]; t = T[idx]; rate = r[idx]; div = q[idx]; ic = is_call[idx]

    # No-arb bounds
    df_r = np.exp(-rate * t); df_q = np.exp(-div * t)
    intrinsic = np.where(ic, np.maximum(s * df_q - k * df_r, 0.0),
                         np.maximum(k * df_r - s * df_q, 0.0))
    upper = np.where(ic, s * df_q, k * df_r)

    below = m <= intrinsic + 1e-9
    above = m >= upper - 1e-9
    status[idx[below]] = "below_intrinsic"
    status[idx[above & ~below]] = "above_upper_bound"
    ok = ~(below | above)

    sub = np.where(ok)[0]
    if len(sub) == 0:
        return iv, status

    sig = np.full(len(sub), 0.30)  # initial guess
    mv = m[sub]; sv = s[sub]; kv = k[sub]; tv = t[sub]; rv = rate[sub]; dv = div[sub]; icv = ic[sub]

    for _ in range(MAX_ITER):
        price = bs_price(sig, sv, kv, tv, rv, dv, icv)
        diff = price - mv
        vega = bs_vega(sig, sv, kv, tv, rv, dv)
        step = np.where(vega > 1e-8, diff / np.maximum(vega, 1e-8), 0.0)
        sig_new = np.clip(sig - step, SIG_MIN, SIG_MAX)
        if np.max(np.abs(sig_new - sig)) < 1e-7:
            sig = sig_new
            break
        sig = sig_new

    final_price = bs_price(sig, sv, kv, tv, rv, dv, icv)
    converged = np.abs(final_price - mv) <= np.maximum(TOL, 1e-4 * mv)
    sig = np.where(converged, sig, np.nan)

    iv[sub] = sig
    status[idx[sub[~converged]]] = "no_converge"
    return iv, status


def assign_rates_and_dividends(df: pd.DataFrame, rates: pd.DataFrame, stock: pd.DataFrame):
    """Assign time-varying risk-free rates and dividend yields to each option quote."""
    n = len(df)

    # Risk-free rate: interpolate from Treasury maturities based on option T
    rate_dates = pd.to_datetime(df["quote_date"]) - pd.Timedelta(days=1)
    rate_values = rates.reindex(rate_dates)[RATE_COLUMNS].to_numpy()
    T = (df["dte"] / DAYS_PER_YEAR).to_numpy()

    # Linear interpolation between Treasury maturities
    T_clip = np.clip(T, MATURITIES[0], MATURITIES[-1])
    right = np.searchsorted(MATURITIES, T_clip, side="right")
    right = np.clip(right, 1, len(MATURITIES) - 1)
    left = right - 1
    row = np.arange(n)
    weight = (T_clip - MATURITIES[left]) / (MATURITIES[right] - MATURITIES[left])
    r_left = rate_values[row, left]
    r_right = rate_values[row, right]
    r = r_left + weight * (r_right - r_left)

    # Dividend yield: from stock history
    div_values = stock["dividend_yield"].reindex(pd.to_datetime(df["quote_date"])).to_numpy()
    q = div_values

    df["rate"] = r
    df["div_yield"] = q

    return df


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load market inputs
    print("Loading market inputs...")
    rates = pd.read_parquet(OUT_DIR / "treasury_yields.parquet")
    stock = pd.read_parquet(OUT_DIR / "aapl_market_history.parquet")
    print(f"  Treasury yields: {len(rates)} days")
    print(f"  Stock history: {len(stock)} days")

    # Load cleaned options
    cols = ["quote_date", "expire_date", "dte", "STRIKE", "UNDERLYING_LAST",
            "option_type", "bid", "ask", "mid", "usable"]
    df = pd.read_parquet(CLEAN, columns=cols)
    df = df[df["usable"]].drop(columns="usable").copy()

    print(f"Usable rows to price: {len(df):,}")

    # Assign time-varying rates and dividends
    df = assign_rates_and_dividends(df, rates, stock)

    # Exclude quotes on dates without stock data
    before = len(df)
    df = df[df["rate"].notna() & df["div_yield"].notna()].copy()
    after = len(df)
    print(f"Removed {before - after:,} rows with missing rate/dividend")

    T = (df["dte"] / DAYS_PER_YEAR).to_numpy()
    S = df["UNDERLYING_LAST"].to_numpy(dtype=float)
    K = df["STRIKE"].to_numpy(dtype=float)
    mid = df["mid"].to_numpy(dtype=float)
    r = df["rate"].to_numpy(dtype=float)
    q = df["div_yield"].to_numpy(dtype=float)
    is_call = (df["option_type"] == "call").to_numpy()

    iv, status = implied_vol_newton(mid, S, K, T, r, q, is_call)

    df["iv_calc"] = iv
    df["iv_status"] = status

    df.to_parquet(OUT, index=False)
    print(f"Wrote {OUT}: {len(df):,} rows")

    vc = pd.Series(status).value_counts()
    summary = {
        "rows": int(len(df)),
        "iv_ok": int((status == "ok").sum()),
        "iv_ok_pct": round(100 * (status == "ok").mean(), 2),
        "status_counts": {k: int(v) for k, v in vc.items()},
        "iv_median": round(float(np.nanmedian(iv)), 4),
        "iv_p05": round(float(np.nanpercentile(iv, 5)), 4),
        "iv_p95": round(float(np.nanpercentile(iv, 95)), 4),
        "rate_mean": round(float(np.nanmean(r)), 4),
        "rate_min": round(float(np.nanmin(r)), 4),
        "rate_max": round(float(np.nanmax(r)), 4),
        "div_yield_mean": round(float(np.nanmean(q)), 4),
        "div_yield_min": round(float(np.nanmin(q)), 4),
        "div_yield_max": round(float(np.nanmax(q)), 4),
    }
    print(summary)


if __name__ == "__main__":
    main()
