"""Step 6: Compare implied volatility with historical and realized volatility.

Joins the daily ATM IV series (~30 DTE OTM options, from Step 5) with the
daily vol series (rolling 10/20/60d RV, EWMA, forward 21d RV label) on date.

Outputs:
- results/figures/iv_vs_vol_timeseries.png  - IV, HV measures, forward RV, spread
- results/figures/iv_vs_rv_scatter.png      - IV vs forward RV and RV20 vs forward RV
- results/iv_vs_rv_stats.csv                - summary statistics
- prints correlation / spread stats for the log
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "results" / "iv_vs_rv_stats.csv"


def build_panel() -> pd.DataFrame:
    iv = pd.read_parquet(PROC / "iv_skew_daily.parquet")
    iv = iv.rename(columns={"quote_date": "date", "atm_iv": "iv_atm"})
    vol = pd.read_parquet(PROC / "vol_daily.parquet")
    df = iv.merge(vol, on="date", how="inner")
    df = df.dropna(subset=["iv_atm", "fwd_rv_21d"]).copy()
    # spreads in vol points (e.g. 0.05 = 5 vol pts)
    df["spread_iv_fwd"] = df["iv_atm"] - df["fwd_rv_21d"]
    df["spread_iv_rv20"] = df["iv_atm"] - df["rv_20d"]
    df["spread_iv_ewma"] = df["iv_atm"] - df["ewma_vol"]
    return df.sort_values("date").reset_index(drop=True)


def fig_timeseries(df: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1]})
    x = pd.to_datetime(df["date"])
    ax1.plot(x, df["iv_atm"] * 100, lw=0.9, label="ATM IV (~30d, computed)",
             color="tab:blue")
    ax1.plot(x, df["rv_20d"] * 100, lw=0.8, label="HV 20d rolling", color="tab:green")
    ax1.plot(x, df["ewma_vol"] * 100, lw=0.8, label="HV EWMA (λ=0.94)",
             color="tab:orange")
    ax1.plot(x, df["fwd_rv_21d"] * 100, lw=0.8, ls="--",
             label="Forward 21d realized vol", color="tab:red")
    ax1.set_ylabel("Volatility (%)")
    ax1.legend(loc="upper left", fontsize=8, ncol=2)
    ax1.grid(alpha=0.3)
    ax1.set_title("AAPL implied vs historical vs realized volatility (2016-2023)")

    ax2.plot(x, df["spread_iv_fwd"] * 100, lw=0.8, color="tab:purple",
             label="IV - forward RV")
    ax2.axhline(0, color="grey", lw=0.5)
    ax2.fill_between(x, 0, df["spread_iv_fwd"] * 100, where=df["spread_iv_fwd"] > 0,
                     color="tab:purple", alpha=0.15)
    ax2.set_ylabel("IV - fwd RV (vol pts)")
    ax2.legend(loc="upper left", fontsize=8)
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "iv_vs_vol_timeseries.png", dpi=150)
    plt.close(fig)
    print("wrote iv_vs_vol_timeseries.png")


def fig_scatter(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    lim = [0, max(df["iv_atm"].max(), df["fwd_rv_21d"].max()) * 1.05]
    for ax, (ycol, ylab) in zip(axes, [("fwd_rv_21d", "forward 21d RV"),
                                       ("rv_20d", "20d rolling RV")]):
        ax.scatter(df["iv_atm"] * 100, df[ycol] * 100, s=4, alpha=0.3,
                   color="tab:blue")
        ax.plot(lim, lim, "r--", lw=1)
        c = df["iv_atm"].corr(df[ycol])
        ax.set_xlabel("ATM IV (%)")
        ax.set_ylabel(ylab + " (%)")
        ax.set_title(f"corr = {c:.3f}")
        ax.grid(alpha=0.3)
    fig.suptitle("Implied volatility vs realized/historical volatility")
    fig.tight_layout()
    fig.savefig(FIG / "iv_vs_rv_scatter.png", dpi=150)
    plt.close(fig)
    print("wrote iv_vs_rv_scatter.png")


def main() -> None:
    df = build_panel()
    print(f"panel rows: {len(df):,}  {df['date'].min()} -> {df['date'].max()}")

    stats = {
        "n_days": int(len(df)),
        "mean_iv_atm": round(float(df["iv_atm"].mean()), 4),
        "mean_rv20d": round(float(df["rv_20d"].mean()), 4),
        "mean_ewma": round(float(df["ewma_vol"].mean()), 4),
        "mean_fwd_rv21d": round(float(df["fwd_rv_21d"].mean()), 4),
        "mean_spread_iv_fwd": round(float(df["spread_iv_fwd"].mean()), 4),
        "median_spread_iv_fwd": round(float(df["spread_iv_fwd"].median()), 4),
        "std_spread_iv_fwd": round(float(df["spread_iv_fwd"].std()), 4),
        "pct_days_iv_gt_fwd": round(float((df["spread_iv_fwd"] > 0).mean()), 4),
        "corr_iv_fwd": round(float(df["iv_atm"].corr(df["fwd_rv_21d"])), 4),
        "corr_iv_rv20": round(float(df["iv_atm"].corr(df["rv_20d"])), 4),
        "corr_iv_ewma": round(float(df["iv_atm"].corr(df["ewma_vol"])), 4),
        "corr_rv20_fwd": round(float(df["rv_20d"].corr(df["fwd_rv_21d"])), 4),
        "corr_ewma_fwd": round(float(df["ewma_vol"].corr(df["fwd_rv_21d"])), 4),
    }
    pd.DataFrame([stats]).T.to_csv(OUT)
    print(stats)

    fig_timeseries(df)
    fig_scatter(df)


if __name__ == "__main__":
    main()
