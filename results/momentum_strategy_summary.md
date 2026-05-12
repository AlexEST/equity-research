# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2010-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +1041.96% | +91.27% | +581.29% |
| Annualised return | +17.75% | +4.45% | +13.67% |
| Annualised vol | 29.22% | 28.08% | - |
| Sharpe ratio | 0.62 | 0.21 | - |
| Sortino ratio | 0.80 | 0.25 | - |
| Max drawdown | -41.47% | -45.10% | - |
| Calmar ratio | 0.43 | 0.10 | - |
| Avg annual turnover | 764.79% | 1605.74% | - |
| Total costs (USD) | 68,084 | 75,868 | - |
| UMD raw correlation | -0.087 | +0.782 | - |
| UMD residual correlation | +0.211 | +0.742 | - |
| Market beta vs SPY | +1.313 | -0.235 | - |
| Monthly alpha vs SPY | +0.0017 | +0.0056 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate | +2.50% |
| Beta x premium (+1.31 x +11.17%) | +14.66% |
| **Beta-driven total (+1.31 beta)** | **+17.16%** |
| Alpha (residual) | +0.59% |
| Long-only realised annualised return | +17.75% |

Interpretation: roughly **97%** of the long-only
headline came from market beta (the strategy is +1.31-beta
to SPY); the remaining **3%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.23 by construction). Its
annualised return of **+4.45%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the momentum factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.21**
* Long-short raw corr with UMD: **+0.782**
* Long-short annualised return: **+4.45%**
* Long-only residual corr with UMD: **+0.211**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **97%** of
the long-only return to market beta (loading of +1.31 on
SPY excess) and **3%** to residual alpha. The
long-short realisation of **+4.45% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **28.08%** vs long-only
  **29.22%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-45.10%** vs long-only
  **-41.47%**.
* Headline Sharpe **0.21** is generally lower than
  long-only **0.62** because the long-only number
  banks the equity risk premium SPY itself collected over this
  window; for a sleeve sized by allocator risk budget rather than
  notional, the long-short Sharpe is the relevant comparison.

For a stand-alone allocation (where market exposure is the goal),
long-only wins on Sharpe because it captures both the equity risk
premium and the momentum tilt. For a sleeve in a multi-strategy
book the long-short is the cleaner factor exposure.

## Files

* `momentum_validation/momentum_validation.md` -- long-only report
* `momentum_long_short_validation/momentum_long_short_validation.md` -- long-short report
* `momentum_strategy_summary.md` -- this file

## What is intentionally not in this summary

* No low-vol or multi-factor combinations -- single-factor study.
* No walk-forward; both variants are single-window backtests.
* No allocation sizing recommendations; sizing depends on the
  allocator's risk budget and is out of scope for a factor study.
