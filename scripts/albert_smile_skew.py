
"""
Albert's - Volatility Smile, Skew and Market Regime Analysis

AAPL historical options, 2016-2023 Q1.

Strike interpolation and constant-maturity total variance
interpolation. No extrapolation.
"""

from pathlib import Path
import json

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick


ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "albert"
FIG = ROOT / "figures" / "albert"

OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

plt.style.use("seaborn-v0_8-whitegrid")

MONEYNESS_GRID = np.round(
    np.linspace(0.8, 1.2, 41), 4
)

TARGET_DAYS = [30, 60, 90, 180]

MAX_STRIKE_GAP = 0.10
MAX_MATURITY_GAP = 60


# ============================================================
# 1. Load datasets
# ============================================================

print("Loading historical IV data ...")

df = pd.read_parquet(
    DATA / "aapl_options_with_iv.parquet",
    columns=[
        "quote_date",
        "quote_unixtime",
        "option_type",
        "time_to_maturity",
        "moneyness",
        "calculated_iv",
        "surface_candidate",
    ]
)

daily = pd.read_csv(
    OUT / "aapl_atm_iv_30d.csv",
    parse_dates=["date"]
)

df = df.loc[df["surface_candidate"]].copy()

# Retain latest daily snapshot

latest = df.groupby(
    "quote_date"
)["quote_unixtime"].transform("max")

df = df.loc[
    df["quote_unixtime"].eq(latest)
].copy()

# Prefer OTM options

otm = (
    (
        df["option_type"].eq("put")
        & (df["moneyness"] <= 1)
    )
    |
    (
        df["option_type"].eq("call")
        & (df["moneyness"] >= 1)
    )
)

df = df.loc[otm].copy()

df["dte"] = (
    df["time_to_maturity"] * 365
)

print(f"OTM candidate quotes: {len(df):,}")


# ============================================================
# 2. Interpolation without extrapolation
# ============================================================

def interpolate(x, y, target, max_gap):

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

    exact = np.isclose(
        x, target,
        atol=1e-8,
        rtol=0
    )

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

    weight = (
        (target - x[i])
        / (x[j] - x[i])
    )

    return float(
        y[i] + weight * (y[j] - y[i])
    )


# ============================================================
# 3. Construct daily fixed-maturity smiles
# ============================================================

print("Constructing daily volatility smiles ...")

records = []

for date, group in df.groupby("quote_date"):

    term_records = []

    # Interpolate across strikes for each maturity

    for dte, maturity_group in group.groupby("dte"):

        chain = (
            maturity_group
            .groupby("moneyness", as_index=False)
            ["calculated_iv"]
            .median()
            .sort_values("moneyness")
        )

        x = np.log(
            chain["moneyness"].to_numpy()
        )

        y = chain["calculated_iv"].to_numpy()

        for m in MONEYNESS_GRID:

            iv = interpolate(
                x,
                y,
                np.log(m),
                MAX_STRIKE_GAP
            )

            if not np.isfinite(iv):
                continue

            term_records.append({
                "dte": dte,
                "moneyness": m,
                "variance": iv**2 * dte / 365
            })

    if not term_records:
        continue

    term = pd.DataFrame(term_records)

    # Interpolate total variance across maturities

    for m, smile_group in term.groupby(
        "moneyness"
    ):

        x = smile_group["dte"].to_numpy()
        y = smile_group["variance"].to_numpy()

        for target in TARGET_DAYS:

            variance = interpolate(
                x,
                y,
                target,
                MAX_MATURITY_GAP
            )

            if (
                not np.isfinite(variance)
                or variance <= 0
            ):
                continue

            iv = np.sqrt(
                variance / (target / 365)
            )

            records.append({
                "date": date,
                "moneyness": m,
                "target_days": target,
                "iv": float(iv)
            })


smiles = pd.DataFrame(records)

if smiles.empty:
    raise ValueError("No valid smiles constructed.")

print(f"Smile observations: {len(smiles):,}")

smiles.to_parquet(
    DATA / "aapl_fixed_maturity_smiles.parquet",
    index=False
)


# ============================================================
# 4. Representative dates
# ============================================================

low_date = daily.loc[
    daily["atm_iv_30d"].idxmin(), "date"
]

high_date = daily.loc[
    daily["atm_iv_30d"].idxmax(), "date"
]

validation_date = daily["date"].max()

SCENARIOS = {
    "Low Volatility": low_date,
    "High Volatility": high_date,
    "Validation Sample": validation_date
}


# ============================================================
# 5. Plot smiles across maturities
# ============================================================

