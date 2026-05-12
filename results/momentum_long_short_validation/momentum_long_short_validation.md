# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2010-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

> Universe deviation: `min_market_cap=0` (EDGAR fundamentals not
> backfilled in this run). Filters retained: price >= $5,
> ADV60 >= $5,000,000, listing_days >= 252,
> Common+Preferred only on NYSE / NASDAQ / AMEX. Documented as a
> known deviation; full Russell-N-equivalent run is a follow-up.

## Headline metrics (net of costs)

| Metric                | Value |
| --------------------- | ----- |
| Total return          | +91.27% |
| Annualised return     | +4.45% |
| Annualised volatility | 28.08% |
| Sharpe ratio          | 0.21 |
| Sortino ratio         | 0.25 |
| Max drawdown          | -45.10% |
| Calmar ratio          | 0.10 |
| Total costs (USD)     | 75,867.73 |
| Avg annual turnover   | 1605.74% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+581.29%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2010 |  0.0003 | 0.0101 |   0.4527 | 234.0000 |
|   2011 |  0.0006 | 0.0108 |   0.8426 | 252.0000 |
|   2012 | -0.0002 | 0.0095 |  -0.3854 | 250.0000 |
|   2013 |  0.0012 | 0.0094 |   1.9416 | 252.0000 |
|   2014 | -0.0003 | 0.0107 |  -0.4362 | 252.0000 |
|   2015 |  0.0012 | 0.0154 |   1.2199 | 252.0000 |
|   2016 | -0.0013 | 0.0151 |  -1.3969 | 252.0000 |
|   2017 |  0.0002 | 0.0088 |   0.4141 | 251.0000 |
|   2018 |  0.0002 | 0.0099 |   0.2550 | 251.0000 |
|   2019 | -0.0001 | 0.0128 |  -0.1447 | 252.0000 |
|   2020 |  0.0012 | 0.0380 |   0.4858 | 253.0000 |
|   2021 |  0.0004 | 0.0221 |   0.3191 | 252.0000 |
|   2022 |  0.0019 | 0.0266 |   1.1109 | 251.0000 |
|   2023 | -0.0008 | 0.0208 |  -0.5998 | 250.0000 |
|   2024 |  0.0006 | 0.0171 |   0.6028 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **1026 / 2398 / 1026 / 2398**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 1801
* 2020-02-28: 1810
* 2020-03-31: 1780
* 2020-04-30: 1823
* 2020-05-29: 1825
* 2020-06-30: 1841

The dip is small (single-digit percent) because the $5 price floor catches only the tail of the price distribution, ADV60 is computed on a 60-day window so the volatility-driven volume surge actually *increases* ADV in the immediate aftermath, and `min_market_cap=0` in this run (EDGAR fundamentals not loaded) means the market-cap floor that would normally cull stressed small-caps is disabled. With EDGAR loaded the dip would be deeper. Documented as a known deviation.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **180**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.782 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.742 |
| Strategy market beta (vs SPY)           | -0.235 |
| Strategy alpha (monthly, vs SPY)        | +0.0056 |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +117.66%       | +5.36%              |     0.24 | -42.96%        |        61,327 |
|               10 | +91.27%        | +4.45%              |     0.21 | -45.10%        |        75,868 |
|               20 | +47.27%        | +2.63%              |     0.15 | -49.17%        |        99,093 |
|               30 | +12.86%        | +0.81%              |     0.08 | -53.00%        |       116,038 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +91.27% | +1041.96% | +581.29% |
| Annualised return | +4.45% | +17.75% | +13.67% |
| Annualised vol | 28.08% | 29.22% | - |
| Sharpe ratio | 0.21 | 0.62 | - |
| Sortino ratio | 0.25 | 0.80 | - |
| Max drawdown | -45.10% | -41.47% | - |
| Calmar ratio | 0.10 | 0.43 | - |
| Avg annual turnover | 1605.74% | 764.79% | - |
| Total costs (USD) | 75,868 | 68,084 | - |
| UMD raw correlation | +0.782 | -0.087 | - |
| UMD residual correlation | +0.742 | +0.211 | - |
| Market beta vs SPY | -0.235 | +1.313 | - |
| Monthly alpha vs SPY | +0.0056 | +0.0017 | - |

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
