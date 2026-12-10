"""Step 7: Volatility trading strategy backtest.

Strategy (documented, conservative):
- Signal (daily, on option quote dates): ATM IV (~30d, OTM options) exceeds
  trailing 20d realized vol by a margin -> sell a strangle.
- Instrument: SHORT 1x OTM call + 1x OTM put, strikes = nearest to spot with
  DTE in [25, 45].
- Entry fills at BID (we sell), exit fills at ASK (we buy back) -> realistic
  transaction costs via quoted spreads.
- Holding period: fixed 21 trading days (matches the forward-RV horizon),
  one position at a time.
- Exit matching: same (expire_date, strike, option_type); if the contract is
  not quoted on the exit date, search forward up to 5 signal-days; if still
  missing, value both legs at intrinsic on the last signal date.
- Returns: trade P&L / entry underlying price, booked on the exit date;
  Sharpe = mean(daily ret)/std * sqrt(252) over ALL signal days (idle = 0).

Runs a margin sensitivity grid vs rv_20d and writes:
- results/figures/equity_curve.png
- results/backtest_summary.csv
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

HOLD_DAYS = 21
DTE_MIN, DTE_MAX = 25, 45
EXIT_SEARCH = 5
MARGINS = [0.0, 0.02, 0.03, 0.05]
R, Q, TPY = 0.02, 0.006, 365.0
# AAPL 4:1 split on 2020-08-31. The options dataset lists strikes/underlying
# in then-current (unadjusted) terms, so contracts spanning the split must be
# matched at strike/4 and P&L converted to post-split units.
SPLIT_DATE = pd.Timestamp("2020-08-31").date()
SPLIT_FACTOR = 4.0


def load_quotes() -> pd.DataFrame:
    cols = ["quote_date", "expire_date", "dte", "STRIKE", "UNDERLYING_LAST",
            "option_type", "bid", "ask"]
    df = pd.read_parquet(PROC / "options_iv.parquet", columns=cols)
    # options_iv only contains usable rows (positive uncrossed bid/ask)
    return df[(df["bid"] > 0) & (df["ask"] > df["bid"])].copy()


def build_signal() -> pd.DataFrame:
    iv = pd.read_parquet(PROC / "iv_skew_daily.parquet").rename(
        columns={"quote_date": "date", "atm_iv": "iv_atm"})
    vol = pd.read_parquet(PROC / "vol_daily.parquet")[["date", "rv_20d", "ewma_vol"]]
    df = iv.merge(vol, on="date", how="inner").dropna(subset=["iv_atm", "rv_20d"])
    return df.sort_values("date").reset_index(drop=True)


def intrinsic(S, K, T, is_call):
    df_r, df_q = np.exp(-R * T), np.exp(-Q * T)
    if is_call:
        return max(S * df_q - K * df_r, 0.0)
    return max(K * df_r - S * df_q, 0.0)


def build_lookups(quotes: pd.DataFrame):
    """qmap: (date, expire, strike, otype) -> (bid, ask)
    by_date: date -> groupby object is heavy; return dict of DataFrames."""
    qmap = {}
    for row in quotes.itertuples(index=False):
        qmap[(row.quote_date, row.expire_date, round(row.STRIKE, 4),
              row.option_type)] = (float(row.bid), float(row.ask))
    by_date = {d: g for d, g in quotes.groupby("quote_date")}
    return qmap, by_date


def exit_value(qmap, by_date, dates, start_j, legs, last_date, entry_date):
    """Buy back legs at ASK on first date >= dates[start_j] with quotes.
    Falls back to intrinsic when a leg is unquoted. Strikes are converted to
    the exit era's terms across the 2020-08-31 split. Returns (debit, exit_date)."""
    n = len(dates)

    def era_strike(k_, xd):
        # pre-split entry, post-split exit -> dataset lists strike/4
        if entry_date < SPLIT_DATE <= xd:
            return k_ / SPLIT_FACTOR
        return k_

    def spot_on(dt):
        g = by_date.get(dt)
        if g is None:
            return np.nan
        return float(g["UNDERLYING_LAST"].iloc[0])

    def price_on(xd):
        Sx = spot_on(xd)
        tot = 0.0
        for exp, k_, ot in legs:
            ek = era_strike(k_, xd)
            if xd > exp:
                # contract already expired: payoff = intrinsic at expiry spot,
                # strike in expiry-era terms
                ek_exp = (k_ / SPLIT_FACTOR
                          if entry_date < SPLIT_DATE <= exp else k_)
                S_exp = spot_on(exp)
                if not np.isfinite(S_exp):
                    S_exp = Sx
                tot += (intrinsic(S_exp, ek_exp, 0.0, ot == "call")
                        if np.isfinite(S_exp) else 0.0)
                continue
            q = qmap.get((xd, exp, round(ek, 4), ot))
            if q is not None:
                tot += q[1]  # buy back at ASK
            elif np.isfinite(Sx):
                dte_rem = max((pd.Timestamp(exp) - pd.Timestamp(xd)).days, 0)
                tot += intrinsic(Sx, ek, dte_rem / TPY, ot == "call")
            else:
                return None
        return tot

    for k in range(start_j, min(start_j + EXIT_SEARCH + 1, n)):
        xd = dates[k]
        tot = price_on(xd)
        if tot is not None:
            return tot, xd
    # ultimate fallback: last date
    tot = price_on(last_date)
    return (tot if tot is not None else 0.0), last_date


