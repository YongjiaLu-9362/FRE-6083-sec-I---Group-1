
"""
Albert's - Historical ATM IV Visualization
"""

from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

ROOT = Path(__file__).resolve().parents[1]

OUT = ROOT / "outputs" / "albert"
FIG = ROOT / "figures" / "albert"
DATA = ROOT / "data" / "processed"

FIG.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(
    OUT / "aapl_atm_iv_30d.csv",
    parse_dates=["date"]
).sort_values("date")

# Validate coverage against the stock trading dates
stock = pd.read_parquet(
    DATA / "aapl_market_history.parquet"
)

expected = stock.loc[
    "2016-01-04":"2023-03-31"
].index

actual = pd.DatetimeIndex(df["date"])

print("\n=== Trading Date Coverage ===")
print("Expected trading dates:", len(expected))
print("ATM IV dates:", len(actual))
print("Missing trading dates:", expected.difference(actual))
print("Unexpected dates:", actual.difference(expected))
print("Duplicate dates:", df["date"].duplicated().sum())

print("\n=== Highest ATM IV Observations ===")
print(
    df.nlargest(10, "atm_iv_30d")
    .to_string(index=False)
)

print("\n=== Lowest ATM IV Observations ===")
print(
    df.nsmallest(10, "atm_iv_30d")
    .to_string(index=False)
)

print("\n=== Annual IV Statistics ===")

annual = df.groupby(df["date"].dt.year)[
    "atm_iv_30d"
].agg(["count", "mean", "median", "min", "max", "std"])

print(annual)

annual.to_csv(OUT / "annual_atm_iv_statistics.csv")


# ============================================================
# Figure 1: Historical 30-day ATM IV
# ============================================================

plt.style.use("seaborn-v0_8-whitegrid")

fig, ax = plt.subplots(figsize=(14, 6))

ax.plot(
    df["date"],
    df["atm_iv_30d"],
    color="#17365D",
    linewidth=1.0,
    label="30-day ATM IV"
)

ax.axhline(
    df.loc[df["sample"].eq("main"), "atm_iv_30d"].mean(),
    color="#777777",
    linestyle="--",
    linewidth=1.2,
    label="2016–2022 Mean IV"
)

ax.axvspan(
    pd.Timestamp("2023-01-01"),
    pd.Timestamp("2023-03-31"),
    color="#E5B567",
    alpha=0.25,
    label="Validation Sample"
)

peak = df.loc[df["atm_iv_30d"].idxmax()]

ax.annotate(
    f"Peak IV: {peak['atm_iv_30d']:.1%}",
    xy=(peak["date"], peak["atm_iv_30d"]),
    xytext=(15, 15),
    textcoords="offset points",
    arrowprops=dict(arrowstyle="->"),
    fontsize=10
)

ax.set_title(
    "AAPL Historical 30-Day ATM Implied Volatility",
    fontsize=16,
    fontweight="bold",
    pad=15
)

ax.set_xlabel("Date", fontsize=12)
ax.set_ylabel("Annualized Implied Volatility", fontsize=12)

ax.yaxis.set_major_formatter(
    mtick.PercentFormatter(xmax=1.0)
)

ax.legend(loc="upper left", frameon=True)

fig.tight_layout()

fig.savefig(
    FIG / "aapl_30day_atm_iv_history.png",
    dpi=300,
    bbox_inches="tight"
)

fig.savefig(
    FIG / "aapl_30day_atm_iv_history.pdf",
    bbox_inches="tight"
)

plt.show()

print("\nFigure saved successfully.")
print(FIG)
