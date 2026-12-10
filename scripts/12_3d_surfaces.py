"""Step 12: 3D volatility surface plots for representative dates.

Creates 3D volatility surface plots for:
- Low volatility date (minimum ATM IV)
- High volatility date (maximum ATM IV)
- Validation date (most recent date)

Uses scipy.interpolate.griddata for surface interpolation.

Outputs:
- results/figures/surface_low_vol.png
- results/figures/surface_high_vol.png
- results/figures/surface_validation.png
- results/figures/surface_comparison.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
from scipy.interpolate import griddata

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # Load IV data
    df = pd.read_parquet(PROC / "options_iv.parquet")
    df = df[df["iv_status"] == "ok"].copy()
    df["mny"] = np.log(df["STRIKE"] / df["UNDERLYING_LAST"])
    df["is_call"] = df["option_type"] == "call"
    df["otm"] = np.where(df["is_call"], df["STRIKE"] > df["UNDERLYING_LAST"],
                         df["STRIKE"] < df["UNDERLYING_LAST"])

    # Load ATM IV to find representative dates
    skew = pd.read_parquet(PROC / "iv_skew_daily.parquet")
    skew["date"] = pd.to_datetime(skew["quote_date"])

    # Find low and high IV dates
    low_date = skew.loc[skew["atm_iv"].idxmin(), "date"]
    high_date = skew.loc[skew["atm_iv"].idxmax(), "date"]
    validation_date = skew["date"].max()

    SCENARIOS = {
        "Low Volatility": low_date,
        "High Volatility": high_date,
        "Validation": validation_date,
    }

    print("=== Selected Dates ===")
    for name, date in SCENARIOS.items():
        iv = skew.loc[skew["date"] == date, "atm_iv"].iloc[0]
        print(f"{name}: {date.date()} | ATM IV = {iv:.2%}")

    # ==============================
    # Prepare surface for each date
    # ==============================
    surface_results = {}

    for name, date in SCENARIOS.items():
        print(f"\nProcessing {name}...")

        subset = df[df["quote_date"] == date.date()].copy()
        if subset.empty:
            print(f"  No data for {date}")
            continue

        # Use OTM options only
        subset = subset[subset["otm"]].copy()

        # Aggregate by moneyness and DTE
        surface = (subset.groupby(["mny", "dte"], as_index=False)
                   .agg(iv=("iv_calc", "median"),
                        n=("iv_calc", "size"))
                   .reset_index(drop=True))

        print(f"  Surface points: {len(surface):,}")

        # Interpolate to grid
        x = np.linspace(surface["mny"].min(), surface["mny"].max(), 61)
        y = np.linspace(surface["dte"].min(), surface["dte"].max(), 80)
        X, Y = np.meshgrid(x, y)

        points = surface[["mny", "dte"]].to_numpy()
        values = surface["iv"].to_numpy()

        Z = griddata(points, values, (X, Y), method="linear", rescale=True, fill_value=np.nan)

        surface_results[name] = (date, surface, X, Y, Z)

    # ==============================
    # Generate individual surfaces
    # ==============================
    for name, (date, surface, X, Y, Z) in surface_results.items():
        fig = plt.figure(figsize=(11, 8))
        ax = fig.add_subplot(111, projection="3d")

        plot = ax.plot_surface(X, Y, Z, cmap="viridis", linewidth=0,
                               antialiased=True, alpha=0.95)

        ax.set_title(f"AAPL Implied Volatility Surface\n{name} — {date.date()}",
                     fontsize=15, fontweight="bold", pad=20)
        ax.set_xlabel("Moneyness (K/S)", labelpad=10)
        ax.set_ylabel("Days to Expiration", labelpad=10)
        ax.set_zlabel("Annualized IV", labelpad=10)
        ax.zaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.view_init(elev=28, azim=-135)

        colorbar = fig.colorbar(plot, ax=ax, shrink=0.6, pad=0.12)
        colorbar.set_label("Implied Volatility")
        colorbar.ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))

        filename = f"surface_{name.lower().replace(' ', '_')}"
        fig.savefig(FIG / f"{filename}.png", dpi=300, bbox_inches="tight")
        plt.close(fig)

        print(f"  Saved: {filename}.png")

    # ==============================
    # Generate comparison plot
    # ==============================
    print("\nCreating surface comparison...")

    # Filter out surfaces with all NaN
    valid_surfaces = {k: v for k, v in surface_results.items()
                      if np.isfinite(v[4]).any()}

    if len(valid_surfaces) < 2:
        print("Not enough valid surfaces for comparison plot")
        return

    global_min = min(np.nanmin(item[4]) for item in valid_surfaces.values())
    global_max = max(np.nanmax(item[4]) for item in valid_surfaces.values())

    n_valid = len(valid_surfaces)
    fig = plt.figure(figsize=(6 * n_valid, 6))

    for i, (name, (date, surface, X, Y, Z)) in enumerate(valid_surfaces.items(), start=1):
        ax = fig.add_subplot(1, n_valid, i, projection="3d")

        plot = ax.plot_surface(X, Y, Z, cmap="viridis",
                               vmin=global_min, vmax=global_max,
                               linewidth=0, antialiased=True)

        ax.set_title(f"{name}\n{date.date()}", fontweight="bold")
        ax.set_xlabel("Moneyness")
        ax.set_ylabel("DTE")
        ax.set_zlabel("IV")
        ax.set_zlim(global_min, global_max)
        ax.zaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.view_init(elev=28, azim=-135)

    fig.suptitle("AAPL Implied Volatility Surfaces Across Market Conditions",
                 fontsize=16, fontweight="bold")
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.05, top=0.85, wspace=0.15)

    fig.savefig(FIG / "surface_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"Saved: surface_comparison.png")
    print(f"\nAll figures saved to: {FIG}")


if __name__ == "__main__":
    main()
