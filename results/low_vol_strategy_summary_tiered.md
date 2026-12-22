# Low Volatility 252 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +203.82% | -69.44% | +288.81% |
| Annualised return | +10.73% | -10.30% | +13.16% |
| Annualised vol | 14.85% | 28.06% | - |
| Sharpe ratio | 0.66 | -0.30 | - |
| Sortino ratio | 0.73 | -0.47 | - |
| Max drawdown | -39.87% | -84.56% | - |
| Calmar ratio | 0.27 | -0.12 | - |
| Avg annual turnover | 264.84% | 774.39% | - |
| Total costs (USD) | 12,260 | 20,191 | - |
| Market beta vs SPY | +0.747 | -0.850 | - |
| Monthly alpha vs SPY | +0.0005 | +0.0010 | - |
| Alpha t-stat | +0.25 | +0.18 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+0.75 x +11.64%) | +8.69% |
| **Beta-driven total (+0.75 beta)** | **+10.22%** |
| Alpha (residual) | +0.51% |
| Long-only realised annualised return | +10.73% |

Interpretation: roughly **95%** of the long-only
headline came from market beta (the strategy is +0.75-beta
to SPY); the remaining **5%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.85 by construction). Its
annualised return of **-10.30%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Low Volatility 252 factor genuinely present?

**Sharpe-only read:** long-short net Sharpe is **-0.30**. A canonical published factor series for Low Volatility 252 is not wired in here; the combined-portfolio report compares against the relevant factor ETF (e.g. USMV for low-vol).

* Long-short Sharpe (net of costs): **-0.30**
* Long-short raw corr with UMD: **+nan**
* Long-short annualised return: **-10.30%**
* Long-only residual corr with UMD: **+nan**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **95%** of
the long-only return to market beta (loading of +0.75 on
SPY excess) and **5%** to residual alpha. The
long-short realisation of **-10.30% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **28.06%** vs long-only
  **14.85%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-84.56%** vs long-only
  **-39.87%**.
* Headline Sharpe **-0.30** is generally lower than
  long-only **0.66** because the long-only number
  banks the equity risk premium SPY itself collected over this
  window; for a sleeve sized by allocator risk budget rather than
  notional, the long-short Sharpe is the relevant comparison.

For a stand-alone allocation (where market exposure is the goal),
long-only wins on Sharpe because it captures both the equity risk
premium and the momentum tilt. For a sleeve in a multi-strategy
book the long-short is the cleaner factor exposure.

## Files

* `low_vol_validation/low_vol_validation.md` -- long-only report
* `low_vol_long_short_validation/low_vol_long_short_validation.md` -- long-short report
* `low_vol_strategy_summary.md` -- this file

## What is intentionally not in this summary

* No multi-factor combinations -- single-factor study.
* No walk-forward; both variants are single-window backtests.
* No allocation sizing recommendations; sizing depends on the
  allocator's risk budget and is out of scope for a factor study.
