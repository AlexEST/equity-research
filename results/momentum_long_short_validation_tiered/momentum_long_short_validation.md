# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

> Universe: top-1000 by market cap
> with 10% buffer band. Hard filters:
> price >= $5,
> ADV60 >= $5,000,000,
> mcap >= $1,000,000,000,
> listing_days >= 252,
> common stock on NYSE / NASDAQ / AMEX.
> Market cap = EDGAR shares_outstanding x raw close at t-1.

## Headline metrics (net of costs)

| Metric                | Value |
| --------------------- | ----- |
| Total return          | -23.48% |
| Annualised return     | -2.42% |
| Annualised volatility | 28.38% |
| Sharpe ratio          | -0.03 |
| Sortino ratio         | -0.04 |
| Max drawdown          | -48.77% |
| Calmar ratio          | -0.05 |
| Total costs (USD)     | 55,990.04 |
| Avg annual turnover   | 1595.92% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0009 | 0.0105 |  -1.2860 | 232.0000 |
|   2015 |  0.0006 | 0.0151 |   0.6669 | 252.0000 |
|   2016 | -0.0013 | 0.0143 |  -1.4684 | 252.0000 |
|   2017 |  0.0002 | 0.0102 |   0.3239 | 251.0000 |
|   2018 |  0.0003 | 0.0108 |   0.3967 | 251.0000 |
|   2019 | -0.0004 | 0.0126 |  -0.5295 | 252.0000 |
|   2020 |  0.0012 | 0.0357 |   0.5220 | 253.0000 |
|   2021 |  0.0003 | 0.0200 |   0.2083 | 252.0000 |
|   2022 |  0.0013 | 0.0235 |   0.8566 | 251.0000 |
|   2023 | -0.0008 | 0.0140 |  -0.8948 | 250.0000 |
|   2024 |  0.0002 | 0.0126 |   0.2415 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **623 / 1077 / 623 / 1059**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 989
* 2020-02-28: 975
* 2020-03-31: 926
* 2020-04-30: 964
* 2020-05-29: 983
* 2020-06-30: 1001

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.828 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.771 |
| Strategy market beta (vs SPY)           | -0.257 |
| Strategy alpha (monthly, vs SPY)        | -0.0001 |
| Alpha SE (monthly)                      | 0.0050 |
| Alpha t-stat                            | -0.01 |
| Alpha 95% CI (annualised)               | [-11.85%, +11.72%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -23.48% | +314.64% | +288.81% |
| Annualised return | -2.42% | +13.93% | +13.16% |
| Annualised vol | 28.38% | 27.72% | - |
| Sharpe ratio | -0.03 | 0.52 | - |
| Sortino ratio | -0.04 | 0.67 | - |
| Max drawdown | -48.77% | -38.51% | - |
| Calmar ratio | -0.05 | 0.36 | - |
| Avg annual turnover | 1595.92% | 755.93% | - |
| Total costs (USD) | 55,990 | 58,412 | - |
| UMD raw correlation | +0.828 | -0.137 | - |
| UMD residual correlation | +0.771 | +0.242 | - |
| Market beta vs SPY | -0.257 | +1.281 | - |
| Monthly alpha vs SPY | -0.0001 | -0.0005 | - |
| Alpha t-stat | -0.01 | -0.13 | - |

See `../momentum_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `momentum_long_short_validation.md` -- this report
* `equity_vs_spy.png` -- strategy gross + net + SPY
* `drawdown.png` -- strategy net drawdown
* `universe_size.png` -- universe member count at each rebalance
* `universe_sizes.csv` -- raw rebalance-date -> count series

## Backfill provenance

* Universe loader: EODHD `/exchange-symbol-list/US` (active + delisted)
* Prices: EODHD `/eod`, `/splits`, `/div` per ticker (vendor
  adjusted_close persisted; self-recompute deferred to Phase 2)
* Risk-free rate: flat 2.50% (FRED not configured
  in this run)
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
