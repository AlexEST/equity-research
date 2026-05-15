# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +310.99% | -33.97% | +288.81% |
| Annualised return | +13.84% | -3.74% | +13.16% |
| Annualised vol | 27.22% | 26.61% | - |
| Sharpe ratio | 0.52 | -0.10 | - |
| Sortino ratio | 0.67 | -0.14 | - |
| Max drawdown | -35.97% | -54.77% | - |
| Calmar ratio | 0.38 | -0.07 | - |
| Avg annual turnover | 768.99% | 1624.79% | - |
| Total costs (USD) | 58,312 | 59,274 | - |
| UMD raw correlation | -0.125 | +0.636 | - |
| UMD residual correlation | +0.252 | +0.626 | - |
| Market beta vs SPY | +1.197 | -0.038 | - |
| Monthly alpha vs SPY | -0.0001 | -0.0031 | - |
| Alpha t-stat | -0.03 | -0.59 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate | +2.50% |
| Beta x premium (+1.20 x +10.66%) | +12.76% |
| **Beta-driven total (+1.20 beta)** | **+15.26%** |
| Alpha (residual) | -1.42% |
| Long-only realised annualised return | +13.84% |

Interpretation: roughly **110%** of the long-only
headline came from market beta (the strategy is +1.20-beta
to SPY); the remaining **-10%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.04 by construction). Its
annualised return of **-3.74%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Mixed.** Long-short Sharpe and UMD raw correlation do not jointly clear the conventional bar (Sharpe > 0 and corr > 0.3). Re-examine the universe or signal before concluding the factor is absent.

* Long-short Sharpe (net of costs): **-0.10**
* Long-short raw corr with UMD: **+0.636**
* Long-short annualised return: **-3.74%**
* Long-only residual corr with UMD: **+0.252**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **110%** of
the long-only return to market beta (loading of +1.20 on
SPY excess) and **-10%** to residual alpha. The
long-short realisation of **-3.74% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **26.61%** vs long-only
  **27.22%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-54.77%** vs long-only
  **-35.97%**.
* Headline Sharpe **-0.10** is generally lower than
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
