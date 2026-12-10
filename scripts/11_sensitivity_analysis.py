"""Step 11: Sensitivity analysis - narrow vs wide bandwidths.

Compares skew and curvature using different moneyness bandwidths:
- Narrow: ATM |mny| <= 0.02, wings 0.08-0.12
- Wide: ATM |mny| <= 0.02, wings 0.08-0.25 (current implementation)

Tests robustness of results to parameter choices.

Outputs:
- results/sensitivity_analysis_summary.csv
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

    # Load VIX for regime classification
    vix = pd.read_parquet(PROC / "vix_daily.parquet")
    vix_close = vix[("Close", "^VIX")]
    vix_dates = pd.to_datetime(vix.index).date
    vix_series = pd.Series(vix_close.to_numpy(), index=vix_dates, name="vix")

    v25 = vix_series.quantile(0.25)
    v75 = vix_series.quantile(0.75)

    def assign_regime(v):
        if pd.isna(v):
            return None
        if v <= v25:
            return "Low"
        elif v <= v75:
            return "Normal"
        else:
            return "High"

    # Filter to ~30 DTE OTM options
    band = df[df["otm"] & df["dte"].between(25, 45)].copy()
    band["vix"] = band["quote_date"].map(vix_series)
    band["regime"] = band["vix"].apply(assign_regime)
    band = band.dropna(subset=["regime"])

    print(f"Band observations: {len(band):,}")

    # ==============================
    # Wide bandwidth (current implementation)
    # ==============================
    wide_stats = []
    for regime in ["Low", "Normal", "High"]:
        reg = band[band["regime"] == regime]
        if reg.empty:
            continue

        atm = reg[reg["mny"].abs() <= 0.02]["iv_calc"].mean()
        put_wing = reg[(reg["mny"] >= -0.25) & (reg["mny"] <= -0.08)]["iv_calc"].mean()
        call_wing = reg[(reg["mny"] >= 0.08) & (reg["mny"] <= 0.25)]["iv_calc"].mean()

        iv_90 = reg[(reg["mny"] >= -0.12) & (reg["mny"] <= -0.08)]["iv_calc"].mean()
        iv_100 = reg[reg["mny"].abs() <= 0.02]["iv_calc"].mean()
        iv_110 = reg[(reg["mny"] >= 0.08) & (reg["mny"] <= 0.12)]["iv_calc"].mean()

        wide_skew = put_wing - atm if pd.notna(put_wing) and pd.notna(atm) else np.nan
        wide_curvature = (iv_90 + iv_110) / 2 - iv_100

        wide_stats.append({
            "regime": regime,
            "wide_skew": wide_skew,
            "wide_curvature": wide_curvature
        })

    wide_df = pd.DataFrame(wide_stats)

    # ==============================
    # Narrow bandwidth
    # ==============================
    narrow_stats = []
    for regime in ["Low", "Normal", "High"]:
        reg = band[band["regime"] == regime]
        if reg.empty:
            continue

        atm = reg[reg["mny"].abs() <= 0.02]["iv_calc"].mean()
        put_wing = reg[(reg["mny"] >= -0.12) & (reg["mny"] <= -0.08)]["iv_calc"].mean()
        call_wing = reg[(reg["mny"] >= 0.08) & (reg["mny"] <= 0.12)]["iv_calc"].mean()

        narrow_skew = put_wing - atm if pd.notna(put_wing) and pd.notna(atm) else np.nan
        narrow_curvature = (put_wing + call_wing) / 2 - atm

        narrow_stats.append({
            "regime": regime,
            "narrow_skew": narrow_skew,
            "narrow_curvature": narrow_curvature
        })

    narrow_df = pd.DataFrame(narrow_stats)

    # ==============================
    # Combine and compare
    # ==============================
    summary = wide_df.merge(narrow_df, on="regime", how="inner")

    summary["wide_skew_pp"] = summary["wide_skew"] * 100
    summary["narrow_skew_pp"] = summary["narrow_skew"] * 100
    summary["wide_curvature_pp"] = summary["wide_curvature"] * 100
    summary["narrow_curvature_pp"] = summary["narrow_curvature"] * 100

    summary["skew_diff_pp"] = summary["wide_skew_pp"] - summary["narrow_skew_pp"]
    summary["curvature_diff_pp"] = summary["wide_curvature_pp"] - summary["narrow_curvature_pp"]

    summary = summary[["regime", "wide_skew_pp", "narrow_skew_pp", "skew_diff_pp",
                       "wide_curvature_pp", "narrow_curvature_pp", "curvature_diff_pp"]]

    summary.to_csv(OUT / "sensitivity_analysis_summary.csv", index=False)

    print("\n=== Sensitivity Analysis Summary ===")
    print(summary.round(4))

    print("\n=== Interpretation ===")
    print("Small differences (<0.5 vol pts) indicate results are robust to bandwidth choice.")
    print("Large differences suggest results are sensitive to parameter selection.")


if __name__ == "__main__":
    main()
