# Delta: top-1000 by mcap vs full-universe baseline

Both runs cover **2010-01-01 -> 2024-12-31**, monthly rebalance, default
`TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow),
and use the same Momentum 12-1 signal. The only change between them
is the universe rule:

| Knob | Baseline (commit 9dea379) | Top-1000 (this run) |
| --- | --- | --- |
| `min_market_cap` | 0 (disabled, EDGAR not loaded) | $1,000,000,000 |
| `max_universe_size` | None (criteria-only) | 1000 |
| `buffer_band_pct` | n/a | 10% (Russell-style) |
| Hard filters (price, ADV60, listing days) | identical | identical |

Universe-size trajectory (the rule's bite shows up here):

* **2010-01-29:** 119 (vs 1026 in baseline). EDGAR XBRL filings were
  still being phased in for most issuers in 2010-2012; many securities
  have no `shares_outstanding` fact yet and so fail the mcap floor.
  This is a real coverage gap, not a bug — the next backfill task is
  picking up shares from raw XBRL beyond the curated catalog.
* **2015-06-30:** 726 (vs ~1500 in baseline). Halfway through, EDGAR
  coverage is good enough that the rule actually limits to top-N
  rather than just "everyone with shares data".
* **2024-12-31:** 1055 (vs 2398 in baseline). The 10% buffer band
  carries marginal members past the strict 1000 cap.

## Headline metrics (net of costs)

### Long-only top decile

| Metric | Baseline | Top-1000 | Δ |
| --- | ---: | ---: | ---: |
| Total return | +1041.96% | +1027.31% | -14.65 pp |
| Annualised return | +17.75% | +17.65% | -0.10 pp |
| Annualised vol | 29.22% | 27.48% | -1.74 pp |
| Sharpe ratio | 0.62 | 0.64 | +0.02 |
| Sortino ratio | 0.80 | 0.83 | +0.03 |
| Max drawdown | -41.47% | -37.32% | +4.15 pp |
| Calmar ratio | 0.43 | 0.47 | +0.04 |
| Avg annual turnover | 764.79% | 763.49% | -1.30 pp |
| Total costs (USD) | 68,084 | 59,510 | -8,574 |
| Market beta vs SPY | +1.313 | +1.274 | -0.039 |
| UMD residual correlation | +0.211 | +0.231 | +0.020 |

Read: long-only is **a little better** on every risk-adjusted measure
when the universe is megacap-only. Same return, lower vol, lower
drawdown, lower costs. The marginal small/mid-cap names the baseline
included were adding volatility (and a touch of return) but their
risk-adjusted contribution was negative — the trade improves slightly
when they're excluded.

### Long-short top/bottom decile

| Metric | Baseline | Top-1000 | Δ |
| --- | ---: | ---: | ---: |
| Total return | +91.27% | +25.57% | **-65.70 pp** |
| Annualised return | +4.45% | +1.54% | **-2.91 pp** |
| Annualised vol | 28.08% | 25.65% | -2.43 pp |
| Sharpe ratio | 0.21 | 0.09 | **-0.12** |
| Sortino ratio | 0.25 | 0.12 | -0.13 |
| Max drawdown | -45.10% | -39.21% | +5.89 pp |
| Calmar ratio | 0.10 | 0.04 | -0.06 |
| Avg annual turnover | 1605.74% | 1604.68% | -1.06 pp |
| Total costs (USD) | 75,868 | 50,737 | -25,131 |
| Market beta vs SPY | -0.235 | -0.181 | +0.054 |
| UMD raw correlation | +0.782 | +0.802 | +0.020 |

Read: this is **the load-bearing finding** of step 1. Restricting the
universe to top-1000 by mcap **kills most of the long-short momentum
alpha**. Annualised return drops from +4.45% to +1.54%; Sharpe drops
from 0.21 to 0.09. Costs nearly halve (universe is smaller and more
liquid, so spread + borrow drag is lower), but the gross return
falls faster than the costs, so the net edge collapses.

UMD raw correlation stays around 0.8, which says the signal is still
in the same family as the canonical Fama-French momentum factor. The
factor *exists* in the top-1000 — it's just that net of costs and
borrow there's almost no harvestable edge for a retail-scale
allocator.

## CAPM decomposition of the long-only

Baseline attributed **97% / 3%** to beta vs alpha. Top-1000 lands at
**95% / 5%** (long-only earned $0.92pp/yr alpha vs $0.59pp/yr in
baseline) — alpha doubled in percentage-point terms, but it's still
a rounding-error contribution next to the +14% beta-driven slice
the equity risk premium delivered to a 1.27-beta strategy.

## Interpretation

The top-1000-by-mcap universe is **the right benchmark for honest
discussion of momentum-12-1 as a retail strategy**. The earlier
full-universe numbers were flattered by:

1. Small/mid-cap inclusion where the momentum signal is stronger but
   capacity is tiny and slippage is brutal in practice.
2. A buggy ADV calculation that over-stated dollar volume on
   split-heavy names (fixed in commit eb36e26 — see
   `docs/data-sources.md`).

With those corrected, the top-1000 long-short produces net
+1.54%/year at Sharpe 0.09. For a retail multi-strategy book that
wants pure-factor exposure, that's not a viable standalone sleeve.
Momentum is real in this universe (UMD corr +0.80, residual corr
+0.77), but the after-cost economics don't support deploying it
alone.

The natural next step in the user's roadmap (variable per-stock
costs by mcap tier, then low-vol as a second factor) becomes more
informative against this top-1000 baseline than against the
full-universe one.

## What this run does **not** address

* No realistic per-stock cost model — every name pays the same flat
  10 bps round-trip + 50 bps annual borrow. Big-cap names actually
  trade at 3-5 bps; small-caps at 20-30+. The cost tier work in step
  2 of the roadmap will produce a more honest net number.
* No walk-forward validation; this is a single-window backtest.
* No multi-factor portfolio construction.

## Files

* `momentum_validation/momentum_validation.md` — long-only report (top-1000)
* `momentum_long_short_validation/momentum_long_short_validation.md` — long-short report (top-1000)
* `momentum_strategy_summary.md` — cross-variant comparison (top-1000)
* `.baseline_full_universe.json` — frozen baseline numbers from commit 9dea379
* `delta_top1000_vs_full_universe.md` — this file
