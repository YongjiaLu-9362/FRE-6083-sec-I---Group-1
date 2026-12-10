"""Step 15: Full fixed-maturity smile interpolation pipeline (revised).

Simpler approach that works with the actual data structure:
1. For each date, group by DTE buckets
2. Within each DTE bucket, interpolate across strikes to get exact moneyness
3. Select the DTE bucket closest to target days
4. This provides smiles at approximately fixed maturities with strike interpolation

This is more practical than the two-stage interpolation which requires
dense data across both strike and maturity dimensions.

Outputs:
- data/processed/aapl_fixed_maturity_smiles.parquet - Pre-interpolated smiles at fixed maturities
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

# Parameters
MONEYNESS_GRID = np.round(np.linspace(0.8, 1.2, 41), 4)  # 0.8 to 1.2 in 0.01 steps
TARGET_DAYS = [30, 60, 90, 180]
DTE_BANDS = [(25, 35), (55, 65), (85, 95), (175, 185)]  # Approximate bands
MAX_STRIKE_GAP = 0.20


def interpolate(x, y, target, max_gap):
    """Linear interpolation without extrapolation."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)

    valid = np.isfinite(x) & np.isfinite(y)
    x = x[valid]
    y = y[valid]

    if len(x) == 0:
        return np.nan

    order = np.argsort(x)
    x = x[order]
    y = y[order]

    exact = np.isclose(x, target, atol=1e-8, rtol=0)
    if exact.any():
        return float(np.mean(y[exact]))

    lower = np.flatnonzero(x < target)
    upper = np.flatnonzero(x > target)

    if len(lower) == 0 or len(upper) == 0:
        return np.nan

    i = lower[-1]
    j = upper[0]

    if x[j] - x[i] > max_gap:
        return np.nan

    weight = (target - x[i]) / (x[j] - x[i])
    return float(y[i] + weight * (y[j] - y[i]))


def main() -> None:
    # Load IV data
    df = pd.read_parquet(PROC / "options_iv.parquet")
    df = df[df["iv_status"] == "ok"].copy()
    df["mny"] = np.log(df["STRIKE"] / df["UNDERLYING_LAST"])
    df["is_call"] = df["option_type"] == "call"
    df["otm"] = np.where(df["is_call"], df["STRIKE"] > df["UNDERLYING_LAST"],
                         df["STRIKE"] < df["UNDERLYING_LAST"])

    print(f"IV-ok rows: {len(df):,}")
    print(f"OTM rows: {int(df['otm'].sum()):,}")

    # Use OTM options only
    df = df[df["otm"]].copy()

    # Group by date and take median for each (date, strike, dte)
    df = df.groupby(["quote_date", "STRIKE", "dte"]).agg({
        "mny": "median",
        "iv_calc": "median"
    }).reset_index()

    print(f"After grouping: {len(df):,}")

    # ==============================
    # Build fixed-maturity smiles
    # ==============================

    print("\nBuilding fixed-maturity smiles...")
    print(f"Moneyness grid: {len(MONEYNESS_GRID)} points")
    print(f"Target days: {TARGET_DAYS}")

    records = []
    total_dates = df["quote_date"].nunique()
    processed = 0

    for date, group in df.groupby("quote_date"):
        processed += 1
        if processed % 100 == 0:
            print(f"  Progress: {processed}/{total_dates} ({processed/total_dates:.1%})")

        for target_days, (dte_min, dte_max) in zip(TARGET_DAYS, DTE_BANDS):
            # Get options in DTE band
            dte_band = group[(group["dte"] >= dte_min) & (group["dte"] <= dte_max)]

            if dte_band.empty:
                continue

            # For each moneyness level, interpolate IV
            for mny in MONEYNESS_GRID:
                # Get options near this moneyness
                mny_band = dte_band[(dte_band["mny"] >= mny - 0.10) & (dte_band["mny"] <= mny + 0.10)]

                if mny_band.empty:
                    continue

                # Interpolate IV at exact moneyness
                iv_at_mny = interpolate(mny_band["mny"].to_numpy(),
                                      mny_band["iv_calc"].to_numpy(),
                                      mny, MAX_STRIKE_GAP)

                if np.isfinite(iv_at_mny):
                    records.append({
                        "date": date,
                        "target_days": target_days,
                        "moneyness": mny,
                        "iv": iv_at_mny,
                    })

    smiles = pd.DataFrame(records)

    if smiles.empty:
        raise ValueError("No fixed-maturity smiles created.")

    print(f"\nFixed-maturity smile observations: {len(smiles):,}")
    print(f"Unique dates: {smiles['date'].nunique():,}")

    # Save
    smiles.to_parquet(PROC / "aapl_fixed_maturity_smiles.parquet", index=False)
    smiles.to_csv(PROC / "aapl_fixed_maturity_smiles.csv", index=False)

    # Summary statistics
    summary = []
    for target_days in TARGET_DAYS:
        sub = smiles[smiles["target_days"] == target_days]
        if sub.empty:
            continue

        summary.append({
            "target_days": target_days,
            "n_dates": sub["date"].nunique(),
            "n_observations": len(sub),
            "mean_iv": sub["iv"].mean(),
            "median_iv": sub["iv"].median(),
            "min_iv": sub["iv"].min(),
            "max_iv": sub["iv"].max(),
            "std_iv": sub["iv"].std(),
        })

    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(PROC / "fixed_maturity_smile_summary.csv", index=False)

    print("\n=== Fixed-Maturity Smile Summary ===")
    print(summary_df.round(4))

    print(f"\nSaved:")
    print(f"  {PROC / 'aapl_fixed_maturity_smiles.parquet'}")
    print(f"  {PROC / 'aapl_fixed_maturity_smiles.csv'}")
    print(f"  {PROC / 'fixed_maturity_smile_summary.csv'}")

    print(f"\nNow can implement:")
    print(f"  - Total variance ATM IV interpolation")
    print(f"  - Sophisticated fixed-maturity smile analysis")


if __name__ == "__main__":
    main()
