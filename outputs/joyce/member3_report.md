# Member 3: AAPL volatility comparison and forecasting

## Design

Forecast origins: 2016-01-04–2023-03-31. Raw HV/EWMA use information through the origin close. Future RV is sqrt(252 × mean of squared daily adjusted log returns strictly after t and on/before t+30 calendar days)). Non-trading endpoints use the last close within the horizon. This daily proxy cannot measure intraday variation and is not an exact continuously sampled 30-day variance. Demeaned sample-standard-deviation and 21-trading-day targets are supplied as sensitivities.

Initial estimation: 2016–2019; test: 2020–2022; additional validation: Q1 2023. Annual expanding refits purge all labels whose 30-day horizons have not ended before January 1. Q1 2023 refits use only labels completed before 2023. Coefficients are fixed within each test year; negative linear forecasts are clipped at zero. All models are scored on the same dates.

## Out-of-sample results: 2020–2022

- hv_21: RMSE 16.71 pp; MAE 10.98 pp; bias -0.30 pp.
- hv_63: RMSE 18.53 pp; MAE 12.34 pp; bias 0.25 pp.
- hv_252: RMSE 17.19 pp; MAE 12.30 pp; bias 0.38 pp.
- ewma_vol: RMSE 15.95 pp; MAE 10.54 pp; bias 0.27 pp.
- atm_iv_30d: RMSE 13.16 pp; MAE 8.33 pp; bias -0.37 pp.
- Calibrated HV21: RMSE 15.06 pp; MAE 9.29 pp; bias -5.36 pp.
- Calibrated EWMA: RMSE 14.90 pp; MAE 9.16 pp; bias -4.82 pp.
- Calibrated IV: RMSE 13.50 pp; MAE 8.76 pp; bias -0.13 pp.
- Combined: RMSE 13.58 pp; MAE 8.83 pp; bias 0.08 pp.

## Additional validation: Q1 2023

- hv_21: RMSE 4.61 pp; MAE 3.86 pp; bias 3.59 pp.
- hv_63: RMSE 10.21 pp; MAE 9.73 pp; bias 9.73 pp.
- hv_252: RMSE 12.85 pp; MAE 12.60 pp; bias 12.60 pp.
- ewma_vol: RMSE 5.99 pp; MAE 5.38 pp; bias 5.38 pp.
- atm_iv_30d: RMSE 8.12 pp; MAE 7.56 pp; bias 7.56 pp.
- Calibrated HV21: RMSE 4.61 pp; MAE 4.13 pp; bias 4.09 pp.
- Calibrated EWMA: RMSE 5.05 pp; MAE 4.70 pp; bias 4.69 pp.
- Calibrated IV: RMSE 7.66 pp; MAE 7.09 pp; bias 7.09 pp.
- Combined: RMSE 7.50 pp; MAE 6.90 pp; bias 6.90 pp.

Lowest test RMSE among raw forecasts: atm_iv_30d. Lowest among all evaluated forecasts: atm_iv_30d. These are measured sample results, not a universal ranking or evidence of profitable trading.

## Presentation: four suggested slides

1. What is being predicted? Timeline from close t to t+30 calendar days; contrast backward-looking HV with option-implied IV and ex-post RV.
2. Show volatility_comparison.png and describe where forecasts lag or overshoot realized volatility.
3. Show forecast_rmse.png and forecast_scatter.png; compare raw forecasts separately from calibrated regressions. Explain annual expanding refits and purged labels.
4. State the measured ranking and Q1 2023 sensitivity; distinguish risk-neutral IV from physical realized volatility. Explain that forecast accuracy does not establish trading profitability.

## Handoff and limitations

member4_forecast_handoff.csv contains only origin-date IV, a walk-forward Combined RV forecast, and IV minus forecast RV. It excludes future RV. Signals become available at the origin close; execution must occur after the information is available. Do not assume same-close fills. Combined is a candidate forecast, not a strategy selected using future performance.

11 price dates have no IV and remain excluded; future returns use the full price calendar. Full regression results include approximate Newey–West/HAC standard errors with 22 lags because horizons overlap; Q1 2023 has only 62 origins and few independent monthly horizons. Training regressions are descriptive, not out-of-sample evidence. IV is inherited from Member 2, not independently re-solved here; American exercise, dividends, stale quotes and interest-rate assumptions can affect it. Full-sample regime classifications must not be used as trading signals. Adjusted prices may be revised by the provider. No trading backtest is performed in Member 3.

## Interpretation of uncertainty

test_2020_2022: IV-minus-HV21 mean squared-loss difference = -0.010597; approximate HAC p-value = 0.12. Negative differences favor IV.

validation_2023Q1: IV-minus-HV21 mean squared-loss difference = 0.004457; approximate HAC p-value = 2.81e-06. Negative differences favor IV.

Do not infer universal superiority from one period. Short validation samples and overlapping labels limit inference.
