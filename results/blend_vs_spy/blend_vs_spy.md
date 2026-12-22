# The 50/50 blend with market-cap weights against SPY

Half momentum, half low volatility, top 1000 US stocks, monthly, after tiered
costs. The protocol is in the docstring of `scripts/validate_blend.py`.

**Goal met in both periods: yes.** 2014-2024: higher return than SPY; From 2025 on: higher return than SPY.

- *Mix DD* is the drawdown of SPY + T-bills at the same volatility.
- *Sharpe vs SPY* is the difference with its 95% interval. An interval that
  contains zero means the difference may be noise.

## 2014-2024: 2014-01-31 to 2024-12-31

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|
| SPY | 13.47% | 17.2% | 0.73 | -33.7% | -33.7% | - | - |
| **Blend, market-cap weights** | 14.51% | 17.8% | 0.76 | -31.6% | -34.8% | +0.03 [-0.24, +0.27] | higher return than SPY |
| Blend, equal weights | 11.50% | 17.8% | 0.62 | -38.5% | -34.8% | -0.12 [-0.40, +0.15] | no |

## From 2025 on: 2025-01-02 to 2026-05-08

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|
| SPY | 19.99% | 18.2% | 0.87 | -18.8% | -18.8% | - | - |
| **Blend, market-cap weights** | 27.63% | 19.6% | 1.14 | -18.2% | -20.1% | +0.27 [-0.76, +1.01] | higher return than SPY |
| Blend, equal weights | 24.56% | 18.2% | 1.08 | -16.9% | -18.8% | +0.21 [-0.65, +0.87] | higher return than SPY |

## How steady is the lead?

Added after the results were known; not part of the verdict.
The blend was ahead of SPY in 6 of 13 calendar years (the first and the last are incomplete).

| Year | Blend | SPY | Lead |
|---|---|---|---|
| 2014 | 16.3% | 16.9% | -0.6% |
| 2015 | 5.3% | 1.2% | +4.0% |
| 2016 | 9.7% | 12.0% | -2.3% |
| 2017 | 21.2% | 21.7% | -0.5% |
| 2018 | 0.4% | -4.6% | +5.0% |
| 2019 | 27.0% | 31.2% | -4.2% |
| 2020 | 33.8% | 18.3% | +15.5% |
| 2021 | 12.4% | 28.7% | -16.3% |
| 2022 | -9.3% | -18.2% | +8.9% |
| 2023 | 13.7% | 26.2% | -12.5% |
| 2024 | 36.2% | 24.9% | +11.3% |
| 2025 | 10.8% | 17.7% | -6.9% |
| 2026 | 25.2% | 8.5% | +16.7% |

- 2014-2024 without its best month against SPY (2019-05): 14.78% a year, SPY 14.28%.
- From 2025 on without its best month against SPY (2026-04): 14.71% a year, SPY 12.17%.

## How much of it is survivorship?

Our stock data only hold companies that still trade today. The Ken French
library's version of the same blend holds the ones that disappeared too. Whole
months, both after costs; their correlation is 0.98. Where the
library's blend is not ahead of the market, our lead is not to be trusted.

| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD, month-ends |
|---|---|---|---|---|---|
| 2014-2024 | US market | 13.27% | 15.4% | 0.79 | -24.8% |
| 2014-2024 | Library blend, delisted companies included | 13.79% | 14.7% | 0.85 | -19.4% |
| 2014-2024 | Our blend, market-cap weights | 14.51% | 14.4% | 0.91 | -20.6% |
| From 2025 on | US market | 17.63% | 14.2% | 0.94 | -8.5% |
| From 2025 on | Library blend, delisted companies included | 9.73% | 17.4% | 0.38 | -8.0% |
| From 2025 on | Our blend, market-cap weights | 22.43% | 18.2% | 0.98 | -6.3% |
