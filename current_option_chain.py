"""Save currently listed AAPL option chains as a dated, one-day sample."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf


def main() -> None:
    ticker = yf.Ticker("AAPL")
    expirations = ticker.options
    if not expirations:
        raise SystemExit("No current option expirations returned by Yahoo Finance")
    observed_at = datetime.now(timezone.utc).isoformat()
    frames = []
    for expiration in expirations:
        chain = ticker.option_chain(expiration)
        for option_type, frame in (("call", chain.calls), ("put", chain.puts)):
            if not frame.empty:
                frames.append(frame.assign(quote_retrieved_utc=observed_at, expiration=expiration, option_type=option_type))
    if not frames:
        raise SystemExit("No option quotes returned")
    output = pd.concat(frames, ignore_index=True)
    folder = Path("data/raw")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"aapl_option_chain_{observed_at[:10]}.csv"
    output.to_csv(path, index=False)
    print(f"Saved {len(output)} current option rows across {len(expirations)} expirations to {path}")
    print("This is a retrieval-time snapshot, not historical end-of-day quotes.")


if __name__ == "__main__":
    main()
