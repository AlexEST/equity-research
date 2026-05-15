# Step 2 decision: realistic costs + large-cap segment

**Final check on the step-1 finding** that retail-scale momentum and
low-vol sleeves do not beat factor ETFs after flat 10-bps transaction
costs. This document records the result of two follow-up tests the
user named explicitly:

1. **mcap-tiered cost model** — replace the flat 10 bps round-trip
   with the user-spec tier table (6 / 10 / 20 / 30 bps for the
   >$50B / $10B-$50B / $2B-$10B / $1B-$2B buckets). Rerun the three
   2014-2024 top-1000 strategies (momentum LO, low-vol LO,
   combined 50/50) and compare to their flat-cost baselines.
2. **Large-cap-only momentum** — run momentum 12-1 LO on a
   restricted top-200 universe (where the cost tier averages 6-10
   bps, well below the flat assumption). Check whether a tradeable
   edge exists on large caps that the flat assumption was masking.

The decision criterion the user named:

> with realistic per-stock costs, does any variant (combined,
> large-cap momentum) beat SPY and MTUM on a risk-adjusted basis
> with statistically non-zero alpha?

The answer is **no for every variant tested**. The detail follows.

## How the test was instrumented

* New :class:`MCapTieredCostModel` in
  ``src/equity_research/backtester/costs.py`` — same contract as the
  flat :class:`TransactionCostModel`, plus an as-of-date param so
  spread can be priced per-issuer per-rebalance using the tier table.
* New :class:`MCapPanel` in
  ``src/equity_research/data/factors/mcap_panel.py`` — joins
  ``fundamentals_facts`` (EDGAR-backfilled ``shares_outstanding``)
  with raw ``close`` from the parquet store into a dense
  ``date x security_id -> mcap`` panel. Forward-fills shares
  between quarterly filings, same convention as the universe
  builder's mcap floor.
* CLI plumbing on ``validate_factor.py`` and ``validate_combined.py``:
  ``--cost-model {flat, tiered}``, ``--max-universe-size N``,
  ``--min-market-cap X``. The output directory is suffixed with the
  non-default knobs (``_tiered``, ``_top200``) so flat-cost / top-1000
  baselines in git history are never silently overwritten.
* All reports now carry the CAPM alpha t-stat and the 95% CI for
  the annualised alpha alongside the monthly alpha point estimate.

## Headline numbers

All single-window backtests, 2014-2024, monthly rebalance, top-1000
by mcap (top-200 for the last row), default $1B mcap floor, 10%
Russell-style buffer band. RF is the project's 2.5% flat fallback.

### Sharpe + costs

| Strategy | Cost model | Annualised | Sharpe | Vol | Max DD | Total costs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| **Momentum LO top-1000** | flat 10 bps | +15.02% | 0.55 | 27.69% | -37.96% | $24,271 |
| Momentum LO top-1000 | tiered | +13.93% | 0.52 | 27.72% | -38.51% | $58,412 |
| **Low-vol LO top-1000** | flat 10 bps | +10.98% | 0.58 | 15.94% | -40.95% | $9,673 |
| Low-vol LO top-1000 | tiered | +10.42% | 0.55 | 15.93% | -40.85% | $20,241 |
| **Combined 50/50 top-1000** | flat 10 bps | +13.51% | 0.61 | 19.92% | -38.22% | sleeves + $307 transfer |
| Combined 50/50 top-1000 | tiered | +12.20% | 0.55 | 19.93% | -37.80% | sleeves + $287 transfer |
| **Momentum LO top-200** | tiered | +13.84% | 0.52 | 27.22% | -35.97% | $58,312 |
| SPY (buy-and-hold) | n/a | +13.16% | 0.66 | 17.13% | -33.72% | n/a |
| MTUM (buy-and-hold) | n/a | +13.39% | 0.61 | 19.57% | -34.08% | n/a |
| USMV (buy-and-hold) | n/a | +10.89% | 0.62 | 14.21% | -33.10% | n/a |

The tiered model raises spread costs on every in-house variant by
roughly 2-3× because top-decile momentum and low-vol both tilt
toward the $1B-$10B segment of the top-1000 universe, where the
spread tier sits at 20-30 bps round-trip (vs the 10 bps flat
assumption). Notional turnover is unchanged; the per-name spread
just lines up better with what the trade would actually cost a
retail account.

### CAPM alpha + significance (vs SPY, monthly)