for name, date in SCENARIOS.items():

    selected = smiles.loc[
        smiles["date"].eq(date)
    ]

    fig, ax = plt.subplots(figsize=(10, 6))

    for target in TARGET_DAYS:

        curve = selected.loc[
            selected["target_days"].eq(target)
        ]

        curve = (
            curve.set_index("moneyness")
            ["iv"]
            .reindex(MONEYNESS_GRID)
        )

        if curve.notna().any():

            ax.plot(
                curve.index,
                curve.values,
                linewidth=2,
                label=f"{target}-day maturity"
            )

    ax.axvline(
        1.0,
        linestyle="--",
        color="gray",
        alpha=0.7
    )

    ax.set_title(
        f"AAPL Volatility Smile\n"
        f"{name} — {date.date()}",
        fontsize=15,
        fontweight="bold"
    )

    ax.set_xlabel("Moneyness (K/S)")
    ax.set_ylabel("Annualized Implied Volatility")

    ax.yaxis.set_major_formatter(
        mtick.PercentFormatter(xmax=1.0)
    )

    ax.legend()

    fig.tight_layout()

    filename = f"aapl_smile_{date:%Y%m%d}"

    for ext in ["png", "pdf"]:

        fig.savefig(
            FIG / f"{filename}.{ext}",
            dpi=300,
            bbox_inches="tight"
        )

    plt.close(fig)


# ============================================================
# 6. Compare 30-day smiles across selected dates
# ============================================================

fig, ax = plt.subplots(figsize=(11, 6))

for name, date in SCENARIOS.items():

    curve = smiles.loc[
        smiles["date"].eq(date)
        & smiles["target_days"].eq(30)
    ]

    curve = (
        curve.set_index("moneyness")
        ["iv"]
        .reindex(MONEYNESS_GRID)
    )

    ax.plot(
        curve.index,
        curve.values,
        linewidth=2,
        label=f"{name} ({date.date()})"
    )

ax.axvline(
    1.0,
    color="gray",
    linestyle="--"
)

ax.set_title(
    "AAPL 30-Day Volatility Smile Across Market Conditions",
    fontsize=14,
    fontweight="bold"
)

ax.set_xlabel("Moneyness (K/S)")
ax.set_ylabel("Annualized Implied Volatility")

ax.yaxis.set_major_formatter(
    mtick.PercentFormatter(xmax=1.0)
)

ax.legend()

fig.tight_layout()

for ext in ["png", "pdf"]:

    fig.savefig(
        FIG / f"aapl_smile_comparison.{ext}",
        dpi=300,
        bbox_inches="tight"
    )

plt.close(fig)


# ============================================================
# 7. Define market volatility regimes
# ============================================================

main = daily.loc[
    daily["sample"].eq("main")
].copy()

q25 = main["atm_iv_30d"].quantile(0.25)
q75 = main["atm_iv_30d"].quantile(0.75)

daily["regime"] = np.select(
    [
        daily["atm_iv_30d"] <= q25,
        daily["atm_iv_30d"] >= q75
    ],
    [
        "Low",
        "High"
    ],
    default="Normal"
)

print("\n=== Market Regime Thresholds ===")
print(f"Low threshold: {q25:.2%}")
print(f"High threshold: {q75:.2%}")

print(
    daily.groupby(
        ["sample", "regime"]
    ).size()
)


# ============================================================
# 8. Calculate daily 30-day skew and curvature
# ============================================================

smile_30 = smiles.loc[
    smiles["target_days"].eq(30)
].copy()

wide = smile_30.pivot(
    index="date",
    columns="moneyness",
    values="iv"
)

wide = wide.reindex(
    columns=[0.9, 1.0, 1.1]
)

wide.columns = [
    "iv_90",
    "iv_100",
    "iv_110"
]

wide = wide.reset_index()

wide["downside_skew"] = (
    wide["iv_90"] - wide["iv_110"]
)

wide["curvature"] = (
    (wide["iv_90"] + wide["iv_110"]) / 2
    - wide["iv_100"]
)

metrics = daily.merge(
    wide,
    on="date",
    how="left",
    validate="one_to_one"
)

metrics.to_csv(
    OUT / "aapl_daily_smile_skew.csv",
    index=False
)

print("\n=== Skew Coverage ===")
print(
    metrics[
        ["downside_skew", "curvature"]
    ].notna().sum()
)

metrics_main = metrics.loc[
    metrics["sample"].eq("main")
].copy()

# Complete observations for comparable summaries

metrics_main = metrics_main.dropna(
    subset=[
        "iv_90",
        "iv_100",
        "iv_110",
        "downside_skew",
        "curvature"
    ]
)

summary = (
    metrics_main.groupby("regime")
    .agg(
        observations=("downside_skew", "count"),
        mean_atm_iv=("atm_iv_30d", "mean"),
        mean_downside_iv=("iv_90", "mean"),
        mean_upside_iv=("iv_110", "mean"),
        mean_skew=("downside_skew", "mean"),
        median_skew=("downside_skew", "median"),
        mean_curvature=("curvature", "mean"),
        median_curvature=("curvature", "median")
    )
    .reindex(["Low", "Normal", "High"])
)

