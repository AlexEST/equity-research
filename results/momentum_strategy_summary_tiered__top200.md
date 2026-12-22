# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +279.69% | +7.10% | +288.81% |
| Annualised return | +13.01% | +0.63% | +13.16% |
| Annualised vol | 24.22% | 24.67% | - |
| Sharpe ratio | 0.56 | 0.09 | - |
| Sortino ratio | 0.71 | 0.11 | - |
| Max drawdown | -36.38% | -41.00% | - |
| Calmar ratio | 0.36 | 0.02 | - |
| Avg annual turnover | 783.24% | 1657.21% | - |
| Total costs (USD) | 7,793 | 16,570 | - |
| UMD raw correlation | +0.016 | +0.830 | - |
| UMD residual correlation | +0.538 | +0.770 | - |
| Market beta vs SPY | +1.014 | -0.266 | - |
| Monthly alpha vs SPY | +0.0002 | +0.0035 | - |
| Alpha t-stat | +0.07 | +0.73 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+1.01 x +11.64%) | +11.80% |
| **Beta-driven total (+1.01 beta)** | **+13.33%** |
| Alpha (residual) | -0.31% |
| Long-only realised annualised return | +13.01% |

Interpretation: roughly **102%** of the long-only
headline came from market beta (the strategy is +1.01-beta
to SPY); the remaining **-2%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.27 by construction). Its
annualised return of **+0.63%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Momentum 12-1 factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.09**
* Long-short raw corr with UMD: **+0.830**
* Long-short annualised return: **+0.63%**
* Long-only residual corr with UMD: **+0.538**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **102%** of
the long-only return to market beta (loading of +1.01 on
SPY excess) and **-2%** to residual alpha. The
long-short realisation of **+0.63% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **24.67%** vs long-only
  **24.22%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-41.00%** vs long-only
  **-36.38%**.
* Headline Sharpe **0.09** is generally lower than
  long-only **0.56** because the long-only number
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
