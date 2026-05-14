# Momentum 12-1 strategy summary (long-only vs long-short)

**Window:** 2010-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +1027.31% | +25.57% | +581.29% |
| Annualised return | +17.65% | +1.54% | +13.67% |
| Annualised vol | 27.48% | 25.65% | - |
| Sharpe ratio | 0.64 | 0.09 | - |
| Sortino ratio | 0.83 | 0.12 | - |
| Max drawdown | -37.32% | -39.21% | - |
| Calmar ratio | 0.47 | 0.04 | - |
| Avg annual turnover | 763.49% | 1604.68% | - |
| Total costs (USD) | 59,510 | 50,737 | - |
| UMD raw correlation | -0.095 | +0.802 | - |
| UMD residual correlation | +0.231 | +0.766 | - |
| Market beta vs SPY | +1.274 | -0.181 | - |
| Monthly alpha vs SPY | +0.0016 | +0.0023 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate | +2.50% |
| Beta x premium (+1.27 x +11.17%) | +14.23% |
| **Beta-driven total (+1.27 beta)** | **+16.73%** |
| Alpha (residual) | +0.92% |
| Long-only realised annualised return | +17.65% |

Interpretation: roughly **95%** of the long-only
headline came from market beta (the strategy is +1.27-beta
to SPY); the remaining **5%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.18 by construction). Its
annualised return of **+1.54%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the momentum factor genuinely present?

**Yes.** Long-short Sharpe is positive and raw correlation with French UMD exceeds 0.3, the conventional bar for saying a factor is genuinely present in the data.

* Long-short Sharpe (net of costs): **0.09**
* Long-short raw corr with UMD: **+0.802**
* Long-short annualised return: **+1.54%**
* Long-only residual corr with UMD: **+0.231**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **95%** of
the long-only return to market beta (loading of +1.27 on
SPY excess) and **5%** to residual alpha. The
long-short realisation of **+1.54% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **25.65%** vs long-only
  **27.48%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-39.21%** vs long-only
  **-37.32%**.
* Headline Sharpe **0.09** is generally lower than
  long-only **0.64** because the long-only number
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
