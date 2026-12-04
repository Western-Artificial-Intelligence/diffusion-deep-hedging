
# Task 2 — Volatility Clustering: Pre-Test Predictions

These predictions were written before running the three required validation datasets.

## 1. GBM-Simulated Daily Returns

**Prediction: FAIL**

GBM assumes constant volatility and independent daily innovations. Consequently, absolute returns should have autocorrelations close to zero rather than sustained positive autocorrelation through lag 20.

## 2. Real SPY Returns (Pre-2017)

**Prediction: PASS (expected, not guaranteed)**

Historical equity-market returns exhibit volatility clustering: periods of large price movements tend to be followed by additional large movements. Therefore, absolute-return autocorrelations should generally remain positive over multiple lags, potentially through lag 20.

Finite-sample noise and the selected gate threshold may affect the result.

## 3. AR(1) Returns, Coefficient 0.2

**Prediction: FAIL**

AR(1) introduces positive short-term correlation in returns, but this is not equivalent to persistent volatility clustering. With a coefficient of 0.2 and constant innovation variance, dependence decays rapidly. Absolute-return autocorrelation should not remain meaningfully positive through lag 20.

## Evaluation

We will compare observed results against these predictions, using the admission gate's reported statistic, threshold, and pass/fail decision.

The gate's minimum-strength threshold must be confirmed against the team's agreed specification before final validation.
## Observed Validation Results — December 4, 2026

All three pre-registered predictions were supported by the tests.

- GBM: FAIL — correctly rejected by the gate.
- AR(1), coefficient 0.2: FAIL — correctly rejected by the gate.
- Historical SPY: PASS — positive absolute-return autocorrelation through lag 20.

### Historical Data and Methodology

- Source: Yahoo Finance, adjusted SPY closing prices.
- Period: January 2000 through December 2016.
- Returns: Daily logarithmic returns.
- Window size: 252 trading days.
- Number of complete, non-overlapping windows: 16.
- ACF calculation: Compute correlations separately within each
  window, then average across windows.
- Minimum observed SPY ACF across lags 1–20: approximately 0.0548.
- Strength fraction used for validation: 0.5.
- Corresponding threshold: approximately 0.0274.

The SPY positive-control test uses historical SPY returns as both
the input and reference. This validates the gate's behaviour on
real market data, but does not validate a trained diffusion model.

The strength threshold remains subject to confirmation against
the team's agreed specification.