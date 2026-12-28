# Profitability and value next to momentum and low volatility

Portfolios from the Ken French library, delisted companies included, after costs.
The protocol was fixed before the first run; see
`scripts/validate_accounting_factors.py`. Only the quarters of all four decide.

- **Blend improved** (higher Sharpe than the half and half over the whole history and from 2014 on): **no**
- **Improvement proven** (95% interval over the whole history above zero): **no**
- **Goal reached** (Sharpe of the market or better with a smaller drawdown, in all three separate periods): **no**

*Mix DD* is the drawdown of the market + T-bills at the portfolio's volatility.
Differences of Sharpe come with their 95% interval; one that contains zero may be
noise. Drawdowns are measured on month-ends.

## Whole history: 1963-07 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half and half | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 10.83% | 15.4% | 0.46 | -50.3% | -50.3% | - | - | - |
| Momentum | 15.35% | 21.8% | 0.57 | -51.8% | -64.1% | +0.10 [-0.04, +0.24] | -0.03 [-0.13, +0.06] | no |
| Low volatility | 9.49% | 11.7% | 0.46 | -39.6% | -40.3% | -0.00 [-0.18, +0.18] | -0.14 [-0.32, +0.04] | no |
| Half and half | 12.87% | 14.8% | 0.60 | -43.4% | -48.7% | +0.14 [+0.05, +0.23] | - | yes |
| Profitability | 11.35% | 15.9% | 0.48 | -52.7% | -51.7% | +0.02 [-0.09, +0.13] | -0.12 [-0.25, +0.01] | no |
| Value | 13.79% | 21.7% | 0.51 | -70.1% | -63.9% | +0.04 [-0.14, +0.24] | -0.10 [-0.30, +0.11] | no |
| Thirds with profitability | 12.44% | 14.7% | 0.58 | -44.4% | -48.5% | +0.11 [+0.04, +0.19] | -0.02 [-0.07, +0.02] | yes |
| Thirds with value | 13.45% | 16.0% | 0.60 | -52.6% | -51.7% | +0.14 [+0.04, +0.24] | -0.00 [-0.09, +0.09] | no |
| **Quarters of all four** | 13.00% | 15.5% | 0.59 | -50.1% | -50.6% | +0.12 [+0.05, +0.20] | -0.01 [-0.09, +0.07] | yes |

## Before 1994: 1963-07 to 1993-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half and half | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 10.78% | 15.4% | 0.33 | -46.5% | -46.5% | - | - | - |
| Momentum | 18.64% | 21.0% | 0.62 | -40.8% | -60.2% | +0.29 [+0.12, +0.47] | +0.06 [-0.06, +0.18] | yes |
| Low volatility | 10.11% | 11.9% | 0.33 | -39.6% | -36.0% | +0.01 [-0.19, +0.21] | -0.23 [-0.44, -0.03] | no |
| Half and half | 14.67% | 15.1% | 0.56 | -40.0% | -45.7% | +0.23 [+0.13, +0.35] | - | yes |
| Profitability | 10.15% | 17.0% | 0.28 | -52.7% | -50.9% | -0.05 [-0.17, +0.07] | -0.28 [-0.47, -0.12] | no |
| Value | 15.90% | 19.5% | 0.53 | -39.9% | -56.7% | +0.20 [-0.02, +0.41] | -0.03 [-0.27, +0.20] | yes |
| Thirds with profitability | 13.21% | 15.4% | 0.47 | -44.4% | -46.5% | +0.14 [+0.06, +0.23] | -0.09 [-0.15, -0.03] | yes |
| Thirds with value | 15.24% | 15.8% | 0.57 | -34.6% | -47.6% | +0.25 [+0.13, +0.37] | +0.01 [-0.08, +0.10] | yes |
| **Quarters of all four** | 14.02% | 15.7% | 0.51 | -39.5% | -47.3% | +0.18 [+0.10, +0.27] | -0.05 [-0.13, +0.03] | yes |

## 1994-2013: 1994-01 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half and half | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 9.41% | 15.6% | 0.48 | -50.3% | -50.3% | - | - | - |
| Momentum | 11.10% | 22.1% | 0.46 | -51.8% | -64.1% | -0.01 [-0.30, +0.24] | -0.10 [-0.30, +0.08] | no |
| Low volatility | 8.19% | 10.9% | 0.52 | -34.9% | -37.4% | +0.05 [-0.38, +0.47] | -0.04 [-0.46, +0.38] | yes |
| Half and half | 10.22% | 14.0% | 0.57 | -43.4% | -46.3% | +0.09 [-0.10, +0.25] | - | yes |
| Profitability | 10.68% | 14.4% | 0.58 | -41.7% | -47.3% | +0.11 [-0.12, +0.34] | +0.02 [-0.26, +0.30] | yes |
| Value | 11.24% | 22.3% | 0.47 | -70.1% | -64.4% | -0.01 [-0.34, +0.37] | -0.10 [-0.44, +0.29] | no |
| Thirds with profitability | 10.47% | 13.5% | 0.60 | -42.8% | -44.9% | +0.12 [-0.02, +0.26] | +0.03 [-0.06, +0.13] | yes |
| Thirds with value | 10.85% | 15.6% | 0.56 | -52.6% | -50.3% | +0.09 [-0.11, +0.29] | -0.00 [-0.16, +0.18] | no |
| **Quarters of all four** | 10.88% | 14.9% | 0.58 | -50.1% | -48.4% | +0.11 [-0.06, +0.30] | +0.02 [-0.13, +0.21] | no |

## From 2014 on: 2014-01 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half and half | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 13.20% | 15.0% | 0.78 | -24.8% | -24.8% | - | - | - |
| Momentum | 14.39% | 23.0% | 0.62 | -31.8% | -36.7% | -0.16 [-0.53, +0.12] | -0.14 [-0.34, +0.05] | no |
| Low volatility | 10.07% | 12.4% | 0.69 | -15.9% | -20.7% | -0.10 [-0.61, +0.29] | -0.07 [-0.45, +0.27] | no |
| Half and half | 12.83% | 15.0% | 0.76 | -19.4% | -24.8% | -0.02 [-0.29, +0.17] | - | no |
| Profitability | 15.34% | 15.5% | 0.88 | -19.6% | -25.5% | +0.10 [-0.10, +0.28] | +0.13 [-0.07, +0.34] | yes |
| Value | 12.85% | 25.4% | 0.53 | -53.5% | -40.2% | -0.25 [-0.65, +0.21] | -0.22 [-0.72, +0.35] | no |
| Thirds with profitability | 13.74% | 14.7% | 0.83 | -18.7% | -24.3% | +0.05 [-0.17, +0.20] | +0.07 [+0.00, +0.15] | yes |
| Thirds with value | 13.32% | 16.9% | 0.72 | -25.8% | -27.7% | -0.06 [-0.25, +0.15] | -0.04 [-0.30, +0.25] | no |
| **Quarters of all four** | 13.91% | 16.0% | 0.78 | -24.2% | -26.4% | -0.00 [-0.16, +0.18] | +0.02 [-0.21, +0.30] | no |

## Do the parts win at different times?

Correlation of the monthly returns over the market, whole history. The lower, the
more a blend gains.

| | Momentum | Low volatility | Profitability | Value |
|---|---|---|---|---|
| Momentum | +1.00 | -0.43 | -0.06 | +0.01 |
| Low volatility | -0.43 | +1.00 | +0.16 | -0.14 |
| Profitability | -0.06 | +0.16 | +1.00 | -0.25 |
| Value | +0.01 | -0.14 | -0.25 | +1.00 |