| Strategy | Cost model | Beta | Monthly alpha | Annualised alpha | Alpha t-stat | Ann. CI (95%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Momentum LO top-1000 | flat | +1.284 | +0.0002 | +0.02% | +0.06 | — |
| Momentum LO top-1000 | tiered | +1.281 | -0.0005 | -0.55% | -0.13 | [-9.89%, +8.63%] |
| Low-vol LO top-1000 | flat | +0.822 | -0.0000 | -0.04% | -0.01 | — |
| Low-vol LO top-1000 | tiered | +0.823 | -0.0004 | -0.49% | -0.20 | [-5.88%, +4.81%] |
| Combined 50/50 top-1000 | tiered | +1.048 | -0.0008 | -0.93% | -0.33 | [-6.49%, +4.62%] |
| Momentum LO top-200 | tiered | +1.197 | -0.0001 | -0.13% | -0.03 | [-9.01%, +8.72%] |

The conventional bar for "alpha is distinguishable from zero on
this sample" is **|t| > 2.0**. The largest absolute t-stat any
variant produces is **0.33** (combined 50/50, tiered) — an order
of magnitude below the threshold. Every 95% CI on the annualised
alpha spans zero.

## What this tells us

Two things, separately:

### 1. The economics are negative on a point-estimate basis

Switching from flat 10 bps to tiered costs **shaves 1 percentage
point per year off every variant** (e.g. combined: +13.51% → +12.20%
annualised; momentum LO: +15.02% → +13.93%). The point-estimate
alpha for every variant under tiered costs is **slightly negative**,
not slightly positive. The "in-house book is just SPY in disguise"
diagnosis from step 1 holds and gets sharper.

### 2. The numbers are not statistically distinguishable from zero either way

The 95% CIs on annualised alpha are wide (roughly ±5-10pp). Even
with 132 months (11 years) of data, the in-house factor edge — if
any exists — is too small relative to the cross-sectional noise to
be reliably detected at this scale. Restricting to the top-200
universe doesn't help: t-stat of −0.03 there.

A reader who wanted to argue "the factor edge is real but just
masked by costs" cannot use these numbers to support that argument.
The CI for combined tiered alpha is [-6.49%, +4.62%]: it includes
SPY-matching, mild outperformance and mild underperformance. None
of those is the data's preferred reading.

### 3. The retail-buyable alternatives win on every measure

* USMV: Sharpe 0.62 at vol 14.21%. **Best Sharpe per unit of risk
  in the table.**
* MTUM: Sharpe 0.61 at vol 19.57%. **Equal-Sharpe to our combined
  flat-cost variant, beats every tiered-cost in-house variant.**
* SPY: Sharpe 0.66 at vol 17.13%. **Highest Sharpe overall.** A
  retail allocator with no view on factors and no in-house trading
  apparatus does best buying SPY for this period.

USMV's expense ratio (~0.15%/yr) is already absorbed in its NAV
return; same for MTUM. The 0.55-0.62 Sharpe band the in-house
strategies sit in is below MTUM and USMV. The in-house construction
provides no compensating advantage on either return or risk.

## Decision

**Per the user's stated criterion, none of the tested variants
clears the bar.** No variant (combined-50/50, top-1000 momentum,
top-200 momentum, or low-vol standalone) beats SPY or MTUM on a
risk-adjusted basis with statistically non-zero alpha at retail
cost levels.

The honest summary the user asked to record:

> **Retail-scale in-house factor construction does not beat factor
> ETFs in this cost regime over 2014-2024.** Single-factor work on
> momentum and low-vol is closed.

The user explicitly named the next-steps gate: "if no: document the
finding cleanly … and we stop single-factor work". This document is
that record.

## What this study deliberately did **not** test

To be precise about scope:

* **Walk-forward / out-of-sample.** A single 2014-2024 window. We
  excluded this from the plan because there is no point doing
  out-of-sample on a near-zero in-sample point estimate.
* **Different signal definitions.** Momentum is 12-1; low-vol is
  252-day. We did not search across formation / holding period
  variations — that is motivated parameter search at this point.
* **Multi-factor blends with more than two factors.** Adding
  value / quality / sentiment / etc. could, in principle, find a
  combination whose net edge clears costs. The user explicitly
  ruled this out as motivated parameter search at near-zero alpha.
* **Variable rebalance frequency.** Both sleeves are monthly. Less
  frequent rebalancing would mechanically lower turnover and costs
  but does not change the factor's underlying alpha.
* **Tax modelling.** Long-only top-decile typically realises
  short-term gains on every rebalance; the after-tax picture for a
  taxable retail account would be even more punitive vs buy-and-hold
  ETFs. Including it would not change the sign of the decision.

## Cross-reference

* ``results/momentum_validation_tiered/`` — top-1000 momentum, tiered
* ``results/low_vol_validation_tiered/`` — top-1000 low-vol, tiered
* ``results/momentum_lowvol_combined_tiered/`` — combined 50/50, tiered
* ``results/momentum_validation_tiered__top200/`` — top-200 momentum, tiered
* ``results/momentum_strategy_summary_tiered.md``,
  ``results/low_vol_strategy_summary_tiered.md``,
  ``results/momentum_strategy_summary_tiered__top200.md`` — per-factor
  cross-variant summaries with the full headline tables.
* ``results/delta_top1000_vs_full_universe.md`` — step-1 baseline that
  this document closes against.
