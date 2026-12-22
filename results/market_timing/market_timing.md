# Market timing against SPY

The protocol was fixed before the first run; see the docstring of
`scripts/validate_timing.py`. Exposure is decided from SPY at each month-end,
filled at the next close, and the rest is held in 1-month T-bills.

**Rule chosen on SPY 1994-2013: Trend and volatility target.** Goal met with it on 2014-2024: 0 of 5 portfolios; from 2025 on: 0 of 2.

- *Mix DD* is the drawdown of SPY + T-bills at the same volatility: what anyone
  gets by simply holding less SPY.
- *Sharpe vs SPY* is the difference with its 95% interval (paired block bootstrap).
  An interval that contains zero means the difference may be noise.
- *Goal* is met by a higher annual return than SPY, or by a Sharpe at least as high
  with a drawdown smaller than both SPY's and the mix's.

## Choice: SPY, 1994-2013

1994-01-03 to 2013-12-31. The chosen rule is in bold.

| Portfolio | Rule | Invested | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|---|---|
| SPY | Always invested | 100% | 9.11% | 19.7% | 0.40 | -55.2% | -55.2% | - | - |
| SPY | Trend, 10 months | 74% | 11.07% | 13.1% | 0.65 | -21.0% | -39.5% | +0.25 [-0.06, +0.58] | higher return than SPY |
| SPY | Volatility target 12% | 77% | 8.59% | 12.3% | 0.50 | -32.7% | -37.3% | +0.11 [-0.05, +0.27] | Sharpe of SPY or better, smaller drawdown |
| SPY | **Trend and volatility target** | 63% | 9.54% | 10.4% | 0.66 | -14.6% | -32.0% | +0.26 [-0.06, +0.60] | higher return than SPY |

## Check: 2014-2024, not used for the choice

2014-01-31 to 2024-12-31. The chosen rule is in bold.

| Portfolio | Rule | Invested | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|---|---|
| SPY | Always invested | 100% | 13.47% | 17.2% | 0.73 | -33.7% | -33.7% | - | - |
| SPY | Trend, 10 months | 84% | 7.75% | 12.6% | 0.53 | -26.6% | -25.7% | -0.20 [-0.63, +0.21] | no |
| SPY | Volatility target 12% | 84% | 10.47% | 12.2% | 0.75 | -20.9% | -24.9% | +0.02 [-0.19, +0.21] | Sharpe of SPY or better, smaller drawdown |
| SPY | **Trend and volatility target** | 76% | 7.60% | 11.0% | 0.58 | -18.1% | -22.6% | -0.15 [-0.59, +0.28] | no |
| MTUM + USMV | Always invested | 100% | 12.50% | 16.2% | 0.71 | -33.5% | -32.1% | -0.02 [-0.22, +0.18] | no |
| MTUM + USMV | Trend, 10 months | 84% | 7.64% | 12.1% | 0.54 | -27.3% | -24.7% | -0.19 [-0.66, +0.28] | no |
| MTUM + USMV | Volatility target 12% | 84% | 10.10% | 11.7% | 0.75 | -20.1% | -23.9% | +0.02 [-0.29, +0.29] | Sharpe of SPY or better, smaller drawdown |
| MTUM + USMV | **Trend and volatility target** | 76% | 7.77% | 10.6% | 0.61 | -17.5% | -21.8% | -0.12 [-0.60, +0.35] | no |
| Stocks: momentum | Always invested | 100% | 12.43% | 24.8% | 0.54 | -38.1% | -45.9% | -0.20 [-0.63, +0.16] | no |
| Stocks: momentum | Trend, 10 months | 84% | 6.21% | 20.6% | 0.32 | -43.5% | -39.4% | -0.41 [-1.01, +0.14] | no |
| Stocks: momentum | Volatility target 12% | 84% | 9.31% | 19.2% | 0.48 | -26.9% | -37.2% | -0.25 [-0.75, +0.17] | no |
| Stocks: momentum | **Trend and volatility target** | 76% | 6.04% | 18.1% | 0.33 | -33.3% | -35.3% | -0.40 [-1.00, +0.16] | no |
| Stocks: low_vol | Always invested | 100% | 10.07% | 14.3% | 0.64 | -39.1% | -28.7% | -0.10 [-0.40, +0.33] | no |
| Stocks: low_vol | Trend, 10 months | 84% | 5.86% | 9.7% | 0.48 | -20.9% | -20.2% | -0.26 [-0.82, +0.27] | no |
| Stocks: low_vol | Volatility target 12% | 84% | 7.33% | 9.8% | 0.61 | -23.3% | -20.4% | -0.12 [-0.50, +0.27] | no |
| Stocks: low_vol | **Trend and volatility target** | 76% | 5.42% | 8.6% | 0.48 | -15.8% | -18.0% | -0.26 [-0.82, +0.28] | no |
| Stocks: combined | Always invested | 100% | 11.61% | 17.8% | 0.62 | -37.8% | -34.9% | -0.11 [-0.40, +0.16] | no |
| Stocks: combined | Trend, 10 months | 84% | 6.33% | 13.6% | 0.41 | -28.9% | -27.5% | -0.33 [-0.88, +0.17] | no |
| Stocks: combined | Volatility target 12% | 84% | 8.56% | 13.1% | 0.58 | -22.9% | -26.5% | -0.16 [-0.54, +0.17] | no |
| Stocks: combined | **Trend and volatility target** | 76% | 5.96% | 12.0% | 0.42 | -21.9% | -24.4% | -0.32 [-0.87, +0.18] | no |

