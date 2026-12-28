# A plain index with gold and trend following

The protocol was fixed before the first run; see
`scripts/validate_index_gold_trend.py`. The mix holds 80% US stock market, 10% gold
and 10% trend following.

**Worth holding instead of the index: no.**

- **Holds up in dollars** (since 1985 at most 1 point a year behind the index and a drawdown at least a quarter smaller): **no**
- **Holds up in euros** (the same since 1999): **yes**
- **Goal reached** (Sharpe of the index or better with a smaller drawdown than the index and than index + cash of the same volatility, in all four tests): **no**
- **Proven** (95% interval of the Sharpe difference since 1985 above zero): **yes**

*Mix DD* is the drawdown of the index + cash at the portfolio's volatility.
Differences of Sharpe come with their 95% interval; one that contains zero may be
noise. Drawdowns are measured on month-ends. The trend fund is after assumed
trading costs and fees.

## In dollars, whole span: 1985-01 to 2026-05

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% index, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 12.01% | 15.5% | 0.61 | -50.3% | -50.3% | - | - | - |
| 80% index, 20% cash | 10.42% | 12.4% | 0.61 | -42.2% | -42.2% | +0.00 [-0.00, +0.00] | - | no |
| **80% index, 10% gold, 10% trend** | 11.60% | 12.5% | 0.69 | -39.9% | -42.3% | +0.08 [+0.04, +0.13] | +0.08 [+0.04, +0.13] | yes |
| Gold alone | 6.11% | 14.5% | 0.26 | -49.7% | -47.9% | -0.35 [-0.84, +0.11] | -0.35 [-0.84, +0.11] | no |
| Trend alone | 9.91% | 11.3% | 0.62 | -35.6% | -38.6% | +0.01 [-0.48, +0.47] | +0.01 [-0.48, +0.47] | yes |

## In euros, whole span: 1999-02 to 2026-05

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% index, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market in euros | 8.94% | 15.7% | 0.53 | -58.2% | -58.2% | - | - | - |
| 80% index, 20% cash | 7.63% | 12.6% | 0.53 | -46.3% | -46.3% | +0.00 [-0.00, +0.00] | - | no |
| **80% index, 10% gold, 10% trend** | 9.08% | 12.6% | 0.63 | -41.5% | -46.2% | +0.11 [+0.06, +0.16] | +0.11 [+0.06, +0.16] | yes |
| Gold alone | 9.97% | 15.5% | 0.59 | -36.7% | -56.9% | +0.07 [-0.53, +0.59] | +0.07 [-0.53, +0.59] | yes |
| Trend alone | 5.17% | 11.9% | 0.36 | -40.5% | -42.9% | -0.17 [-0.84, +0.47] | -0.17 [-0.84, +0.47] | no |

## In dollars, Before 1994: 1985-01 to 1993-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% index, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 15.61% | 15.9% | 0.63 | -29.9% | -29.9% | - | - | - |
| 80% index, 20% cash | 13.86% | 12.7% | 0.63 | -24.0% | -24.0% | +0.00 [-0.00, +0.00] | - | no |
| **80% index, 10% gold, 10% trend** | 14.83% | 12.8% | 0.69 | -24.3% | -24.3% | +0.06 [-0.02, +0.16] | +0.06 [-0.02, +0.16] | no |
| Gold alone | 1.61% | 11.7% | -0.30 | -33.7% | -22.2% | -0.94 [-2.03, -0.14] | -0.94 [-2.03, -0.14] | no |
| Trend alone | 19.23% | 9.7% | 1.27 | -8.5% | -18.4% | +0.63 [-0.03, +1.15] | +0.63 [-0.03, +1.15] | yes |

## In dollars, 1994-2013: 1994-01 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% index, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 9.41% | 15.6% | 0.48 | -50.3% | -50.3% | - | - | - |
| 80% index, 20% cash | 8.29% | 12.5% | 0.48 | -42.2% | -42.2% | +0.00 [-0.00, +0.00] | - | no |
| **80% index, 10% gold, 10% trend** | 9.55% | 12.6% | 0.57 | -39.9% | -42.4% | +0.09 [+0.02, +0.15] | +0.09 [+0.02, +0.15] | yes |
| Gold alone | 5.30% | 15.3% | 0.23 | -37.7% | -49.6% | -0.25 [-1.12, +0.46] | -0.25 [-1.12, +0.46] | no |
| Trend alone | 11.04% | 10.6% | 0.78 | -18.3% | -36.6% | +0.30 [-0.44, +0.97] | +0.30 [-0.44, +0.97] | yes |

## In dollars, From 2014 on: 2014-01 to 2026-05

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% index, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 13.71% | 15.2% | 0.81 | -24.8% | -24.8% | - | - | - |
| 80% index, 20% cash | 11.43% | 12.2% | 0.81 | -20.1% | -20.1% | +0.00 [-0.00, +0.00] | - | no |
| **80% index, 10% gold, 10% trend** | 12.61% | 12.1% | 0.90 | -18.5% | -19.9% | +0.09 [+0.01, +0.18] | +0.09 [+0.01, +0.18] | yes |
| Gold alone | 10.85% | 15.1% | 0.64 | -20.8% | -24.5% | -0.16 [-0.91, +0.49] | -0.16 [-0.91, +0.49] | no |
| Trend alone | 1.91% | 12.8% | 0.07 | -35.6% | -21.1% | -0.74 [-1.62, +0.07] | -0.74 [-1.62, +0.07] | no |
