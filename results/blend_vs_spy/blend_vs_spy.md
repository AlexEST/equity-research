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
| **Blend, market-cap weights** | 14.63% | 17.8% | 0.77 | -31.5% | -34.8% | +0.04 [-0.23, +0.27] | higher return than SPY |
| Blend, equal weights | 11.49% | 17.8% | 0.61 | -38.4% | -34.8% | -0.12 [-0.39, +0.15] | no |

## From 2025 on: 2025-01-02 to 2026-05-08

| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |
|---|---|---|---|---|---|---|---|
| SPY | 19.99% | 18.2% | 0.87 | -18.8% | -18.8% | - | - |
| **Blend, market-cap weights** | 27.34% | 19.6% | 1.13 | -18.2% | -20.1% | +0.25 [-0.78, +1.01] | higher return than SPY |
| Blend, equal weights | 24.70% | 18.2% | 1.08 | -16.9% | -18.8% | +0.21 [-0.66, +0.88] | higher return than SPY |

## How steady is the lead?

Added after the results were known; not part of the verdict.
The blend was ahead of SPY in 6 of 13 calendar years (the first and the last are incomplete).

| Year | Blend | SPY | Lead |
|---|---|---|---|
| 2014 | 16.8% | 16.9% | -0.2% |
| 2015 | 5.9% | 1.2% | +4.7% |
| 2016 | 9.9% | 12.0% | -2.1% |
| 2017 | 20.9% | 21.7% | -0.8% |
| 2018 | 0.5% | -4.6% | +5.1% |
| 2019 | 27.1% | 31.2% | -4.1% |
| 2020 | 33.8% | 18.3% | +15.5% |
| 2021 | 12.1% | 28.7% | -16.6% |
| 2022 | -8.8% | -18.2% | +9.4% |
| 2023 | 13.7% | 26.2% | -12.5% |
| 2024 | 35.8% | 24.9% | +10.9% |
| 2025 | 10.3% | 17.7% | -7.4% |
| 2026 | 25.3% | 8.5% | +16.9% |

- 2014-2024 without its best month against SPY (2019-05): 14.90% a year, SPY 14.28%.
- From 2025 on without its best month against SPY (2026-04): 14.46% a year, SPY 12.17%.

## How much of it is survivorship?

Our stock data only hold companies that still trade today. The Ken French
library's version of the same blend holds the ones that disappeared too. Whole
months, both after costs; their correlation is 0.98. Where the
library's blend is not ahead of the market, our lead is not to be trusted.

| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD, month-ends |
|---|---|---|---|---|---|
| 2014-2024 | US market | 13.27% | 15.4% | 0.79 | -24.8% |
| 2014-2024 | Library blend, delisted companies included | 13.79% | 14.7% | 0.85 | -19.4% |
| 2014-2024 | Our blend, market-cap weights | 14.62% | 14.4% | 0.92 | -20.4% |
| From 2025 on | US market | 17.63% | 14.2% | 0.94 | -8.5% |
| From 2025 on | Library blend, delisted companies included | 9.73% | 17.4% | 0.38 | -8.0% |
| From 2025 on | Our blend, market-cap weights | 22.15% | 18.1% | 0.97 | -6.3% |
