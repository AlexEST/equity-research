# Momentum and low volatility with delisted companies included

Portfolios from the Ken French library (CRSP), after the yearly cost our own
sleeves paid: 1.95% for momentum, 0.85% for low volatility. The protocol was
fixed before the first run; see `scripts/validate_long_history.py`.

**Passed (goal met over the whole history and from 2014 on): Momentum.**

- *Mix DD* is the drawdown of the market + T-bills at the same volatility.
- *Sharpe vs market* is the difference with its 95% interval. An interval that
  contains zero means the difference may be noise.
- Drawdowns are measured on month-ends.

## Whole history: 1963-07 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 10.83% | 15.4% | 0.46 | -50.3% | -50.3% | - | - |
| Momentum | 14.71% | 21.8% | 0.54 | -52.1% | -64.1% | +0.08 [-0.07, +0.22] | higher return than the market |
| Low volatility | 9.20% | 11.7% | 0.44 | -39.9% | -40.3% | -0.02 [-0.21, +0.16] | no |
| Half and half | 12.41% | 14.8% | 0.57 | -43.7% | -48.7% | +0.11 [+0.02, +0.20] | higher return than the market |

## Before 1994: 1963-07 to 1993-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 10.78% | 15.4% | 0.33 | -46.5% | -46.5% | - | - |
| Momentum | 17.99% | 21.0% | 0.59 | -41.4% | -60.2% | +0.26 [+0.09, +0.44] | higher return than the market |
| Low volatility | 9.82% | 11.9% | 0.31 | -39.9% | -36.0% | -0.02 [-0.21, +0.17] | no |
| Half and half | 14.20% | 15.1% | 0.53 | -40.4% | -45.7% | +0.21 [+0.10, +0.32] | higher return than the market |

## 1994-2013: 1994-01 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 9.41% | 15.6% | 0.48 | -50.3% | -50.3% | - | - |
| Momentum | 10.49% | 22.1% | 0.44 | -52.1% | -64.1% | -0.04 [-0.32, +0.23] | higher return than the market |
| Low volatility | 7.90% | 10.9% | 0.50 | -35.2% | -37.4% | +0.02 [-0.40, +0.43] | Sharpe of the market or better, smaller drawdown |
| Half and half | 9.76% | 14.0% | 0.54 | -43.7% | -46.3% | +0.06 [-0.13, +0.23] | higher return than the market |

## From 2014 on: 2014-01 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 13.20% | 15.0% | 0.78 | -24.8% | -24.8% | - | - |
| Momentum | 13.76% | 23.0% | 0.60 | -32.1% | -36.7% | -0.19 [-0.55, +0.10] | higher return than the market |
| Low volatility | 9.77% | 12.4% | 0.66 | -16.2% | -20.7% | -0.12 [-0.62, +0.27] | no |
| Half and half | 12.37% | 15.0% | 0.73 | -19.7% | -24.8% | -0.05 [-0.32, +0.15] | no |

## Our backtests against the library, 2014-02 to 2024-12

Same months, both after costs. The gap mixes three things: the missing delisted
companies, equal against value weighting, and the different stock universe. It is
not a clean estimate of survivorship bias.

| Portfolio | Return p.a., ours | Library | Sharpe, ours | Library | Correlation |
|---|---|---|---|---|---|
| US market | - | 13.27% | - | 0.79 | - |
| Momentum | 12.44% | 13.57% | 0.58 | 0.66 | 0.88 |
| Low volatility | 10.08% | 12.42% | 0.70 | 0.88 | 0.90 |
| Half and half | 11.62% | 13.33% | 0.68 | 0.82 | 0.91 |
