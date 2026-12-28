# The 80/10/10 mix with real funds

The protocol was fixed before the first run; see `scripts/validate_real_funds.py`.
The test in euros decides. The mix holds 40% in a momentum fund, 40% in a
low-volatility fund, 10% in gold and 10% in a trend fund.

**It holds up in euros: no.**

| | In euros | In dollars |
|---|---|---|
| Keeps the return (at most 1 point a year below the index) | no | no |
| Cuts the drawdown (at least a quarter smaller) | yes | yes |
| Goal reached (Sharpe of the index or better, smaller drawdown) | no | yes |
| Proven (95% interval of the Sharpe difference above zero) | no | no |

*Mix DD* is the drawdown of the index + cash at the portfolio's volatility.
Differences of Sharpe come with their 95% interval; one that contains zero may be
noise. Drawdowns are measured on month-ends. Fund fees are in, the owner's
commissions and taxes are not.

## Funds sold in Europe, in euros: 2017-10 to 2026-11

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| S&P 500 fund in euros | 14.89% | 14.6% | 0.96 | -17.6% | -17.6% | - | - | - |
| Blend alone | 12.69% | 14.5% | 0.83 | -16.9% | -17.5% | -0.13 [-0.37, +0.02] | -0.00 [-0.00, +0.00] | no |
| 80% blend, 20% cash | 10.44% | 11.6% | 0.83 | -13.7% | -14.2% | -0.13 [-0.37, +0.02] | - | no |
| 80% blend, 20% gold | 13.12% | 11.7% | 1.03 | -13.2% | -14.3% | +0.07 [-0.25, +0.31] | +0.20 [+0.04, +0.35] | yes |
| 80% blend, 20% trend | 10.94% | 12.1% | 0.84 | -13.3% | -14.8% | -0.12 [-0.41, +0.10] | +0.01 [-0.16, +0.16] | no |
| **80% blend, 10% gold, 10% trend** | 12.05% | 11.8% | 0.94 | -13.0% | -14.4% | -0.02 [-0.31, +0.18] | +0.11 [+0.00, +0.22] | no |
| Gold alone | 13.01% | 13.5% | 0.90 | -24.7% | -16.4% | -0.06 [-1.15, +0.94] | +0.07 [-0.89, +1.01] | no |
| Trend alone | 2.52% | 15.0% | 0.17 | -33.5% | -18.2% | -0.79 [-1.61, -0.05] | -0.66 [-1.44, +0.06] | no |

## American funds, in dollars: 2013-05 to 2026-04

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| SPY | 14.21% | 14.4% | 0.88 | -23.9% | -23.9% | - | - | - |
| Blend alone | 12.95% | 13.1% | 0.87 | -22.2% | -21.7% | -0.01 [-0.23, +0.21] | -0.00 [-0.00, +0.00] | no |
| 80% blend, 20% cash | 10.76% | 10.5% | 0.87 | -17.9% | -17.5% | -0.01 [-0.23, +0.21] | - | no |
| 80% blend, 20% gold | 12.41% | 11.3% | 0.95 | -19.6% | -18.9% | +0.07 [-0.21, +0.34] | +0.08 [-0.07, +0.24] | no |
| 80% blend, 20% trend | 11.40% | 10.4% | 0.94 | -14.0% | -17.3% | +0.06 [-0.18, +0.27] | +0.06 [-0.07, +0.18] | yes |
| **80% blend, 10% gold, 10% trend** | 11.92% | 10.7% | 0.95 | -15.9% | -17.9% | +0.07 [-0.17, +0.30] | +0.08 [-0.03, +0.18] | yes |
| Gold alone | 8.73% | 15.6% | 0.51 | -24.6% | -25.6% | -0.37 [-1.13, +0.32] | -0.36 [-1.11, +0.34] | no |
| Trend alone | 4.11% | 10.2% | 0.28 | -24.4% | -17.1% | -0.60 [-1.47, +0.19] | -0.59 [-1.47, +0.21] | no |
