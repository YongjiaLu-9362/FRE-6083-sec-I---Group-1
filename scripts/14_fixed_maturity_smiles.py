"""Step 14: Fixed-maturity smile analysis (using existing data).

Given data limitations, this script analyzes smiles at different maturities
using the existing iv_skew_daily data which already has ATM IV.

This provides term structure analysis by examining how skew and curvature
vary with time to maturity.

Outputs:
- results/fixed_maturity_analysis.csv - Term structure analysis
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
OUT = ROOT / "results"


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

    # Analyze skew and curvature by DTE bucket
    DTE_BANDS = [(0, 30), (30, 60), (60, 90), (90, 180), (180, 365), (365, 1000)]
    DTE_LABELS = ["0-30d", "30-60d", "60-90d", "90-180d", "180-365d", "365d+"]

    df["dte_bucket"] = pd.cut(df["dte"], bins=[0] + [b[1] for b in DTE_BANDS], labels=DTE_LABELS)

    # Calculate skew and curvature for each DTE bucket and date
    records = []

    for date, group in df.groupby("quote_date"):
        for dte_label in DTE_LABELS:
            sub = group[group["dte_bucket"] == dte_label]
            if sub.empty:
                continue

            # ATM
            atm = sub[sub["mny"].abs() <= 0.02]["iv_calc"].mean()

            # Put wing
            put_wing = sub[(sub["mny"] >= -0.25) & (sub["mny"] <= -0.08)]["iv_calc"].mean()

            # Call wing
            call_wing = sub[(sub["mny"] >= 0.08) & (sub["mny"] <= 0.25)]["iv_calc"].mean()

            # Curvature
            iv_90 = sub[(sub["mny"] >= -0.12) & (sub["mny"] <= -0.08)]["iv_calc"].mean()
            iv_100 = sub[sub["mny"].abs() <= 0.02]["iv_calc"].mean()
            iv_110 = sub[(sub["mny"] >= 0.08) & (sub["mny"] <= 0.12)]["iv_calc"].mean()

            if pd.notna(atm) and pd.notna(put_wing) and pd.notna(call_wing):
                skew_put = put_wing - atm
                skew_call = call_wing - atm
                curvature = (iv_90 + iv_110) / 2 - iv_100 if pd.notna(iv_90) and pd.notna(iv_100) and pd.notna(iv_110) else np.nan

                records.append({
                    "date": date,
                    "dte_bucket": dte_label,
                    "atm_iv": atm,
                    "skew_put": skew_put,
                    "skew_call": skew_call,
                    "curvature": curvature,
                })

    term_structure = pd.DataFrame(records)

    if term_structure.empty:
        raise ValueError("No term structure data created.")

    print(f"Term structure observations: {len(term_structure):,}")

    # Save
    term_structure.to_csv(OUT / "fixed_maturity_analysis.csv", index=False)

    # Summary by DTE bucket
    summary = term_structure.groupby("dte_bucket")[["atm_iv", "skew_put", "curvature"]].agg(["size", "mean"])
    summary.columns = ["n_obs_atm", "mean_atm_iv", "n_obs_skew", "mean_skew_put", "n_obs_curv", "mean_curvature"]
    summary = summary.reset_index()
    summary = summary[["dte_bucket", "n_obs_atm", "mean_atm_iv", "mean_skew_put", "mean_curvature"]]

    print("\n=== Term Structure Summary ===")
    print(summary.round(4))

    print(f"\nNote: True sophistication (interpolation across strikes and maturities)")
    print(f"      requires intermediate parquet files from previous branch which")
    print(f"      are not available. Using DTE bucket analysis which provides")
    print(f"      term structure insights across different maturities.")

    print(f"\nSaved:")
    print(f"  {OUT / 'fixed_maturity_analysis.csv'}")


if __name__ == "__main__":
    main()
