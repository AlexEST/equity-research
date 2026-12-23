# The return of the index with a smaller drawdown

The protocol was fixed before the first run; see
`scripts/validate_smaller_drawdown.py`. Index: all US stocks, value-weighted,
delisted companies included.

**Index Sharpe or better with a smaller drawdown in all three periods: none.**
**The same, and at most 1% a year less return: none.**

- *Return*, *Sharpe* and *Max DD* show the portfolio, then the index on the same days.
- *Mix DD* is the drawdown of the index + T-bills at the portfolio's volatility.
- *Sharpe difference* has its 95% interval. An interval that contains zero means
  the difference may be noise.

## Before 1994

| Portfolio | From | To | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe difference | Goal | Return close |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend, 10 months | 1927-07 | 1993-12 | 9.42% / 9.96% | 12.2% / 16.9% | 0.50 / 0.43 | -47.1% / -83.9% | -71.9% | +0.07 [-0.13, +0.28] | yes | yes (-0.5%) |
| Volatility target 12% | 1927-07 | 1993-12 | 9.52% / 9.96% | 11.9% / 16.9% | 0.52 / 0.43 | -58.5% / -83.9% | -70.8% | +0.09 [-0.02, +0.20] | yes | yes (-0.4%) |
| Volatility target 16%, up to 150% | 1927-07 | 1993-12 | 11.18% / 9.96% | 17.0% / 16.9% | 0.50 / 0.43 | -71.0% / -83.9% | -84.1% | +0.06 [-0.05, +0.19] | yes | yes (+1.2%) |
| 60/40 | 1962-01 | 1993-12 | 9.44% / 10.33% | 9.0% / 13.1% | 0.35 / 0.34 | -31.9% / -48.2% | -33.3% | +0.01 [-0.11, +0.14] | yes | yes (-0.9%) |
| 90/60 (60/40 at 150%) | 1962-01 | 1993-12 | 10.08% / 10.33% | 13.5% / 13.1% | 0.32 / 0.34 | -48.1% / -48.2% | -49.3% | -0.02 [-0.15, +0.10] | no | yes (-0.2%) |

## 1994-2013

| Portfolio | From | To | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe difference | Goal | Return close |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend, 10 months | 1994-01 | 2013-12 | 10.55% / 9.42% | 12.8% / 19.3% | 0.63 / 0.42 | -21.6% / -54.7% | -39.1% | +0.21 [-0.11, +0.57] | yes | yes (+1.1%) |
| Volatility target 12% | 1994-01 | 2013-12 | 8.98% / 9.42% | 12.2% / 19.3% | 0.53 / 0.42 | -34.4% / -54.7% | -37.6% | +0.12 [-0.05, +0.28] | yes | yes (-0.4%) |
| Volatility target 16%, up to 150% | 1994-01 | 2013-12 | 11.05% / 9.42% | 17.0% / 19.3% | 0.54 / 0.42 | -45.9% / -54.7% | -49.6% | +0.12 [-0.06, +0.29] | yes | yes (+1.6%) |
| 60/40 | 1994-01 | 2013-12 | 8.61% / 9.42% | 11.2% / 19.3% | 0.54 / 0.42 | -30.8% / -54.7% | -34.7% | +0.12 [+0.00, +0.25] | yes | yes (-0.8%) |
| 90/60 (60/40 at 150%) | 1994-01 | 2013-12 | 10.52% / 9.42% | 16.8% / 19.3% | 0.51 / 0.42 | -44.6% / -54.7% | -49.1% | +0.09 [-0.03, +0.22] | yes | yes (+1.1%) |

## From 2014 on

| Portfolio | From | To | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe difference | Goal | Return close |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend, 10 months | 2014-01 | 2026-10 | 8.60% / 13.21% | 12.6% / 17.7% | 0.57 / 0.69 | -21.8% / -34.3% | -25.3% | -0.12 [-0.51, +0.28] | no | no (-4.6%) |
| Volatility target 12% | 2014-01 | 2026-10 | 9.68% / 13.21% | 12.5% / 17.7% | 0.65 / 0.69 | -21.6% / -34.3% | -25.2% | -0.03 [-0.21, +0.14] | no | no (-3.5%) |
| Volatility target 16%, up to 150% | 2014-01 | 2026-10 | 12.07% / 13.21% | 17.7% / 17.7% | 0.63 / 0.69 | -28.2% / -34.3% | -34.3% | -0.06 [-0.26, +0.13] | no | no (-1.1%) |
| 60/40 | 2014-01 | 2026-10 | 8.88% / 13.21% | 10.5% / 17.7% | 0.69 / 0.69 | -22.0% / -34.3% | -21.4% | -0.00 [-0.15, +0.15] | no | no (-4.3%) |
| 90/60 (60/40 at 150%) | 2014-01 | 2026-10 | 11.53% / 13.21% | 15.7% / 17.7% | 0.65 / 0.69 | -32.2% / -34.3% | -31.0% | -0.03 [-0.19, +0.12] | no | no (-1.7%) |

## Whole history

Added after the first run; not part of the test.

| Portfolio | From | To | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe difference | Goal | Return close |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend, 10 months | 1927-07 | 2026-10 | 9.54% / 10.27% | 12.4% / 17.5% | 0.54 / 0.46 | -47.1% / -83.9% | -71.0% | +0.07 [-0.09, +0.24] | yes | yes (-0.7%) |
| Volatility target 12% | 1927-07 | 2026-10 | 9.43% / 10.27% | 12.1% / 17.5% | 0.54 / 0.46 | -58.5% / -83.9% | -69.9% | +0.08 [-0.01, +0.16] | yes | yes (-0.8%) |
| Volatility target 16%, up to 150% | 1927-07 | 2026-10 | 11.27% / 10.27% | 17.1% / 17.5% | 0.52 / 0.46 | -71.0% / -83.9% | -83.1% | +0.06 [-0.03, +0.15] | yes | yes (+1.0%) |
| 60/40 | 1962-01 | 2026-10 | 9.07% / 10.61% | 10.0% / 16.1% | 0.49 / 0.44 | -31.9% / -54.7% | -36.8% | +0.05 [-0.03, +0.12] | yes | no (-1.5%) |
| 90/60 (60/40 at 150%) | 1962-01 | 2026-10 | 10.50% / 10.61% | 15.0% / 16.1% | 0.45 / 0.44 | -48.1% / -54.7% | -51.7% | +0.01 [-0.06, +0.09] | yes | yes (-0.1%) |

## The index with T-bills

Added after the first run; not part of the test. Return a year and max drawdown.
The Sharpe is the index's own at every share.

| Index share | Before 1994 | 1994-2013 | From 2014 on |
|---|---|---|---|
| 100% | 9.96%, -83.9% | 9.42%, -54.7% | 13.21%, -34.3% |
| 90% | 9.46%, -80.3% | 8.93%, -50.4% | 12.18%, -31.2% |
| 80% | 8.93%, -75.9% | 8.40%, -45.8% | 11.13%, -28.1% |
| 70% | 8.37%, -70.6% | 7.83%, -40.9% | 10.05%, -24.9% |
| 60% | 7.79%, -64.3% | 7.22%, -35.7% | 8.94%, -21.6% |
