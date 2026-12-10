"""Step 5: Implied-volatility surface, smile/skew, and market-regime analysis (ENHANCED).

Uses our computed IV (`iv_calc`, status 'ok') on OTM options only (ITM IV is
unidentifiable/noise). Produces figures under results/figures/:

1. surface_mean_iv.png      - average IV heatmap: log-moneyness x DTE bucket
2. smile_examples.png       - IV smiles for 4 representative dates
3. term_structure.png       - ATM IV vs DTE for the same dates
4. skew_timeseries.png      - daily ATM IV + put-wing skew, VIX overlay
5. regime_smiles.png        - average smile in high- vs low-VIX regimes

ENHANCEMENTS from previous branch:
- Curvature metric: (IV_90 + IV_110) / 2 - IV_100 (measures smile convexity)
- Curvature saved to daily skew series for further analysis

Definitions:
- mny = ln(K/S): negative = put side (K<S), positive = call side (K>S)
- OTM row: call with K>S, put with K<S
- ATM: |mny| <= 0.02 ; wings: 0.08 <= |mny| <= 0.25
- skew = mean IV of OTM puts in put wing minus ATM IV (equity skew > 0)
- curvature = (IV_90 + IV_110) / 2 - IV_100 (positive = convex smile)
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

DTE_EDGES = [0, 30, 60, 90, 180, 365, 2000]
DTE_LABELS = ["0-30", "30-60", "60-90", "90-180", "180-365", "365+"]
MNY_EDGES = np.linspace(-0.60, 0.60, 25)
EXAMPLE_DATES = [pd.Timestamp(d).date() for d in
                 ["2018-02-05", "2020-03-18", "2021-09-20", "2022-06-16"]]


def load_iv() -> pd.DataFrame:
    cols = ["quote_date", "expire_date", "dte", "STRIKE", "UNDERLYING_LAST",
            "option_type", "mid", "iv_calc", "iv_status"]
    df = pd.read_parquet(PROC / "options_iv.parquet", columns=cols)
    df = df[df["iv_status"] == "ok"].copy()
    df["T"] = df["dte"] / 365.0
    df["mny"] = np.log(df["STRIKE"] / df["UNDERLYING_LAST"])
    df["is_call"] = df["option_type"] == "call"
    df["otm"] = np.where(df["is_call"], df["STRIKE"] > df["UNDERLYING_LAST"],
                         df["STRIKE"] < df["UNDERLYING_LAST"])
    df["dte_bucket"] = pd.cut(df["dte"], bins=DTE_EDGES, labels=DTE_LABELS,
                              right=False)
    return df


def fig_surface(df: pd.DataFrame) -> None:
    otm = df[df["otm"] & df["mny"].between(-0.6, 0.6)]
    otm = otm.assign(mny_bin=pd.cut(otm["mny"], bins=MNY_EDGES))
    piv = (otm.groupby(["dte_bucket", "mny_bin"], observed=True)["iv_calc"]
              .mean().unstack())
    piv = piv.reindex(DTE_LABELS)
    fig, ax = plt.subplots(figsize=(10, 5))
    im = ax.imshow(piv.to_numpy(), aspect="auto", origin="lower",
                   extent=[MNY_EDGES[0], MNY_EDGES[-1], 0, len(DTE_LABELS)],
                   cmap="viridis")
    ax.set_yticks(np.arange(len(DTE_LABELS)) + 0.5)
    ax.set_yticklabels(DTE_LABELS)
    ax.set_xlabel("log-moneyness  ln(K/S)   (left = puts, right = calls)")
    ax.set_ylabel("DTE bucket (days)")
    ax.set_title("AAPL average implied-volatility surface (OTM options, 2016-2023)")
    fig.colorbar(im, ax=ax, label="IV")
    fig.tight_layout()
    fig.savefig(FIG / "surface_mean_iv.png", dpi=150)
    plt.close(fig)
    print(f"surface cells: {piv.notna().sum().sum()} / {piv.size}")


def smile_for_date(df: pd.DataFrame, date: str):
    """Return (mny_centers, iv_by_expiry) for OTM options on one date."""
    day = df[(df["quote_date"] == date) & df["otm"]]
    if day.empty:
        return None
    day = day.assign(mny_bin=pd.cut(day["mny"], bins=MNY_EDGES))
    piv = (day.groupby(["expire_date", "mny_bin"], observed=True)["iv_calc"]
              .mean().unstack())
    # keep expiries nearest to ~30/90/180/365 DTE for readability
    dtes = day.groupby("expire_date")["dte"].first().sort_values()
    keep = dtes.index[:8]
    piv = piv.reindex(keep)
    centers = np.array([iv.mid for iv in piv.columns])
    return centers, piv.to_numpy(), dtes.loc[keep].to_numpy()


def fig_smiles(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), sharex=True)
    cmap = plt.cm.viridis
    for ax, date in zip(axes.ravel(), EXAMPLE_DATES):
        res = smile_for_date(df, date)
        if res is None:
            ax.set_title(f"{date}  (no data)")
            continue
        centers, ivs, dtes = res
        for i, row in enumerate(ivs):
            ok = np.isfinite(row)
            ax.plot(centers[ok], row[ok], marker="o", ms=3, lw=1.2,
                    color=cmap(i / max(len(dtes) - 1, 1)),
                    label=f"{dtes[i]:.0f}d")
        ax.axvline(0, color="grey", lw=0.5, ls="--")
        ax.set_title(f"{date}")
        ax.set_ylabel("IV")
        ax.grid(alpha=0.3)
    axes[0, 0].legend(fontsize=7, title="DTE")
    for ax in axes[-1]:
        ax.set_xlabel("log-moneyness  ln(K/S)")
    fig.suptitle("AAPL implied-volatility smiles on selected dates (OTM)")
    fig.tight_layout()
    fig.savefig(FIG / "smile_examples.png", dpi=150)
    plt.close(fig)
    print("wrote smile_examples.png")


def atm_iv_by_expiry(df: pd.DataFrame, date: str):
    day = df[(df["quote_date"] == date) & df["otm"] & (df["mny"].abs() <= 0.02)]
    if day.empty:
        return None
    g = day.groupby("expire_date").agg(iv=("iv_calc", "mean"), dte=("dte", "first"))
    return g.sort_values("dte")


def fig_term_structure(df: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5))
    cmap = plt.cm.tab10
    for i, date in enumerate(EXAMPLE_DATES):
        g = atm_iv_by_expiry(df, date)
        if g is None:
            continue
        g = g[g["dte"] <= 500]
        ax.plot(g["dte"], g["iv"] * 100, marker="o", ms=3, lw=1.4,
                color=cmap(i), label=date)
    ax.set_xlabel("DTE (days)")
    ax.set_ylabel("ATM IV (%)")
    ax.set_title("AAPL ATM implied-volatility term structure")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "term_structure.png", dpi=150)
    plt.close(fig)
    print("wrote term_structure.png")


def daily_skew_series(df: pd.DataFrame) -> pd.DataFrame:
    """Per-date ATM IV, put-wing skew, and curvature for ~30 DTE options."""
    band = df[df["otm"] & df["dte"].between(25, 45)]
    atm = (band[band["mny"].abs() <= 0.02]
           .groupby("quote_date")["iv_calc"].mean().rename("atm_iv"))
    put_wing = (band[(band["mny"] >= -0.25) & (band["mny"] <= -0.08)]
                .groupby("quote_date")["iv_calc"].mean().rename("put_wing_iv"))
    call_wing = (band[(band["mny"] >= 0.08) & (band["mny"] <= 0.25)]
                 .groupby("quote_date")["iv_calc"].mean().rename("call_wing_iv"))

    # Curvature: (IV_90 + IV_110) / 2 - IV_100
    iv_90 = (band[(band["mny"] >= -0.12) & (band["mny"] <= -0.08)]
             .groupby("quote_date")["iv_calc"].mean().rename("iv_90"))
    iv_100 = (band[band["mny"].abs() <= 0.02]
              .groupby("quote_date")["iv_calc"].mean().rename("iv_100"))
    iv_110 = (band[(band["mny"] >= 0.08) & (band["mny"] <= 0.12)]
              .groupby("quote_date")["iv_calc"].mean().rename("iv_110"))

    out = pd.concat([atm, put_wing, call_wing, iv_90, iv_100, iv_110], axis=1).dropna()
    out["skew_put"] = out["put_wing_iv"] - out["atm_iv"]
    out["skew_call"] = out["call_wing_iv"] - out["atm_iv"]
    out["curvature"] = (out["iv_90"] + out["iv_110"]) / 2 - out["iv_100"]
    return out.reset_index()


def load_vix() -> pd.Series:
    vix = pd.read_parquet(PROC / "vix_daily.parquet")
    close = vix[("Close", "^VIX")]
    dates = pd.to_datetime(vix.index).date
    return pd.Series(close.to_numpy(), index=dates, name="vix")


def fig_skew_timeseries(skew: pd.DataFrame, vix: pd.Series) -> None:
    s = skew.copy()
    s["vix"] = s["quote_date"].map(vix)
    s = s.dropna(subset=["vix"])
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1]})
    ax1.plot(pd.to_datetime(s["quote_date"]), s["atm_iv"] * 100, lw=0.8,
             label="ATM IV (~30d)", color="tab:blue")
    ax1.plot(pd.to_datetime(s["quote_date"]), s["vix"], lw=0.8,
             label="VIX", color="tab:red", alpha=0.8)
    ax1.set_ylabel("Volatility (%)")
    ax1.legend(loc="upper left", fontsize=8)
    ax1.grid(alpha=0.3)
    ax1.set_title("AAPL ATM IV vs VIX, and volatility skew/curvature over time")
    ax2.plot(pd.to_datetime(s["quote_date"]), s["skew_put"] * 100, lw=0.8,
             label="put-wing skew (IV_put_wing - ATM)", color="tab:green")
    ax2.plot(pd.to_datetime(s["quote_date"]), s["skew_call"] * 100, lw=0.8,
             label="call-wing skew", color="tab:orange")
    ax2.plot(pd.to_datetime(s["quote_date"]), s["curvature"] * 100, lw=0.8,
             label="curvature ((IV_90+IV_110)/2 - IV_100)", color="tab:purple", linestyle="--")
    ax2.axhline(0, color="grey", lw=0.5)
    ax2.set_ylabel("Skew/Curvature (vol pts)")
    ax2.legend(loc="upper left", fontsize=8)
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "skew_timeseries.png", dpi=150)
    plt.close(fig)
    print("wrote skew_timeseries.png")


def fig_regime_smiles(df: pd.DataFrame, vix: pd.Series) -> None:
    band = df[df["otm"] & df["dte"].between(25, 45) & df["mny"].between(-0.3, 0.3)]
    band = band.assign(mny_bin=pd.cut(band["mny"], bins=MNY_EDGES))
    band["vix"] = band["quote_date"].map(vix)
    band = band.dropna(subset=["vix"])
    hi_thr, lo_thr = band["vix"].quantile(0.75), band["vix"].quantile(0.25)

    fig, ax = plt.subplots(figsize=(9, 5))
    for regime, sub in [(f"high VIX (>= {hi_thr:.0f})", band[band["vix"] >= hi_thr]),
                        (f"low VIX (<= {lo_thr:.0f})", band[band["vix"] <= lo_thr])]:
        piv = (sub.groupby("mny_bin", observed=True)["iv_calc"].mean())
        centers = np.array([iv.mid for iv in piv.index])
        ax.plot(centers, piv.to_numpy() * 100, marker="o", ms=4, lw=1.6,
                label=f"{regime}  n={len(sub):,}")
    ax.axvline(0, color="grey", lw=0.5, ls="--")
    ax.set_xlabel("log-moneyness  ln(K/S)")
    ax.set_ylabel("IV (%)")
    ax.set_title("AAPL volatility smile by VIX regime (~30 DTE OTM options)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "regime_smiles.png", dpi=150)
    plt.close(fig)
    print(f"wrote regime_smiles.png  (VIX q25={lo_thr:.1f}, q75={hi_thr:.1f})")


def main() -> None:
    df = load_iv()
    print(f"IV-ok rows: {len(df):,} | OTM rows: {int(df['otm'].sum()):,}")
    print(f"date range: {df['quote_date'].min()} -> {df['quote_date'].max()}")

    fig_surface(df)
    fig_smiles(df)
    fig_term_structure(df)

    skew = daily_skew_series(df)
    skew.to_parquet(PROC / "iv_skew_daily.parquet", index=False)
    print(f"daily skew series: {len(skew):,} dates")
    print(f"  Curvature stats: mean={skew['curvature'].mean()*100:.2f} vol pts, "
          f"median={skew['curvature'].median()*100:.2f} vol pts")

    vix = load_vix()
    fig_skew_timeseries(skew, vix)
    fig_regime_smiles(df, vix)

    print("ALL FIGURES WRITTEN to results/figures/")


if __name__ == "__main__":
    main()
