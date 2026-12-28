# Profitability next to momentum in Europe and Japan

Big stocks from the Ken French library, in US dollars, after costs. The protocol
was fixed before the first run; see `scripts/validate_profitability_abroad.py`.

- **Lead confirmed** (higher Sharpe with profitability than with the index in the other half: Europe from 2014 on, Japan from 2014 on, both over the whole history): **no**
- **Proven** (95% interval for both over the whole history above zero): **no**
- **Goal reached** (Sharpe of the market or better with a smaller drawdown, both regions, before and from 2014 on): **no**

*Mix DD* is the drawdown of the market + T-bills at the portfolio's volatility.
Differences of Sharpe come with their 95% interval; one that contains zero may be
noise. Drawdowns are measured on month-ends.

## Europe, from 2014 on: 2014-01 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half momentum, half index | Goal |
|---|---|---|---|---|---|---|---|---|
| Europe market | 6.71% | 15.8% | 0.37 | -31.1% | -31.1% | - | - | - |
| Momentum | 6.20% | 15.5% | 0.35 | -36.2% | -30.7% | -0.03 [-0.27, +0.21] | -0.02 [-0.14, +0.09] | no |
| Profitability | 6.34% | 15.0% | 0.36 | -24.5% | -29.8% | -0.01 [-0.33, +0.21] | -0.01 [-0.41, +0.30] | no |
| **Half momentum, half profitability** | 6.37% | 14.6% | 0.37 | -29.9% | -29.1% | -0.00 [-0.14, +0.11] | -0.00 [-0.16, +0.11] | no |
| Half momentum, half index | 6.53% | 15.2% | 0.37 | -33.6% | -30.1% | -0.00 [-0.13, +0.12] | - | no |

## Europe, before 2014: 1990-11 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half momentum, half index | Goal |
|---|---|---|---|---|---|---|---|---|
| Europe market | 8.76% | 17.4% | 0.40 | -59.0% | -59.0% | - | - | - |
| Momentum | 9.83% | 19.2% | 0.43 | -56.0% | -63.1% | +0.03 [-0.23, +0.26] | -0.00 [-0.13, +0.11] | yes |
| Profitability | 10.02% | 16.2% | 0.49 | -51.4% | -56.1% | +0.09 [-0.07, +0.24] | +0.05 [-0.11, +0.20] | yes |
| **Half momentum, half profitability** | 10.06% | 17.1% | 0.47 | -52.9% | -58.3% | +0.07 [-0.12, +0.23] | +0.04 [-0.04, +0.11] | yes |
| Half momentum, half index | 9.45% | 17.5% | 0.44 | -56.6% | -59.3% | +0.03 [-0.10, +0.15] | - | yes |

## Japan, from 2014 on: 2014-01 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half momentum, half index | Goal |
|---|---|---|---|---|---|---|---|---|
| Japan market | 8.06% | 13.7% | 0.50 | -28.9% | -28.9% | - | - | - |
| Momentum | 6.28% | 18.5% | 0.32 | -36.7% | -37.7% | -0.18 [-0.47, +0.05] | -0.10 [-0.22, +0.01] | no |
| Profitability | 5.46% | 15.2% | 0.30 | -36.2% | -31.8% | -0.20 [-0.46, +0.05] | -0.12 [-0.36, +0.13] | no |
| **Half momentum, half profitability** | 6.03% | 16.0% | 0.33 | -35.3% | -33.2% | -0.17 [-0.40, +0.03] | -0.09 [-0.20, +0.03] | no |
| Half momentum, half index | 7.34% | 15.3% | 0.42 | -31.0% | -31.9% | -0.08 [-0.25, +0.05] | - | no |

## Japan, before 2014: 1990-11 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half momentum, half index | Goal |
|---|---|---|---|---|---|---|---|---|
| Japan market | 0.92% | 20.1% | -0.00 | -58.1% | -58.1% | - | - | - |
| Momentum | -0.27% | 23.0% | -0.03 | -76.6% | -64.1% | -0.02 [-0.27, +0.21] | -0.01 [-0.13, +0.10] | no |
| Profitability | 0.83% | 20.0% | -0.01 | -66.3% | -57.8% | -0.01 [-0.15, +0.14] | +0.01 [-0.11, +0.12] | no |
| **Half momentum, half profitability** | 0.46% | 20.7% | -0.02 | -71.6% | -59.3% | -0.02 [-0.20, +0.17] | -0.00 [-0.07, +0.07] | no |
| Half momentum, half index | 0.50% | 20.7% | -0.02 | -68.4% | -59.4% | -0.01 [-0.15, +0.12] | - | no |

## Europe and Japan, half each, whole history: 1990-11 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs half momentum, half index | Goal |
|---|---|---|---|---|---|---|---|---|
| Both markets | 6.05% | 15.3% | 0.29 | -51.2% | -51.2% | - | - | - |
| Momentum | 5.73% | 17.2% | 0.26 | -66.2% | -55.7% | -0.03 [-0.21, +0.14] | -0.03 [-0.11, +0.05] | no |
| Profitability | 5.90% | 14.9% | 0.29 | -58.5% | -50.1% | -0.01 [-0.14, +0.11] | +0.00 [-0.12, +0.11] | no |
| **Half momentum, half profitability** | 5.91% | 15.5% | 0.28 | -61.8% | -51.7% | -0.01 [-0.15, +0.12] | -0.00 [-0.07, +0.05] | no |
| Half momentum, half index | 6.00% | 15.7% | 0.29 | -58.0% | -52.0% | -0.01 [-0.10, +0.09] | - | no |