summary.to_csv(
    OUT / "market_regime_skew_summary.csv"
)

print("\n=== Market Regime Skew Summary ===")

print(summary.to_string())


# ============================================================
# 9. Market regime average smiles
# ============================================================

regime_smiles = smile_30.merge(
    daily[
        ["date", "sample", "regime"]
    ],
    on="date",
    how="inner"
)

regime_smiles = regime_smiles.loc[
    regime_smiles["sample"].eq("main")
].copy()

# Use a common central moneyness range and
# complete daily curves for a fair comparison.

central_grid = np.round(
    np.linspace(0.9, 1.1, 21),
    4
)

regime_wide = regime_smiles.pivot(
    index=["date", "regime"],
    columns="moneyness",
    values="iv"
)

regime_wide = regime_wide.reindex(
    columns=central_grid
).dropna()

average_smile = regime_wide.groupby(
    level="regime"
).mean()

print("\n=== Complete Smile Dates by Regime ===")

print(
    regime_wide.groupby(
        level="regime"
    ).size()
)

average_smile.to_csv(
    OUT / "average_smile_by_regime.csv"
)

fig, ax = plt.subplots(figsize=(10, 6))

for regime in ["Low", "Normal", "High"]:

    if regime not in average_smile.index:
        continue

    curve = average_smile.loc[regime]

    ax.plot(
        curve.index,
        curve.values,
        linewidth=2.3,
        label=f"{regime} volatility"
    )

ax.axvline(
    1.0,
    linestyle="--",
    color="gray"
)

ax.set_title(
    "Average AAPL 30-Day Volatility Smile by Market Regime",
    fontsize=14,
    fontweight="bold"
)

ax.set_xlabel("Moneyness (K/S)")
ax.set_ylabel("Annualized Implied Volatility")

ax.yaxis.set_major_formatter(
    mtick.PercentFormatter(xmax=1.0)
)

ax.legend()

fig.tight_layout()

for ext in ["png", "pdf"]:

    fig.savefig(
        FIG / f"aapl_average_smile_by_regime.{ext}",
        dpi=300,
        bbox_inches="tight"
    )

plt.close(fig)


# ============================================================
# 10. Plot skew and curvature by market regime
# ============================================================

for metric, title, filename in [
    (
        "downside_skew",
        "30-Day Downside Skew by Market Regime",
        "aapl_skew_by_regime"
    ),
    (
        "curvature",
        "30-Day Smile Curvature by Market Regime",
        "aapl_curvature_by_regime"
    )
]:

    groups = []
    labels = []

    for regime in ["Low", "Normal", "High"]:

        values = metrics_main.loc[
            metrics_main["regime"].eq(regime),
            metric
        ].dropna().to_numpy()

        if len(values) > 0:

            groups.append(values * 100)
            labels.append(regime)

    if not groups:
        continue

    fig, ax = plt.subplots(figsize=(9, 6))

    ax.boxplot(groups, showfliers=False)

    ax.set_xticks(
        np.arange(1, len(labels) + 1),
        labels
    )

    ax.axhline(
        0,
        linestyle="--",
        color="gray"
    )

    ax.set_title(
        title,
        fontsize=15,
        fontweight="bold"
    )

    ax.set_xlabel("Market Regime")
    ax.set_ylabel("Volatility Difference (percentage points)")

    fig.tight_layout()

    for ext in ["png", "pdf"]:

        fig.savefig(
            FIG / f"{filename}.{ext}",
            dpi=300,
            bbox_inches="tight"
        )

    plt.close(fig)


# ============================================================
# 11. Save analysis audit
# ============================================================

audit = {
    "low_regime_threshold": float(q25),
    "high_regime_threshold": float(q75),

    "total_atm_iv_dates": int(len(daily)),

    "smile_records": int(len(smiles)),

    "smile_dates": int(
        smiles["date"].nunique()
    ),

    "valid_skew_dates": int(
        metrics["downside_skew"].notna().sum()
    ),

    "valid_curvature_dates": int(
        metrics["curvature"].notna().sum()
    ),

    "main_complete_metric_dates": int(
        len(metrics_main)
    ),

    "complete_average_smile_dates": int(
        len(regime_wide)
    ),

    "regime_counts": (
        daily["regime"].value_counts().to_dict()
    ),

    "target_maturities": TARGET_DAYS,

    "max_log_strike_gap": MAX_STRIKE_GAP,

    "max_maturity_gap_days": MAX_MATURITY_GAP,

    "extrapolation": False
}

report_path = OUT / "smile_skew_report.json"

report_path.write_text(
    json.dumps(audit, indent=4, default=int)
)

print("\n=== Smile and Skew Audit ===")
print(json.dumps(audit, indent=4, default=int))

print("\nAll smile and skew analyses completed.")
print(f"Figures: {FIG}")
print(f"Outputs: {OUT}")
