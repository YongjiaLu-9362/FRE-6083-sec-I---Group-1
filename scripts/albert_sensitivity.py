
"""
Albert's - Smile and Skew Sensitivity Analysis
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "albert"

smiles = pd.read_parquet(
    DATA / "aapl_fixed_maturity_smiles.parquet"
)

daily = pd.read_csv(
    OUT / "aapl_daily_smile_skew.csv",
    parse_dates=["date"]
)

daily = daily.loc[
    daily["sample"].eq("main")
].copy()

smiles = smiles.loc[
    smiles["target_days"].eq(30)
]

wide = smiles.pivot(
    index="date",
    columns="moneyness",
    values="iv"
)

wide = wide.reindex(
    columns=[0.95, 1.00, 1.05]
)

wide.columns = [
    "iv_95", "iv_100_narrow", "iv_105"
]

wide = wide.reset_index()

wide["narrow_skew"] = (
    wide["iv_95"] - wide["iv_105"]
)

wide["narrow_curvature"] = (
    (wide["iv_95"] + wide["iv_105"]) / 2
    - wide["iv_100_narrow"]
)

result = daily.merge(
    wide,
    on="date",
    how="left",
    validate="one_to_one"
)

summary = []

for regime in ["Low", "Normal", "High"]:

    group = result.loc[
        result["regime"].eq(regime)
    ]

    valid = group.dropna(
        subset=["narrow_skew", "narrow_curvature"]
    )

    common = valid.dropna(
        subset=["downside_skew", "curvature"]
    )

    summary.append({
        "regime": regime,
        "total_dates": len(group),
        "valid_dates": len(valid),
        "coverage_pct": len(valid) / len(group) * 100,

        "mean_narrow_skew_pp":
            valid["narrow_skew"].mean() * 100,

        "mean_narrow_curvature_pp":
            valid["narrow_curvature"].mean() * 100,

        "common_sample_dates": len(common),

        "common_wide_skew_pp":
            common["downside_skew"].mean() * 100,

        "common_narrow_skew_pp":
            common["narrow_skew"].mean() * 100,

        "common_wide_curvature_pp":
            common["curvature"].mean() * 100,

        "common_narrow_curvature_pp":
            common["narrow_curvature"].mean() * 100
    })

summary = pd.DataFrame(summary)

summary.to_csv(
    OUT / "sensitivity_analysis_summary.csv",
    index=False
)

print("\n=== Sensitivity Analysis ===")
print(summary.round(4).to_string(index=False))

print("\nResults saved successfully.")
