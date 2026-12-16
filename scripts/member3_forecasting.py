"""Member 3: horizon-matched realized volatility and leakage-aware forecast evaluation."""
from pathlib import Path
import os,json
ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'.cache/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

OUT=ROOT/'outputs/joyce'; FIG=ROOT/'figures/joyce'
FEATURES=['hv_21','hv_63','hv_252','ewma_vol','atm_iv_30d']
MODELS={'Calibrated HV21':['hv_21'],'Calibrated EWMA':['ewma_vol'],'Calibrated IV':['atm_iv_30d'],'Combined':['hv_21','ewma_vol','atm_iv_30d']}

def targets(prices,dates):
    """Calendar horizon (t,t+30d]; weekend endpoint uses preceding close.
    Primary RV=sqrt(252*mean(r^2)); demeaned std and 21-session RV retained for sensitivity.
    """
    r=prices.log_return
    rows=[]
    for t in dates:
        end=t+pd.Timedelta(days=30)
        f=r.loc[(r.index>t)&(r.index<=end)]
        if end>r.index.max() or len(f)<10 or f.isna().any(): raise ValueError(f'Incomplete target {t}')
        f21=r.loc[r.index>t].iloc[:21]
        rows.append({'date':t,'target_horizon_end':end,'target_last_return_date':f.index[-1],
          'target_first_return_date':f.index[0],'target_n_returns':len(f),
          'rv_30d':np.sqrt(252*np.mean(f.to_numpy()**2)),
          'rv_30d_demeaned':f.std(ddof=1)*np.sqrt(252),
          'rv_21td':np.sqrt(252*np.mean(f21.to_numpy()**2))})
    return pd.DataFrame(rows).set_index('date')

def score(d,cols,target,period):
    rows=[]
    for c in cols:
        x=d[[c,target]].dropna();e=x[c]-x[target]
        rows.append({'period':period,'target':target,'forecast':c,'n':len(x),'MAE':e.abs().mean(),
         'RMSE':np.sqrt(np.mean(e**2)),'bias':e.mean(),'correlation':x[c].corr(x[target])})
    return rows

