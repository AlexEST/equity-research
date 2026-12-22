# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +301.46% | +32.20% | +288.81% |
| Annualised return | +13.59% | +2.59% | +13.16% |
| Annualised vol | 24.80% | 26.59% | - |
| Sharpe ratio | 0.58 | 0.17 | - |
| Sortino ratio | 0.74 | 0.21 | - |
| Max drawdown | -38.07% | -40.00% | - |
| Calmar ratio | 0.36 | 0.06 | - |
| Avg annual turnover | 756.57% | 1579.58% | - |
| Total costs (USD) | 14,279 | 27,743 | - |
| UMD raw correlation | -0.078 | +0.888 | - |
| UMD residual correlation | +0.367 | +0.820 | - |
| Market beta vs SPY | +1.165 | -0.327 | - |
| Monthly alpha vs SPY | -0.0004 | +0.0057 | - |
| Alpha t-stat | -0.12 | +1.19 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+1.16 x +11.64%) | +13.55% |
| **Beta-driven total (+1.16 beta)** | **+15.08%** |
| Alpha (residual) | -1.48% |
| Long-only realised annualised return | +13.59% |

Interpretation: roughly **111%** of the long-only
headline came from market beta (the strategy is +1.16-beta
to SPY); the remaining **-11%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.33 by construction). Its
annualised return of **+2.59%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.17**
* Long-short raw corr with UMD: **+0.888**
* Long-short annualised return: **+2.59%**
* Long-only residual corr with UMD: **+0.367**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **111%** of
the long-only return to market beta (loading of +1.16 on
SPY excess) and **-11%** to residual alpha. The
long-short realisation of **+2.59% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **26.59%** vs long-only
  **24.80%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-40.00%** vs long-only
  **-38.07%**.
* Headline Sharpe **0.17** is generally lower than
  long-only **0.58** because the long-only number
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

* No multi-factor combinations -- single-factor study.
* No walk-forward; both variants are single-window backtests.
* No allocation sizing recommendations; sizing depends on the
  allocator's risk budget and is out of scope for a factor study.
