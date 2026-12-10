"""Step 9: Historical ATM IV chart with annual statistics.

Creates a historical 30-day ATM IV time series chart with:
- Annual statistics (mean, median, min, max, std by year)
- Validation sample shading (2023)
- Peak IV annotation
- Comparison to previous branch implementation

Outputs:
- results/figures/atm_iv_history.png
- results/annual_atm_iv_statistics.csv
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "results" / "figures"
OUT = ROOT / "results"
FIG.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # Load ATM IV from current implementation (from iv_skew_daily.parquet)
    df = pd.read_parquet(PROC / "iv_skew_daily.parquet")
    df = df.sort_values("quote_date")
    df["date"] = pd.to_datetime(df["quote_date"])

    # Filter to ~30 DTE options (already done in skew calculation)
    # The atm_iv column represents IV for options in 25-45 DTE band

    print(f"ATM IV observations: {len(df):,}")
    print(f"Date range: {df['date'].min()} to {df['date'].max()}")

    # Annual statistics
    annual = df.groupby(df["date"].dt.year)["atm_iv"].agg([
        ("count", "count"),
        ("mean", "mean"),
        ("median", "median"),
        ("min", "min"),
        ("max", "max"),
        ("std", "std")
    ])

    annual.to_csv(OUT / "annual_atm_iv_statistics.csv")
    print("\n=== Annual ATM IV Statistics ===")
    print(annual.round(4))

    # Validation sample (2023)
    main_sample = df[df["date"] < pd.Timestamp("2023-01-01")]
    validation_sample = df[df["date"] >= pd.Timestamp("2023-01-01")]

    mean_iv_main = main_sample["atm_iv"].mean()
    print(f"\nMain sample (2016-2022) mean IV: {mean_iv_main:.2%}")
    print(f"Validation sample (2023) mean IV: {validation_sample['atm_iv'].mean():.2%}")

    # Find peak IV
    peak_idx = df["atm_iv"].idxmax()
    peak = df.loc[peak_idx]

    print(f"\nPeak IV: {peak['atm_iv']:.2%} on {peak['date'].date()}")

    # Create figure
    plt.style.use("seaborn-v0_8-whitegrid")
    fig, ax = plt.subplots(figsize=(14, 6))

    ax.plot(df["date"], df["atm_iv"] * 100,
            color="#17365D", linewidth=1.0, label="30-day ATM IV")

    ax.axhline(mean_iv_main * 100, color="#777777", linestyle="--",
              linewidth=1.2, label="2016–2022 Mean IV")

    ax.axvspan(pd.Timestamp("2023-01-01"), pd.Timestamp("2023-03-31"),
               color="#E5B567", alpha=0.25, label="Validation Sample")

    ax.annotate(f"Peak IV: {peak['atm_iv']:.1%}",
                xy=(peak["date"], peak["atm_iv"] * 100),
                xytext=(15, 15), textcoords="offset points",
                arrowprops=dict(arrowstyle="->"), fontsize=10)

    ax.set_title("AAPL Historical 30-Day ATM Implied Volatility",
                 fontsize=16, fontweight="bold", pad=15)
    ax.set_xlabel("Date", fontsize=12)
    ax.set_ylabel("Annualized Implied Volatility (%)", fontsize=12)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=100))
    ax.legend(loc="upper left", frameon=True)

    fig.tight_layout()
    fig.savefig(FIG / "atm_iv_history.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"\nFigure saved to: {FIG / 'atm_iv_history.png'}")
    print(f"Annual statistics saved to: {OUT / 'annual_atm_iv_statistics.csv'}")


if __name__ == "__main__":
    main()
