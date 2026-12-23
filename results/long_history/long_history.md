# Momentum and low volatility with delisted companies included

Portfolios from the Ken French library (CRSP), after the yearly cost our own
sleeves paid: 1.39% for momentum, 0.58% for low volatility. The protocol was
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
| Momentum | 15.35% | 21.8% | 0.57 | -51.8% | -64.1% | +0.10 [-0.04, +0.25] | higher return than the market |
| Low volatility | 9.49% | 11.7% | 0.46 | -39.6% | -40.3% | -0.00 [-0.19, +0.18] | no |
| Half and half | 12.87% | 14.8% | 0.60 | -43.4% | -48.7% | +0.14 [+0.05, +0.23] | higher return than the market |

## Before 1994: 1963-07 to 1993-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 10.78% | 15.4% | 0.33 | -46.5% | -46.5% | - | - |
| Momentum | 18.64% | 21.0% | 0.62 | -40.8% | -60.2% | +0.29 [+0.12, +0.47] | higher return than the market |
| Low volatility | 10.11% | 11.9% | 0.33 | -39.6% | -36.0% | +0.01 [-0.19, +0.19] | no |
| Half and half | 14.67% | 15.1% | 0.56 | -40.0% | -45.7% | +0.23 [+0.13, +0.35] | higher return than the market |

## 1994-2013: 1994-01 to 2013-12

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 9.41% | 15.6% | 0.48 | -50.3% | -50.3% | - | - |
| Momentum | 11.10% | 22.1% | 0.46 | -51.8% | -64.1% | -0.01 [-0.29, +0.25] | higher return than the market |
| Low volatility | 8.19% | 10.9% | 0.52 | -34.9% | -37.4% | +0.05 [-0.38, +0.46] | Sharpe of the market or better, smaller drawdown |
| Half and half | 10.22% | 14.0% | 0.57 | -43.4% | -46.3% | +0.09 [-0.09, +0.26] | higher return than the market |

## From 2014 on: 2014-01 to 2026-10

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market | Goal |
|---|---|---|---|---|---|---|---|
| US market | 13.20% | 15.0% | 0.78 | -24.8% | -24.8% | - | - |
| Momentum | 14.39% | 23.0% | 0.62 | -31.8% | -36.7% | -0.16 [-0.53, +0.13] | higher return than the market |
| Low volatility | 10.07% | 12.4% | 0.69 | -15.9% | -20.7% | -0.10 [-0.59, +0.29] | no |
| Half and half | 12.83% | 15.0% | 0.76 | -19.4% | -24.8% | -0.02 [-0.29, +0.17] | no |

## Our backtests against the library, 2014-02 to 2024-12

Same months, both after costs. The gap mixes three things: the missing delisted
companies, equal against value weighting, and the different stock universe. It is
not a clean estimate of survivorship bias.

| Portfolio | Return p.a., ours | Library | Sharpe, ours | Library | Correlation |
|---|---|---|---|---|---|
| US market | - | 13.27% | - | 0.79 | - |
| Momentum | 12.13% | 14.20% | 0.57 | 0.69 | 0.88 |
| Low volatility | 10.20% | 12.72% | 0.71 | 0.90 | 0.90 |
| Half and half | 11.49% | 13.79% | 0.68 | 0.85 | 0.91 |