The *Stocks* rows only contain companies that still trade today, which flatters
them. The ETF rows do not have that problem.

## Holdout: 2025 on, ETFs only

2025-01-02 to 2026-05-08. The chosen rule is in bold.

| Portfolio | Rule | Invested | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|---|---|
| SPY | Always invested | 100% | 19.99% | 18.2% | 0.87 | -18.8% | -18.8% | - | - |
| SPY | Trend, 10 months | 81% | 7.93% | 11.7% | 0.37 | -10.0% | -12.2% | -0.50 [-1.79, +0.56] | no |
| SPY | Volatility target 12% | 84% | 13.26% | 13.2% | 0.71 | -13.6% | -13.8% | -0.17 [-0.68, +0.19] | no |
| SPY | **Trend and volatility target** | 75% | 7.47% | 10.8% | 0.35 | -9.2% | -11.3% | -0.52 [-1.81, +0.53] | no |
| MTUM + USMV | Always invested | 100% | 19.45% | 15.9% | 0.95 | -14.9% | -16.4% | +0.08 [-0.63, +0.60] | Sharpe of SPY or better, smaller drawdown |
| MTUM + USMV | Trend, 10 months | 81% | 6.98% | 11.0% | 0.30 | -8.7% | -11.5% | -0.57 [-2.10, +0.75] | no |
| MTUM + USMV | Volatility target 12% | 84% | 12.46% | 12.0% | 0.71 | -10.4% | -12.5% | -0.17 [-1.15, +0.58] | no |
| MTUM + USMV | **Trend and volatility target** | 75% | 6.50% | 10.2% | 0.28 | -8.0% | -10.7% | -0.60 [-2.10, +0.70] | no |

## Whole history: SPY

1994-01-03 to 2026-05-08. The chosen rule is in bold.

| Portfolio | Rule | Invested | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|---|---|
| SPY | Always invested | 100% | 10.87% | 18.8% | 0.51 | -55.2% | -55.2% | - | - |
| SPY | Trend, 10 months | 77% | 9.68% | 12.9% | 0.59 | -26.6% | -40.6% | +0.08 [-0.17, +0.33] | Sharpe of SPY or better, smaller drawdown |
| SPY | Volatility target 12% | 80% | 9.29% | 12.3% | 0.59 | -32.7% | -38.9% | +0.07 [-0.05, +0.20] | Sharpe of SPY or better, smaller drawdown |
| SPY | **Trend and volatility target** | 68% | 8.67% | 10.6% | 0.61 | -18.1% | -34.1% | +0.09 [-0.16, +0.35] | Sharpe of SPY or better, smaller drawdown |

Added after the first run to show the size of the effect over several market
cycles. It contains the choice sample, so it is not a test.

## Sensitivity of the rules on SPY

Computed after the choice and never used for it.

| Rule | Sharpe 1994-2013 | Max DD | Sharpe 2014-2024 | Max DD |
|---|---|---|---|---|
| Trend, 6 months | 0.62 | -19.0% | 0.63 | -22.7% |
| Trend, 8 months | 0.68 | -19.0% | 0.65 | -26.6% |
| Trend, 10 months | 0.65 | -21.0% | 0.51 | -26.6% |
| Trend, 11 months | 0.63 | -21.0% | 0.56 | -26.6% |
| Volatility target 8% | 0.53 | -21.7% | 0.68 | -14.2% |
| Volatility target 10% | 0.52 | -27.7% | 0.70 | -17.6% |
| Volatility target 12% | 0.50 | -32.7% | 0.72 | -20.9% |
| Volatility target 15% | 0.47 | -39.3% | 0.74 | -24.1% |
