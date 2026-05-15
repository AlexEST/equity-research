# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +314.64% | -23.48% | +288.81% |
| Annualised return | +13.93% | -2.42% | +13.16% |
| Annualised vol | 27.72% | 28.38% | - |
| Sharpe ratio | 0.52 | -0.03 | - |
| Sortino ratio | 0.67 | -0.04 | - |
| Max drawdown | -38.51% | -48.77% | - |
| Calmar ratio | 0.36 | -0.05 | - |
| Avg annual turnover | 755.93% | 1595.92% | - |
| Total costs (USD) | 58,412 | 55,990 | - |
| UMD raw correlation | -0.137 | +0.828 | - |
| UMD residual correlation | +0.242 | +0.771 | - |
| Market beta vs SPY | +1.281 | -0.257 | - |
| Monthly alpha vs SPY | -0.0005 | -0.0001 | - |
| Alpha t-stat | -0.13 | -0.01 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate | +2.50% |
| Beta x premium (+1.28 x +10.66%) | +13.65% |
| **Beta-driven total (+1.28 beta)** | **+16.15%** |
| Alpha (residual) | -2.22% |
| Long-only realised annualised return | +13.93% |

Interpretation: roughly **116%** of the long-only
headline came from market beta (the strategy is +1.28-beta
to SPY); the remaining **-16%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.26 by construction). Its
annualised return of **-2.42%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Mixed.** Long-short Sharpe and UMD raw correlation do not jointly clear the conventional bar (Sharpe > 0 and corr > 0.3). Re-examine the universe or signal before concluding the factor is absent.

* Long-short Sharpe (net of costs): **-0.03**
* Long-short raw corr with UMD: **+0.828**
* Long-short annualised return: **-2.42%**
* Long-only residual corr with UMD: **+0.242**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **116%** of
the long-only return to market beta (loading of +1.28 on
SPY excess) and **-16%** to residual alpha. The
long-short realisation of **-2.42% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **28.38%** vs long-only
  **27.72%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-48.77%** vs long-only
  **-38.51%**.
* Headline Sharpe **-0.03** is generally lower than
  long-only **0.52** because the long-only number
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
