# Gold and trend following next to the blend

The protocol was fixed before the first run; see
`scripts/validate_gold_and_trend.py`. One mix decides: 80% blend, 10% gold, 10%
trend, against the same blend with 20% in T-bills.

- **It helps** (higher Sharpe and smaller drawdown than with T-bills in all four tests): **no**
- **Proven** (95% interval over the library's whole span above zero): **yes**
- **Goal reached** (Sharpe of the index or better with a smaller drawdown, in all four tests): **yes**

*Mix DD* is the drawdown of the index + T-bills at the portfolio's volatility.
Differences of Sharpe come with their 95% interval; one that contains zero may be
noise. Drawdowns are measured on month-ends. The trend fund is after assumed
trading costs and fees.

## Library blend, Before 1994: 1985-01 to 1993-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 15.61% | 15.9% | 0.63 | -29.9% | -29.9% | - | - | - |
| Blend alone | 18.93% | 15.1% | 0.85 | -25.2% | -28.4% | +0.21 [+0.03, +0.47] | +0.00 [-0.00, +0.00] | yes |
| 80% blend, 20% cash | 16.45% | 12.1% | 0.85 | -20.2% | -22.8% | +0.21 [+0.03, +0.47] | - | yes |
| 80% blend, 20% gold | 15.66% | 11.9% | 0.80 | -20.1% | -22.5% | +0.17 [-0.05, +0.46] | -0.05 [-0.20, +0.09] | yes |
| 80% blend, 20% trend | 19.22% | 12.7% | 1.00 | -20.8% | -24.1% | +0.36 [+0.15, +0.68] | +0.15 [+0.08, +0.26] | yes |
| **80% blend, 10% gold, 10% trend** | 17.44% | 12.2% | 0.91 | -20.5% | -23.1% | +0.27 [+0.07, +0.57] | +0.06 [-0.03, +0.16] | yes |
| Gold alone | 1.61% | 11.7% | -0.30 | -33.7% | -22.2% | -0.94 [-2.03, -0.14] | -1.15 [-2.37, -0.27] | no |
| Trend alone | 19.23% | 9.7% | 1.27 | -8.5% | -18.4% | +0.63 [-0.03, +1.15] | +0.42 [-0.30, +0.93] | yes |

## Library blend, 1994-2013: 1994-01 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 9.41% | 15.6% | 0.48 | -50.3% | -50.3% | - | - | - |
| Blend alone | 10.22% | 14.0% | 0.57 | -43.4% | -46.3% | +0.09 [-0.10, +0.25] | +0.00 [-0.00, +0.00] | yes |
| 80% blend, 20% cash | 8.88% | 11.2% | 0.57 | -36.0% | -38.5% | +0.09 [-0.10, +0.25] | - | yes |
| 80% blend, 20% gold | 9.56% | 11.9% | 0.59 | -33.6% | -40.5% | +0.12 [-0.13, +0.33] | +0.03 [-0.11, +0.15] | yes |
| 80% blend, 20% trend | 10.63% | 11.6% | 0.69 | -33.4% | -39.7% | +0.21 [-0.03, +0.42] | +0.12 [+0.04, +0.20] | yes |
| **80% blend, 10% gold, 10% trend** | 10.11% | 11.6% | 0.65 | -33.5% | -39.7% | +0.17 [-0.06, +0.37] | +0.08 [+0.00, +0.15] | yes |
| Gold alone | 5.30% | 15.3% | 0.23 | -37.7% | -49.6% | -0.25 [-1.12, +0.46] | -0.34 [-1.14, +0.34] | no |
| Trend alone | 11.04% | 10.6% | 0.78 | -18.3% | -36.6% | +0.30 [-0.44, +0.97] | +0.22 [-0.43, +0.83] | yes |

## Library blend, From 2014 on: 2014-01 to 2026-05

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 13.71% | 15.2% | 0.81 | -24.8% | -24.8% | - | - | - |
| Blend alone | 13.73% | 15.0% | 0.82 | -19.4% | -24.5% | +0.01 [-0.25, +0.20] | +0.00 [-0.00, +0.00] | yes |
| 80% blend, 20% cash | 11.44% | 12.0% | 0.82 | -15.6% | -19.8% | +0.01 [-0.25, +0.20] | - | yes |
| 80% blend, 20% gold | 13.51% | 12.6% | 0.93 | -16.9% | -20.7% | +0.13 [-0.14, +0.32] | +0.12 [-0.01, +0.27] | yes |
| 80% blend, 20% trend | 11.64% | 12.1% | 0.83 | -12.5% | -19.9% | +0.02 [-0.30, +0.28] | +0.01 [-0.10, +0.13] | yes |
| **80% blend, 10% gold, 10% trend** | 12.59% | 12.2% | 0.89 | -14.4% | -20.1% | +0.08 [-0.19, +0.29] | +0.08 [-0.00, +0.16] | yes |
| Gold alone | 10.85% | 15.1% | 0.64 | -20.8% | -24.5% | -0.16 [-0.91, +0.49] | -0.17 [-0.84, +0.49] | no |
| Trend alone | 1.91% | 12.8% | 0.07 | -35.6% | -21.1% | -0.74 [-1.62, +0.07] | -0.74 [-1.52, -0.01] | no |

## Own blend, market-cap weights: 2014-02 to 2026-04

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| SPY | 13.98% | 14.6% | 0.85 | -23.9% | -23.9% | - | - | - |
| Blend alone | 15.42% | 14.8% | 0.93 | -20.4% | -24.2% | +0.08 [-0.14, +0.23] | -0.00 [-0.00, +0.00] | yes |
| 80% blend, 20% cash | 12.76% | 11.9% | 0.93 | -16.4% | -19.5% | +0.08 [-0.14, +0.23] | - | yes |
| 80% blend, 20% gold | 14.83% | 12.7% | 1.02 | -17.8% | -20.8% | +0.17 [-0.09, +0.37] | +0.10 [-0.02, +0.24] | yes |
| 80% blend, 20% trend | 13.05% | 12.0% | 0.94 | -12.8% | -19.7% | +0.09 [-0.20, +0.31] | +0.01 [-0.10, +0.13] | yes |
| **80% blend, 10% gold, 10% trend** | 13.95% | 12.2% | 0.99 | -15.3% | -20.0% | +0.14 [-0.12, +0.33] | +0.07 [-0.02, +0.14] | yes |
| Gold alone | 10.84% | 15.1% | 0.64 | -20.8% | -24.6% | -0.21 [-0.95, +0.42] | -0.28 [-0.94, +0.32] | no |
| Trend alone | 2.36% | 12.8% | 0.10 | -35.6% | -21.1% | -0.74 [-1.61, +0.04] | -0.82 [-1.61, -0.09] | no |

## Library blend, whole span: 1985-01 to 2026-05

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Sharpe vs 80% blend, 20% cash | Goal |
|---|---|---|---|---|---|---|---|---|
| US market | 12.01% | 15.5% | 0.61 | -50.3% | -50.3% | - | - | - |
| Blend alone | 13.11% | 14.6% | 0.71 | -43.4% | -47.8% | +0.10 [-0.03, +0.21] | -0.00 [-0.00, +0.00] | yes |
| 80% blend, 20% cash | 11.25% | 11.7% | 0.71 | -36.0% | -39.9% | +0.10 [-0.03, +0.21] | - | yes |
| 80% blend, 20% gold | 12.04% | 12.1% | 0.74 | -33.6% | -41.2% | +0.13 [-0.00, +0.27] | +0.04 [-0.04, +0.11] | yes |
| 80% blend, 20% trend | 12.75% | 12.0% | 0.80 | -33.4% | -40.9% | +0.19 [+0.04, +0.34] | +0.10 [+0.04, +0.15] | yes |
| **80% blend, 10% gold, 10% trend** | 12.41% | 11.9% | 0.78 | -33.5% | -40.7% | +0.17 [+0.03, +0.31] | +0.07 [+0.03, +0.12] | yes |
| Gold alone | 6.11% | 14.5% | 0.26 | -49.7% | -47.9% | -0.35 [-0.84, +0.11] | -0.45 [-0.93, +0.01] | no |
| Trend alone | 9.91% | 11.3% | 0.62 | -35.6% | -38.6% | +0.01 [-0.48, +0.47] | -0.09 [-0.52, +0.33] | yes |
