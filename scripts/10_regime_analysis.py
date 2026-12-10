"""Step 10: Regime-specific smile, skew, and curvature analysis.

Generates detailed regime analysis with:
- Average smile by VIX regime (Low/Normal/High)
- Skew by regime
- Curvature by regime
- Market regime skew summary

Uses VIX quartiles to define regimes:
- Low: VIX <= 25th percentile
- Normal: 25th < VIX <= 75th percentile
- High: VIX > 75th percentile

Outputs:
- results/figures/regime_smile.png
- results/figures/regime_skew.png
- results/figures/regime_curvature.png
- results/average_smile_by_regime.csv
- results/market_regime_skew_summary.csv
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "results" / "figures"
OUT = ROOT / "results"
FIG.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # Load IV data
    df = pd.read_parquet(PROC / "options_iv.parquet")
    df = df[df["iv_status"] == "ok"].copy()
    df["T"] = df["dte"] / 365.0
    df["mny"] = np.log(df["STRIKE"] / df["UNDERLYING_LAST"])
    df["is_call"] = df["option_type"] == "call"
    df["otm"] = np.where(df["is_call"], df["STRIKE"] > df["UNDERLYING_LAST"],
                         df["STRIKE"] < df["UNDERLYING_LAST"])

    # Load VIX
    vix = pd.read_parquet(PROC / "vix_daily.parquet")
    vix_close = vix[("Close", "^VIX")]
    vix_dates = pd.to_datetime(vix.index).date
    vix_series = pd.Series(vix_close.to_numpy(), index=vix_dates, name="vix")

    # Define VIX regimes
    v25 = vix_series.quantile(0.25)
    v75 = vix_series.quantile(0.75)

    print(f"VIX thresholds: q25={v25:.1f}, q75={v75:.1f}")

    # Filter to ~30 DTE OTM options
    band = df[df["otm"] & df["dte"].between(25, 45)].copy()
    band["vix"] = band["quote_date"].map(vix_series)

    def assign_regime(v):
        if pd.isna(v):
            return None
        if v <= v25:
            return "Low"
        elif v <= v75:
            return "Normal"
        else:
            return "High"

    band["regime"] = band["vix"].apply(assign_regime)
    band = band.dropna(subset=["regime"])

    print(f"Band observations: {len(band):,}")

    # ==============================
    # Average smile by regime
    # ==============================
    smile_edges = np.linspace(-0.30, 0.30, 31)
    band["mny_bin"] = pd.cut(band["mny"], bins=smile_edges)

    regime_smiles = []
    for regime in ["Low", "Normal", "High"]:
        reg = band[band["regime"] == regime]
        if reg.empty:
            continue
        piv = reg.groupby("mny_bin", observed=True)["iv_calc"].mean()
        centers = np.array([iv.mid for iv in piv.index])
        regime_smiles.append({
            "regime": regime,
            "moneyness": centers,
            "iv": piv.to_numpy()
        })

    regime_smiles_df = pd.DataFrame(regime_smiles)
    regime_smiles_df.to_csv(OUT / "average_smile_by_regime.csv", index=False)

    # Plot average smiles
    fig, ax = plt.subplots(figsize=(10, 6))
    for row in regime_smiles_df.itertuples():
        ax.plot(row.moneyness, row.iv * 100, marker="o", ms=4, lw=1.5,
                label=f"{row.regime} VIX")
    ax.axvline(0, color="grey", lw=0.5, ls="--")
    ax.set_xlabel("Log-moneyness ln(K/S)")
    ax.set_ylabel("IV (%)")
    ax.set_title("AAPL Average Implied Volatility Smile by VIX Regime (~30 DTE)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "regime_smile.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # ==============================
    # Skew and curvature by regime
    # ==============================
    regime_stats = []
    for regime in ["Low", "Normal", "High"]:
        reg = band[band["regime"] == regime]
        if reg.empty:
            continue

        # ATM IV
        atm = reg[reg["mny"].abs() <= 0.02]["iv_calc"].mean()

        # Put wing (0.08 to 0.25 below ATM)
        put_wing = reg[(reg["mny"] >= -0.25) & (reg["mny"] <= -0.08)]["iv_calc"].mean()

        # Call wing (0.08 to 0.25 above ATM)
        call_wing = reg[(reg["mny"] >= 0.08) & (reg["mny"] <= 0.25)]["iv_calc"].mean()

        # Curvature
        iv_90 = reg[(reg["mny"] >= -0.12) & (reg["mny"] <= -0.08)]["iv_calc"].mean()
        iv_100 = reg[reg["mny"].abs() <= 0.02]["iv_calc"].mean()
        iv_110 = reg[(reg["mny"] >= 0.08) & (reg["mny"] <= 0.12)]["iv_calc"].mean()
        curvature = (iv_90 + iv_110) / 2 - iv_100

        skew_put = put_wing - atm if pd.notna(put_wing) and pd.notna(atm) else np.nan
        skew_call = call_wing - atm if pd.notna(call_wing) and pd.notna(atm) else np.nan

        regime_stats.append({
            "regime": regime,
            "n_obs": len(reg),
            "atm_iv": atm,
            "put_wing_iv": put_wing,
            "call_wing_iv": call_wing,
            "skew_put": skew_put,
            "skew_call": skew_call,
            "curvature": curvature
        })

    regime_stats_df = pd.DataFrame(regime_stats)
    regime_stats_df.to_csv(OUT / "market_regime_skew_summary.csv", index=False)

    print("\n=== Regime Statistics ===")
    print(regime_stats_df.round(4))

    # Plot skew by regime
    fig, ax = plt.subplots(figsize=(8, 5))
    regimes = regime_stats_df["regime"].tolist()
    skews = (regime_stats_df["skew_put"] * 100).tolist()
    ax.bar(regimes, skews, color=["green", "orange", "red"], alpha=0.7)
    ax.axhline(0, color="grey", lw=0.5)
    ax.set_ylabel("Put-wing Skew (vol pts)")
    ax.set_title("AAPL Volatility Skew by VIX Regime")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(FIG / "regime_skew.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # Plot curvature by regime
    fig, ax = plt.subplots(figsize=(8, 5))
    curvatures = (regime_stats_df["curvature"] * 100).tolist()
    ax.bar(regimes, curvatures, color=["green", "orange", "red"], alpha=0.7)
    ax.axhline(0, color="grey", lw=0.5)
    ax.set_ylabel("Curvature (vol pts)")
    ax.set_title("AAPL Volatility Curvature by VIX Regime")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(FIG / "regime_curvature.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"\nFigures saved to: {FIG}")
    print(f"CSVs saved to: {OUT}")


if __name__ == "__main__":
    main()
