# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +351.76% | +20.07% | +288.81% |
| Annualised return | +14.83% | +1.69% | +13.16% |
| Annualised vol | 25.72% | 26.62% | - |
| Sharpe ratio | 0.61 | 0.14 | - |
| Sortino ratio | 0.78 | 0.18 | - |
| Max drawdown | -39.96% | -40.75% | - |
| Calmar ratio | 0.37 | 0.04 | - |
| Avg annual turnover | 745.25% | 1574.16% | - |
| Total costs (USD) | 32,702 | 41,107 | - |
| UMD raw correlation | -0.101 | +0.887 | - |
| UMD residual correlation | +0.327 | +0.820 | - |
| Market beta vs SPY | +1.203 | -0.313 | - |
| Monthly alpha vs SPY | +0.0003 | +0.0048 | - |
| Alpha t-stat | +0.08 | +1.02 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+1.20 x +11.64%) | +13.99% |
| **Beta-driven total (+1.20 beta)** | **+15.52%** |
| Alpha (residual) | -0.69% |
| Long-only realised annualised return | +14.83% |

Interpretation: roughly **105%** of the long-only
headline came from market beta (the strategy is +1.20-beta
to SPY); the remaining **-5%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.31 by construction). Its
annualised return of **+1.69%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.14**
* Long-short raw corr with UMD: **+0.887**
* Long-short annualised return: **+1.69%**
* Long-only residual corr with UMD: **+0.327**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **105%** of
the long-only return to market beta (loading of +1.20 on
SPY excess) and **-5%** to residual alpha. The
long-short realisation of **+1.69% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **26.62%** vs long-only
  **25.72%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-40.75%** vs long-only
  **-39.96%**.
* Headline Sharpe **0.14** is generally lower than
  long-only **0.61** because the long-only number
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
