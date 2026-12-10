"""Download AAPL daily history and all currently available option expirations.
Run from the project root: python scripts/download_aapl.py --help
Yahoo auto_adjust=False prices may already reflect stock splits; not as-traded raw prices.
"""
from pathlib import Path
from datetime import datetime, timezone
import json
import argparse
import sys
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--start', default='2016-12-09')
parser.add_argument('--end', default=None, help='Exclusive stock-history end date; omitted means latest available.')
args = parser.parse_args()
OUT = ROOT / 'data' / 'snapshots' / datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%S%fZ')
OUT.mkdir(parents=True, exist_ok=False)
yf.set_tz_cache_location(str(ROOT / '.cache' / 'yfinance'))
report = {'symbol': 'AAPL', 'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
          'yfinance_version': yf.__version__, 'errors': []}
ticker = yf.Ticker('AAPL')

def save(frame, name, index=False):
    frame.to_csv(OUT / (name + '.csv'), index=index)
    frame.to_parquet(OUT / (name + '.parquet'), index=index)

try:
    prices = ticker.history(start=args.start, end=args.end,
                            auto_adjust=False, actions=True, raise_errors=True)
    if prices.empty:
        raise ValueError('Empty price history')
    save(prices, 'aapl_daily_unadjusted', True)
    adjusted = prices.copy()
    factor = prices['Adj Close'] / prices['Close']
    for col in ['Open', 'High', 'Low', 'Close']:
        adjusted[col] = prices[col] * factor
    save(adjusted, 'aapl_daily_adjusted', True)
    report['prices'] = {'rows': len(prices), 'first_date': str(prices.index.min()),
        'last_date': str(prices.index.max()), 'duplicate_dates': int(prices.index.duplicated().sum()),
        'missing_ohlcv': prices[['Open','High','Low','Close','Volume']].isna().sum().to_dict(),
        'dividend_events': int(prices['Dividends'].ne(0).sum()),
        'split_events': int(prices['Stock Splits'].ne(0).sum()),
        'note': 'auto_adjust=False retains Yahoo split-adjusted prices and Adj Close; adjusted OHLC uses Adj Close/Close.'}
except Exception as exc:
    report['errors'].append({'stage':'prices', 'error':str(exc)})

try:
    expirations = ticker.options
    if not expirations:
        raise ValueError('No option expirations returned')
    pd.DataFrame({'expiration': expirations}).to_csv(OUT / 'aapl_option_expirations.csv', index=False)
    frames = []
    for expiry in expirations:
        try:
            chain = ticker.option_chain(expiry)
            for kind, frame in [('call', chain.calls), ('put', chain.puts)]:
                frame = frame.copy()
                frame['option_type'] = kind
                frame['expiration'] = expiry
                frame['retrieved_at_utc'] = datetime.now(timezone.utc).isoformat()
                frames.append(frame)
        except Exception as exc:
            report['errors'].append({'stage': 'options', 'expiration': expiry, 'error': str(exc)})
    options = pd.concat(frames, ignore_index=True)
    if options.empty:
        raise ValueError('Empty option chains')
    save(options, 'aapl_current_options')
    report['options'] = {'rows': len(options), 'available_expirations': len(expirations),
        'downloaded_expirations': int(options.expiration.nunique()),
        'first_expiration': options.expiration.min(), 'last_expiration': options.expiration.max(),
        'calls': int(options.option_type.eq('call').sum()), 'puts': int(options.option_type.eq('put').sum()),
        'duplicate_contracts': int(options.contractSymbol.duplicated().sum()),
        'missing_bid_ask': options[['bid','ask']].isna().sum().to_dict(),
        'zero_bid': int(options.bid.eq(0).sum()),
        'positive_uncrossed_quotes': int(((options.bid > 0) & (options.ask >= options.bid)).sum()),
        'latest_last_trade': str(options.lastTradeDate.max()),
        'note': 'Snapshot returned by Yahoo, not historical option chains; vendor IV is not independently calculated.'}
except Exception as exc:
    report['errors'].append({'stage':'options', 'error':str(exc)})

(OUT / 'download_report.json').write_text(json.dumps(report, indent=2, default=str))
print(json.dumps(report, indent=2, default=str))
print(f'Saved snapshot: {OUT}')
sys.exit(1 if report['errors'] else 0)