def main():
    OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(ROOT/'data/processed/joyce/aapl_iv_hv_aligned.csv',parse_dates=['date']).set_index('date')
    p=pd.read_csv(ROOT/'data/processed/joyce/aapl_hv_with_warmup.csv',parse_dates=['date']).set_index('date')
    d=d.join(targets(p,d.index));d['iv_minus_future_rv']=d.atm_iv_30d-d.rv_30d
    assert d.index.is_unique and (d.target_first_return_date>d.index).all()
    assert (d.target_last_return_date<=d.target_horizon_end).all()
    metrics=[]
    periods={'training_2016_2019':d.loc[:'2019-12-31'],'test_2020_2022':d.loc['2020-01-01':'2022-12-31'],'validation_2023Q1':d.loc['2023-01-01':]}
    for name,sub in periods.items():
        for target in ['rv_30d','rv_30d_demeaned','rv_21td']:metrics+=score(sub,FEATURES,target,name)
    # Annual expanding training. Only labels completed STRICTLY before each refit date enter training.
    preds=[];fits=[];coef=[]
    for year in range(2020,2024):
        cutoff=pd.Timestamp(year,1,1)
        tr=d.loc[d.target_horizon_end<cutoff];te=d.loc[(d.index>=cutoff)&(d.index<pd.Timestamp(year+1,1,1))]
        for model,cols in MODELS.items():
            fit=sm.OLS(tr.rv_30d,sm.add_constant(tr[cols],has_constant='add')).fit(cov_type='HAC',cov_kwds={'maxlags':22})
            pred=fit.predict(sm.add_constant(te[cols],has_constant='add')).clip(lower=0)
            preds.extend({'date':t,'model':model,'forecast':v} for t,v in pred.items())
            fits.append({'year':year,'model':model,'training_n':len(tr),'training_last_date':str(tr.index.max().date()),'latest_training_label_end':str(tr.target_horizon_end.max().date()),'test_n':len(te),'r_squared_training':fit.rsquared})
            ci=fit.conf_int()
            for term in fit.params.index:coef.append({'year':year,'model':model,'term':term,'coefficient':fit.params[term],'hac_se':fit.bse[term],'hac_pvalue':fit.pvalues[term],'ci_low':ci.loc[term,0],'ci_high':ci.loc[term,1]})
    forecasts=pd.DataFrame(preds).pivot(index='date',columns='model',values='forecast');d=d.join(forecasts)
    d['iv_minus_predicted_rv']=d.atm_iv_30d-d['Combined']
    for name in ['test_2020_2022','validation_2023Q1']:
        sub=d.loc['2020':'2022'] if name.startswith('test') else d.loc['2023':]
        metrics+=score(sub,list(MODELS),'rv_30d',name)
    # Descriptive full-main-sample forecasting regressions; HAC addresses overlapping target errors approximately.
    for model,cols in MODELS.items():
        tr=d.loc[:'2022-12-31'];fit=sm.OLS(tr.rv_30d,sm.add_constant(tr[cols],has_constant='add')).fit(cov_type='HAC',cov_kwds={'maxlags':22})
        ci=fit.conf_int()
        for term in fit.params.index:coef.append({'year':'descriptive_2016_2022','model':model,'term':term,'coefficient':fit.params[term],'hac_se':fit.bse[term],'hac_pvalue':fit.pvalues[term],'ci_low':ci.loc[term,0],'ci_high':ci.loc[term,1]})
    # Loss difference IV minus HV21. Negative values favor IV. HAC is approximate with irregular IV dates.
    tests=[]
    for period,sub in [('test_2020_2022',d.loc['2020':'2022']),('validation_2023Q1',d.loc['2023':])]:
        loss=(sub.atm_iv_30d-sub.rv_30d)**2-(sub.hv_21-sub.rv_30d)**2
        f=sm.OLS(loss,np.ones((len(loss),1))).fit(cov_type='HAC',cov_kwds={'maxlags':22})
        tests.append({'period':period,'comparison':'raw IV MSE minus raw HV21 MSE','mean_loss_difference':f.params.iloc[0],'hac_pvalue':f.pvalues.iloc[0],'n':len(sub)})
    m=pd.DataFrame(metrics);m.to_csv(OUT/'forecast_metrics.csv',index=False)
    pd.DataFrame(coef).to_csv(OUT/'forecast_regressions.csv',index=False)
    pd.DataFrame(fits).to_csv(OUT/'walk_forward_training_audit.csv',index=False)
    pd.DataFrame(tests).to_csv(OUT/'loss_difference_tests.csv',index=False)
    d.to_csv(OUT/'aapl_volatility_comparison.csv',index_label='date')
    d.loc['2020':,['atm_iv_30d','Combined','iv_minus_predicted_rv']].to_csv(OUT/'member4_forecast_handoff.csv',index_label='date')
    summary=d[FEATURES+['rv_30d','iv_minus_future_rv']].describe().T
    summary.to_csv(OUT/'descriptive_statistics.csv')
    plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'font.size':10})
    def save(name):
        plt.tight_layout();plt.savefig(FIG/(name+'.png'),dpi=180);plt.savefig(FIG/(name+'.pdf'));plt.close()
    fig,ax=plt.subplots(figsize=(12,4.8))
    for c,label in [('atm_iv_30d','30-calendar-day ATM IV'),('hv_21','21-day historical volatility'),('rv_30d','Future 30-calendar-day RV')]:ax.plot(d.index,d[c]*100,label=label,linewidth=1,alpha=.85)
    ax.axvline(pd.Timestamp('2020-01-01'),color='gray',linestyle='--');ax.set(title='AAPL: implied, historical and subsequent realized volatility',xlabel='Forecast date',ylabel='Annualized volatility (%)');ax.legend();save('volatility_comparison')
    sub=m[(m.period=='test_2020_2022')&(m.target=='rv_30d')].sort_values('RMSE')
    fig,ax=plt.subplots(figsize=(10,5));ax.barh(sub.forecast,sub.RMSE*100,color='#245b78');ax.invert_yaxis();ax.set(title='Out-of-sample forecast error, 2020–2022',xlabel='RMSE (annualized volatility percentage points)',ylabel='Forecast');save('forecast_rmse')
    fig,axes=plt.subplots(1,2,figsize=(10,4.5));s=d.loc['2020':'2022']
    for ax,c,label in zip(axes,['hv_21','atm_iv_30d'],['Historical volatility','Implied volatility']):
        ax.scatter(s[c]*100,s.rv_30d*100,s=9,alpha=.3);mx=max(s[c].max(),s.rv_30d.max())*100;ax.plot([0,mx],[0,mx],color='gray',linestyle='--');ax.set(title=label+' vs future RV',xlabel='Forecast volatility (%)',ylabel='Future 30-day RV (%)')
    save('forecast_scatter')
    fig,ax=plt.subplots(figsize=(12,4));ax.plot(d.index,d.iv_minus_future_rv*100,color='#245b78');ax.axhline(0,color='gray');ax.set(title='Ex-post IV minus future RV: diagnostic, not a tradable signal',xlabel='Forecast date',ylabel='Annualized volatility difference (pp)');save('iv_rv_gap')
    main_test=m[(m.period=='test_2020_2022')&(m.target=='rv_30d')];v=m[(m.period=='validation_2023Q1')&(m.target=='rv_30d')]
    def line(row):return f"{row['forecast']}: RMSE {row['RMSE']*100:.2f} pp; MAE {row['MAE']*100:.2f} pp; bias {row['bias']*100:.2f} pp."
    text='# Member 3: AAPL volatility comparison and forecasting\n\n'
    text+='## Design\n\nForecast origins: 2016-01-04–2023-03-31. Raw HV/EWMA use information through the origin close. Future RV is sqrt(252 × mean of squared daily adjusted log returns strictly after t and on/before t+30 calendar days)). Non-trading endpoints use the last close within the horizon. This daily proxy cannot measure intraday variation and is not an exact continuously sampled 30-day variance. Demeaned sample-standard-deviation and 21-trading-day targets are supplied as sensitivities.\n\n'
    text+='Initial estimation: 2016–2019; test: 2020–2022; additional validation: Q1 2023. Annual expanding refits purge all labels whose 30-day horizons have not ended before January 1. Q1 2023 refits use only labels completed before 2023. Coefficients are fixed within each test year; negative linear forecasts are clipped at zero. All models are scored on the same dates.\n\n'
    text+='## Out-of-sample results: 2020–2022\n\n'+'\n'.join('- '+line(row) for row in main_test.to_dict('records'))+'\n\n'
    text+='## Additional validation: Q1 2023\n\n'+'\n'.join('- '+line(row) for row in v.to_dict('records'))+'\n\n'
    best=main_test.loc[main_test.RMSE.idxmin()];raw=main_test[main_test.forecast.isin(FEATURES)];rawbest=raw.loc[raw.RMSE.idxmin()]
    text+=f"Lowest test RMSE among raw forecasts: {rawbest['forecast']}. Lowest among all evaluated forecasts: {best['forecast']}. These are measured sample results, not a universal ranking or evidence of profitable trading.\n\n"
    text+='## Presentation: four suggested slides\n\n1. What is being predicted? Timeline from close t to t+30 calendar days; contrast backward-looking HV with option-implied IV and ex-post RV.\n2. Show volatility_comparison.png and describe where forecasts lag or overshoot realized volatility.\n3. Show forecast_rmse.png and forecast_scatter.png; compare raw forecasts separately from calibrated regressions. Explain annual expanding refits and purged labels.\n4. State the measured ranking and Q1 2023 sensitivity; distinguish risk-neutral IV from physical realized volatility. Explain that forecast accuracy does not establish trading profitability.\n\n'
    text+='## Handoff and limitations\n\nmember4_forecast_handoff.csv contains only origin-date IV, a walk-forward Combined RV forecast, and IV minus forecast RV. It excludes future RV. Signals become available at the origin close; execution must occur after the information is available. Do not assume same-close fills. Combined is a candidate forecast, not a strategy selected using future performance.\n\n11 price dates have no IV and remain excluded; future returns use the full price calendar. Full regression results include approximate Newey–West/HAC standard errors with 22 lags because horizons overlap; Q1 2023 has only 62 origins and few independent monthly horizons. Training regressions are descriptive, not out-of-sample evidence. IV is inherited from Member 2, not independently re-solved here; American exercise, dividends, stale quotes and interest-rate assumptions can affect it. Full-sample regime classifications must not be used as trading signals. Adjusted prices may be revised by the provider. No trading backtest is performed in Member 3.\n'
    text += '\n## Interpretation of uncertainty\n\n'
    for test in tests:
        text += f"{test['period']}: IV-minus-HV21 mean squared-loss difference = {test['mean_loss_difference']:.6f}; approximate HAC p-value = {test['hac_pvalue']:.3g}. Negative differences favor IV.\n\n"
    text += 'Do not infer universal superiority from one period. Short validation samples and overlapping labels limit inference.\n'
    (OUT/'member3_report.md').write_text(text)
    (OUT/'validation.json').write_text(json.dumps({'rows':len(d),'targets_nonmissing':bool(d.rv_30d.notna().all()),'return_counts_min':int(d.target_n_returns.min()),'return_counts_max':int(d.target_n_returns.max()),'test_rows':len(d.loc['2020':'2022']),'validation_rows':len(d.loc['2023':]),'target_excludes_origin_return':True,'training_labels_purged':True},indent=2))
    print(main_test[['forecast','RMSE','MAE']].to_string(index=False));print('Saved',OUT)
if __name__=='__main__': main()
