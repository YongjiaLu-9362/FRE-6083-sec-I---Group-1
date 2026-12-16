
"""
Albert's - AAPL Volatility Surface

Project: FRE-6083 Quantitative Methods in Finance

Construct historical implied volatility surfaces
and compare volatility smiles across maturities
and market conditions.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

from scipy.interpolate import griddata


# ============================================================
# 1. Project paths
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "albert"
FIG = ROOT / "figures" / "albert"

OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

plt.style.use("seaborn-v0_8-whitegrid")


# ============================================================
# 2. Load historical IV data
# ============================================================

print("Loading historical IV data ...")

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
        "moneyness",
        "log_moneyness",
        "calculated_iv",
        "surface_candidate",
        "relative_spread",
    ]
)

daily = pd.read_csv(
    OUT / "aapl_atm_iv_30d.csv",
    parse_dates=["date"]
)

df = df.loc[df["surface_candidate"]].copy()

df["days_to_expiry"] = (
    df["time_to_maturity"] * 365
)

print(f"Candidate quotes: {len(df):,}")


# ============================================================
# 3. Select representative market dates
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
    "Validation Sample": validation_date,
}

print("\n=== Selected Dates ===")

for name, date in SCENARIOS.items():

    iv = daily.loc[
        daily["date"].eq(date),
        "atm_iv_30d"
    ].iloc[0]

    print(
        f"{name}: {date.date()} | "
        f"ATM IV = {iv:.2%}"
    )


# ============================================================
# 4. Prepare option surface observations
# ============================================================

def prepare_surface(date):

    subset = df.loc[
        df["quote_date"].eq(date)
    ].copy()

    if subset.empty:
        raise ValueError(
            f"No surface data for {date}"
        )

    # Use the latest snapshot on the selected date
    latest = subset["quote_unixtime"].max()

    subset = subset.loc[
        subset["quote_unixtime"].eq(latest)
    ].copy()

    # Prefer out-of-the-money options:
    # puts below ATM and calls above ATM.
    otm = (
        (
            subset["option_type"].eq("put")
            & (subset["moneyness"] <= 1)
        )
        |
        (
            subset["option_type"].eq("call")
            & (subset["moneyness"] >= 1)
        )
    )

    subset = subset.loc[otm].copy()

    # Combine repeated strike/maturity observations
    surface = (
        subset.groupby(
            ["moneyness", "days_to_expiry"],
            as_index=False
        )
        .agg(
            iv=("calculated_iv", "median"),
            quote_count=("calculated_iv", "size"),
        )
    )

    return surface


# ============================================================
# 5. Interpolate volatility surface
# ============================================================

def interpolate_surface(surface):

    x = np.linspace(0.8, 1.2, 81)
    y = np.linspace(7, 365, 100)

    X, Y = np.meshgrid(x, y)

    Z = griddata(
        points=surface[
            ["moneyness", "days_to_expiry"]
        ].to_numpy(),
        values=surface["iv"].to_numpy(),
        xi=(X, Y),
        method="linear",
        rescale=True,
    )

    # Missing grid points remain NaN.
    # No extrapolation outside observed support.

    return X, Y, Z


# ============================================================
# 6. Generate individual 3D surfaces
# ============================================================

surface_results = {}

summary = []

for name, date in SCENARIOS.items():

    print(f"\nProcessing {name} ...")

    surface = prepare_surface(date)

    X, Y, Z = interpolate_surface(surface)

    surface_results[name] = (
        date, surface, X, Y, Z
    )

    finite = np.isfinite(Z)

    if not finite.any():
        raise ValueError(
            f"No valid interpolated surface for {name}"
        )

    summary.append({
        "market_condition": name,
        "date": date,
        "observed_points": len(surface),
        "available_maturities": (
            surface["days_to_expiry"].nunique()
        ),
        "min_observed_iv": surface["iv"].min(),
        "max_observed_iv": surface["iv"].max(),
        "grid_coverage": finite.mean(),
    })

    fig = plt.figure(figsize=(11, 8))

    ax = fig.add_subplot(
        111,
        projection="3d"
    )

    plot = ax.plot_surface(
        X,
        Y,
        Z,
        cmap="viridis",
        linewidth=0,
        antialiased=True,
        alpha=0.95,
    )

    ax.set_title(
        f"AAPL Implied Volatility Surface\n"
        f"{name} — {date.date()}",
        fontsize=15,
        fontweight="bold",
        pad=20,
    )

    ax.set_xlabel(
        "Moneyness (K/S)",
        labelpad=10
    )

    ax.set_ylabel(
        "Days to Expiration",
        labelpad=10
    )

    ax.set_zlabel(
        "Annualized IV",
        labelpad=10
    )

    ax.zaxis.set_major_formatter(
        mtick.PercentFormatter(xmax=1.0)
    )

    ax.view_init(
        elev=28,
        azim=-135
    )

    colorbar = fig.colorbar(
        plot,
        ax=ax,
        shrink=0.6,
        pad=0.12,
    )

    colorbar.set_label(
        "Implied Volatility"
    )

    colorbar.ax.yaxis.set_major_formatter(
        mtick.PercentFormatter(xmax=1.0)
    )

    filename = (
        f"aapl_surface_{date:%Y%m%d}"
    )

    fig.savefig(
        FIG / f"{filename}.png",
        dpi=300,
        bbox_inches="tight"
    )

    fig.savefig(
        FIG / f"{filename}.pdf",
        bbox_inches="tight"
    )

    plt.close(fig)

    surface.to_csv(
        OUT / f"{filename}_observations.csv",
        index=False
    )


# ============================================================
# 7. Compare surfaces using common vertical scale
# ============================================================

print("\nCreating surface comparison ...")

global_min = min(
    np.nanmin(item[4])
    for item in surface_results.values()
)

global_max = max(
    np.nanmax(item[4])
    for item in surface_results.values()
)

fig = plt.figure(figsize=(18, 6))

for i, (name, result) in enumerate(
    surface_results.items(),
    start=1
):

    date, surface, X, Y, Z = result

    ax = fig.add_subplot(
        1, 3, i,
        projection="3d"
    )

    plot = ax.plot_surface(
        X, Y, Z,
        cmap="viridis",
        vmin=global_min,
        vmax=global_max,
        linewidth=0,
        antialiased=True,
    )

    ax.set_title(
        f"{name}\n{date.date()}",
        fontweight="bold"
    )

    ax.set_xlabel("Moneyness")
    ax.set_ylabel("DTE")
    ax.set_zlabel("IV")

    ax.set_zlim(
        global_min,
        global_max
    )

    ax.zaxis.set_major_formatter(
        mtick.PercentFormatter(xmax=1.0)
    )

    ax.view_init(
        elev=28,
        azim=-135
    )

fig.suptitle(
    "AAPL Implied Volatility Surfaces "
    "Across Market Conditions",
    fontsize=16,
    fontweight="bold"
)

fig.subplots_adjust(
    left=0.02,
    right=0.98,
    bottom=0.05,
    top=0.85,
    wspace=0.15
)

fig.savefig(
    FIG / "aapl_surface_comparison.png",
    dpi=300,
    bbox_inches="tight"
)

fig.savefig(
    FIG / "aapl_surface_comparison.pdf",
    bbox_inches="tight"
)

plt.close(fig)


# ============================================================
# 8. Save surface summary
# ============================================================

summary = pd.DataFrame(summary)

summary.to_csv(
    OUT / "volatility_surface_summary.csv",
    index=False
)

print("\n=== Volatility Surface Summary ===")

print(
    summary.to_string(index=False)
)

print("\nAll volatility surfaces saved to:")
print(FIG)
