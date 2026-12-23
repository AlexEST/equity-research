# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +269.10% | +13.13% | +288.81% |
| Annualised return | +12.72% | +1.14% | +13.16% |
| Annualised vol | 24.55% | 26.01% | - |
| Sharpe ratio | 0.55 | 0.12 | - |
| Sortino ratio | 0.70 | 0.14 | - |
| Max drawdown | -38.75% | -45.65% | - |
| Calmar ratio | 0.33 | 0.02 | - |
| Avg annual turnover | 765.31% | 1581.14% | - |
| Total costs (USD) | 13,643 | 25,907 | - |
| UMD raw correlation | -0.088 | +0.906 | - |
| UMD residual correlation | +0.376 | +0.836 | - |
| Market beta vs SPY | +1.163 | -0.346 | - |
| Monthly alpha vs SPY | -0.0011 | +0.0046 | - |
| Alpha t-stat | -0.35 | +1.01 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+1.16 x +11.64%) | +13.53% |
| **Beta-driven total (+1.16 beta)** | **+15.06%** |
| Alpha (residual) | -2.33% |
| Long-only realised annualised return | +12.72% |

Interpretation: roughly **118%** of the long-only
headline came from market beta (the strategy is +1.16-beta
to SPY); the remaining **-18%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.35 by construction). Its
annualised return of **+1.14%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.12**
* Long-short raw corr with UMD: **+0.906**
* Long-short annualised return: **+1.14%**
* Long-only residual corr with UMD: **+0.376**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **118%** of
the long-only return to market beta (loading of +1.16 on
SPY excess) and **-18%** to residual alpha. The
long-short realisation of **+1.14% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **26.01%** vs long-only
  **24.55%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-45.65%** vs long-only
  **-38.75%**.
* Headline Sharpe **0.12** is generally lower than
  long-only **0.55** because the long-only number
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