def run_backtest(signal: pd.DataFrame, qmap, by_date, margin: float):
    dates = signal["date"].tolist()
    spr = (signal["iv_atm"] - signal["rv_20d"]).to_numpy()
    n = len(dates)
    trades = []
    i = 0
    while i < n:
        if spr[i] <= margin:
            i += 1
            continue
        d = dates[i]
        day = by_date.get(d)
        if day is None:
            i += 1
            continue
        band = day[day["dte"].between(DTE_MIN, DTE_MAX)]
        if band.empty:
            i += 1
            continue
        S = float(band["UNDERLYING_LAST"].iloc[0])
        # trade the expiry closest to 30 DTE, then nearest OTM strikes
        exp_dtes = band.groupby("expire_date")["dte"].first()
        target_exp = exp_dtes.index[(exp_dtes - 30).abs().argmin()]
        leg_band = band[band["expire_date"] == target_exp]
        calls = leg_band[(leg_band["option_type"] == "call") & (leg_band["STRIKE"] >= S)]
        puts = leg_band[(leg_band["option_type"] == "put") & (leg_band["STRIKE"] <= S)]
        if calls.empty or puts.empty:
            i += 1
            continue
        c = calls.loc[calls["STRIKE"].idxmin()]
        p = puts.loc[puts["STRIKE"].idxmax()]

        credit = float(c["bid"]) + float(p["bid"])
        legs = [(c["expire_date"], float(c["STRIKE"]), "call"),
                (p["expire_date"], float(p["STRIKE"]), "put")]

        j = min(i + HOLD_DAYS, n - 1)
        debit, exit_date = exit_value(qmap, by_date, dates, j, legs, dates[-1], d)
        # convert entry credit to exit-era units across the split
        if d < SPLIT_DATE <= exit_date:
            credit_adj = credit / SPLIT_FACTOR
            S_adj = S / SPLIT_FACTOR
        else:
            credit_adj, S_adj = credit, S
        pnl = credit_adj - debit
        # P&L is really known at the earlier of exit quote date / expiry
        book_date = min(exit_date, c["expire_date"])
        trades.append({
            "entry_date": d, "exit_date": exit_date, "book_date": book_date,
            "call_strike": c["STRIKE"], "put_strike": p["STRIKE"],
            "credit": credit, "debit": debit, "pnl": pnl,
            "ret": pnl / S_adj, "S_entry": S,
        })
        i = j + 1  # one position at a time

    daily = pd.Series(0.0, index=dates)
    for t in trades:
        if t["book_date"] in daily.index:
            daily.loc[t["book_date"]] += t["ret"]
        else:
            daily.loc[t["exit_date"]] += t["ret"]
    eq = (1 + daily).cumprod()
    return trades, daily, eq


def metrics(daily: pd.Series, eq: pd.Series, trades: list, n_days: int) -> dict:
    r = daily.to_numpy()
    sharpe = (r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else np.nan
    peak = eq.cummax()
    maxdd = float(((eq - peak) / peak).min())
    time_in_market = min(len(trades) * HOLD_DAYS, n_days) / n_days
    return {
        "n_trades": len(trades),
        "win_rate": round(float(np.mean([t["pnl"] > 0 for t in trades])), 4) if trades else np.nan,
        "avg_trade_ret_pct": round(100 * float(np.mean([t["ret"] for t in trades])), 3) if trades else np.nan,
        "total_return_pct": round(100 * float(eq.iloc[-1] - 1), 2),
        "sharpe": round(float(sharpe), 3),
        "max_drawdown_pct": round(100 * maxdd, 2),
        "time_in_market_pct": round(100 * time_in_market, 1),
    }


def main() -> None:
    quotes = load_quotes()
    signal = build_signal()
    qmap, by_date = build_lookups(quotes)
    print(f"quotes: {len(quotes):,} | signal days: {len(signal):,} | contracts: {len(qmap):,}")

    rows = []
    results = {}
    for m in MARGINS:
        trades, daily, eq = run_backtest(signal, qmap, by_date, m)
        met = metrics(daily, eq, trades, len(signal))
        met["margin"] = m
        rows.append(met)
        results[m] = (trades, daily, eq)
        print(f"margin={m}: {met}")

    summ = pd.DataFrame(rows).set_index("margin")
    summ.to_csv(ROOT / "results" / "backtest_summary.csv")

    mid_m = MARGINS[len(MARGINS) // 2]
    _, daily, eq = results[mid_m]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot([str(d) for d in eq.index], eq.to_numpy(), lw=1.2)
    ax.set_title(f"Short-strangle backtest equity curve (margin={mid_m}, "
                 f"hold={HOLD_DAYS}d, bid/ask fills)")
    ax.set_ylabel("Cumulative return (1 = start)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "equity_curve.png", dpi=150)
    plt.close(fig)
    print("wrote equity_curve.png")


if __name__ == "__main__":
    main()
