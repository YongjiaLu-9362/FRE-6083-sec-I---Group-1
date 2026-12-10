"""Step 8: Forecast-accuracy challenge.

Does implied volatility forecast future realized volatility better than
historical volatility?

Predictors of fwd_rv_21d (next-21-trading-day realized vol):
- iv_atm      : ~30d ATM implied vol (our BS inversion)
- rv_10d/20d/60d : trailing rolling realized vol
- ewma_vol    : EWMA (lambda=0.94)

Metrics: RMSE, MAE, correlation with outcome.
Significance: Diebold-Mariano test on squared-error loss differentials with
Newey-West (Bartlett) variance, lag = horizon-1 = 20 to handle overlap.

Outputs:
- results/forecast_comparison.csv
- results/figures/forecast_comparison.png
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
OUT = ROOT / "results" / "forecast_comparison.csv"
HORIZON = 21
DM_LAG = HORIZON - 1


def build_panel() -> pd.DataFrame:
    iv = pd.read_parquet(PROC / "iv_skew_daily.parquet").rename(
        columns={"quote_date": "date", "atm_iv": "iv_atm"})
    vol = pd.read_parquet(PROC / "vol_daily.parquet")
    df = iv.merge(vol, on="date", how="inner")
    df = df.dropna(subset=["iv_atm", "fwd_rv_21d"]).sort_values("date")
    return df.reset_index(drop=True)


def dm_test(e1: np.ndarray, e2: np.ndarray, lag: int = DM_LAG) -> tuple[float, float]:
    """Diebold-Mariano on squared errors. Returns (stat, p_value_two_sided)."""
    d = e1**2 - e2**2  # loss differential; negative => model1 better
    n = len(d)
    dm_bar = d.mean()
    # Newey-West variance of the mean
    gamma0 = np.mean((d - dm_bar) ** 2)
    var = gamma0
    for l in range(1, lag + 1):
        w = 1 - l / (lag + 1)
        cov = np.mean((d[l:] - dm_bar) * (d[:-l] - dm_bar))
        var += 2 * w * cov
    se = np.sqrt(var / n)
    stat = dm_bar / se if se > 0 else np.nan
    # normal approx p-value
    from scipy.stats import norm as _norm
    p = 2 * (1 - _norm.cdf(abs(stat))) if np.isfinite(stat) else np.nan
    return float(stat), float(p)


def main() -> None:
    df = build_panel()
    y = df["fwd_rv_21d"].to_numpy()
    predictors = {
        "IV (ATM ~30d)": df["iv_atm"].to_numpy(),
        "RV 10d": df["rv_10d"].to_numpy(),
        "RV 20d": df["rv_20d"].to_numpy(),
        "RV 60d": df["rv_60d"].to_numpy(),
        "EWMA (0.94)": df["ewma_vol"].to_numpy(),
    }

    rows = []
    errors = {}
    for name, pred in predictors.items():
        mask = np.isfinite(pred) & np.isfinite(y)
        p, yy = pred[mask], y[mask]
        err = p - yy
        errors[name] = (err[mask], mask)
        rows.append({
            "predictor": name,
            "n": int(mask.sum()),
            "rmse": round(float(np.sqrt(np.mean(err**2))), 4),
            "mae": round(float(np.mean(np.abs(err))), 4),
            "corr": round(float(np.corrcoef(p, yy)[0, 1]), 4),
            "mean_bias": round(float(np.mean(err)), 4),
        })
    res = pd.DataFrame(rows)
    res.to_csv(OUT, index=False)
    print(res.to_string(index=False))

    # DM tests: IV vs each HV predictor (on common mask)
    iv_err_full = df["iv_atm"].to_numpy() - y
    dm_rows = []
    for name in ["RV 10d", "RV 20d", "RV 60d", "EWMA (0.94)"]:
        pred = predictors[name]
        mask = np.isfinite(pred) & np.isfinite(y) & np.isfinite(iv_err_full)
        e_hv = pred[mask] - y[mask]
        e_iv = iv_err_full[mask]
        stat, p = dm_test(e_iv, e_hv)
        dm_rows.append({"vs": name, "DM_stat": round(stat, 3), "p_value": round(p, 4)})
        print(f"DM IV vs {name}: stat={stat:.3f} p={p:.4f}")
    pd.DataFrame(dm_rows).to_csv(ROOT / "results" / "dm_tests.csv", index=False)

    # figure: RMSE/MAE bars + forecast vs actual for IV
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    x = np.arange(len(res))
    axes[0].bar(x - 0.2, res["rmse"], 0.4, label="RMSE", color="tab:blue")
    axes[0].bar(x + 0.2, res["mae"], 0.4, label="MAE", color="tab:orange")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(res["predictor"], rotation=20, ha="right", fontsize=8)
    axes[0].set_ylabel("Error (vol)")
    axes[0].set_title("Forecast error: predictors of next-21d realized vol")
    axes[0].legend()
    axes[0].grid(alpha=0.3, axis="y")

    ax = axes[1]
    t = pd.to_datetime(df["date"])
    ax.plot(t, y * 100, lw=0.8, label="Forward 21d RV (actual)", color="black")
    ax.plot(t, df["iv_atm"] * 100, lw=0.8, label="IV forecast", color="tab:blue")
    ax.plot(t, df["rv_20d"] * 100, lw=0.8, ls="--", label="RV20 forecast",
            color="tab:red")
    ax.set_ylabel("Volatility (%)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    ax.set_title("IV vs HV forecasts vs realized vol")
    fig.tight_layout()
    fig.savefig(FIG / "forecast_comparison.png", dpi=150)
    plt.close(fig)
    print("wrote forecast_comparison.png")


if __name__ == "__main__":
    main()
