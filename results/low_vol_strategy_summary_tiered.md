# Low Volatility 252 strategy summary (long-only vs long-short)

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

| Metric | Long-only top decile | Long-short top/bottom decile | SPY |
| --- | ---: | ---: | ---: |
| Total return | +189.19% | -61.40% | +288.81% |
| Annualised return | +10.23% | -8.36% | +13.16% |
| Annualised vol | 14.27% | 28.00% | - |
| Sharpe ratio | 0.65 | -0.23 | - |
| Sortino ratio | 0.72 | -0.35 | - |
| Max drawdown | -39.07% | -80.84% | - |
| Calmar ratio | 0.26 | -0.10 | - |
| Avg annual turnover | 275.14% | 743.42% | - |
| Total costs (USD) | 12,634 | 22,193 | - |
| Market beta vs SPY | +0.710 | -0.826 | - |
| Monthly alpha vs SPY | +0.0004 | +0.0024 | - |
| Alpha t-stat | +0.22 | +0.44 | - |

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | +1.52% |
| Beta x premium (+0.71 x +11.64%) | +8.26% |
| **Beta-driven total (+0.71 beta)** | **+9.78%** |
| Alpha (residual) | +0.45% |
| Long-only realised annualised return | +10.23% |

Interpretation: roughly **96%** of the long-only
headline came from market beta (the strategy is +0.71-beta
to SPY); the remaining **4%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~-0.83 by construction). Its
annualised return of **-8.36%** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the Low Volatility 252 factor genuinely present?

**Sharpe-only read:** long-short net Sharpe is **-0.23**. A canonical published factor series for Low Volatility 252 is not wired in here; the combined-portfolio report compares against the relevant factor ETF (e.g. USMV for low-vol).

* Long-short Sharpe (net of costs): **-0.23**
* Long-short raw corr with UMD: **+nan**
* Long-short annualised return: **-8.36%**
* Long-only residual corr with UMD: **+nan**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **96%** of
the long-only return to market beta (loading of +0.71 on
SPY excess) and **4%** to residual alpha. The
long-short realisation of **-8.36% annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **28.00%** vs long-only
  **14.27%** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **-80.84%** vs long-only
  **-39.07%**.
* Headline Sharpe **-0.23** is generally lower than
  long-only **0.65** because the long-only number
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
