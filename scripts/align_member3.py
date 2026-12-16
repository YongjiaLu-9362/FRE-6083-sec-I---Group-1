"""Align Member 1 volatility formulas with Member 2 historical 30-calendar-day IV.
Run from any directory. Stock cache includes warm-up and future-label buffer.
"""
from pathlib import Path
import argparse, json
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-prices', action='store_true')
    args = parser.parse_args()
    raw = ROOT / 'data/raw/joyce'
    out = ROOT / 'data/processed/joyce'
    raw.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    cache = raw / 'aapl_prices_20141201_20230531.csv'
    yf.set_tz_cache_location(str(ROOT / '.cache/yfinance'))
    if args.refresh_prices or not cache.exists():
        p = yf.Ticker('AAPL').history(start='2014-12-01', end='2023-06-01', auto_adjust=False, actions=True)
        if p.empty: raise ValueError('No stock prices returned')
        p.index = p.index.tz_localize(None).normalize()
        p.to_csv(cache, index_label='date')
    p = pd.read_csv(cache, index_col='date', parse_dates=True).sort_index()
    if p.index.duplicated().any(): raise ValueError('Duplicate price dates')
    if p['Adj Close'].isna().any() or not p['Adj Close'].gt(0).all(): raise ValueError('Invalid adjusted prices')
    r = np.log(p['Adj Close']/p['Adj Close'].shift())
    hv = pd.DataFrame({'adjusted_close':p['Adj Close'],'log_return':r})
    for n in (21,63,252): hv[f'hv_{n}'] = r.rolling(n,min_periods=n).std(ddof=1)*np.sqrt(252)
    hv['ewma_vol'] = np.sqrt(252*r.pow(2).ewm(alpha=.06,adjust=False,min_periods=21).mean())
    iv = pd.read_csv(ROOT/'outputs/albert/aapl_atm_iv_30d.csv',parse_dates=['date']).set_index('date').sort_index()
    if iv.index.duplicated().any(): raise ValueError('Duplicate IV dates')
    iv = iv.loc['2016-01-04':'2023-03-31']
    result = iv.join(hv,how='left')
    result['sample'] = np.where(result.index < pd.Timestamp('2023-01-01'),'main','validation')
    needed = ['atm_iv_30d','hv_21','hv_63','hv_252','ewma_vol']
    if result[needed].isna().any().any(): raise ValueError('Missing aligned volatility values')
    result.to_csv(out/'aapl_iv_hv_aligned.csv',index_label='date')
    hv.to_csv(out/'aapl_hv_with_warmup.csv',index_label='date')
    stock_days = p.loc['2016-01-04':'2023-03-31'].index
    missing = stock_days.difference(iv.index)
    pd.DataFrame({'date':missing}).to_csv(out/'stock_dates_without_iv.csv',index=False)
    old = pd.read_csv(ROOT/'data/processed/aapl_historical_volatility.csv',parse_dates=['Date']).set_index('Date')
    overlap = old.index.intersection(hv.index)
    differences = {c:float((old.loc[overlap,c]-hv.loc[overlap,c]).abs().max()) for c in ['hv_21','hv_63','hv_252','ewma_vol']}
    report = {'rows':len(result),'start':str(result.index.min().date()),'end':str(result.index.max().date()),
      'sample_counts':result['sample'].value_counts().to_dict(),'missing_volatility':result[needed].isna().sum().to_dict(),
      'stock_dates_without_iv':[str(x.date()) for x in missing],
      'stock_start':str(p.index.min().date()),'stock_end':str(p.index.max().date()),
      'max_abs_difference_vs_original_member1':differences,
      'conventions':{'annualization':252,'units':'decimal','hv_ddof':1,'ewma_lambda':.94,
      'information_cutoff':'close of date t; HV includes return at t; forecast target must start after t',
      'iv_horizon':'30 calendar days; NOT automatically equivalent to 21 trading days',
      'missing_iv':'No filling or interpolation across missing quote dates',
      'price_basis':'Adjusted Close for returns. Albert stock_price retained in original option quote basis; do not compare levels directly.',
      'scope':'Date alignment only; not an independent validation of the IV solver or a forecast backtest'}}
    (out/'alignment_report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
