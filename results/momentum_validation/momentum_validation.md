# Momentum 12-1 Long-only top decile validation

**Window:** 2010-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 100%, net exposure: +100%.

> Universe deviation: `min_market_cap=0` (EDGAR fundamentals not
> backfilled in this run). Filters retained: price >= $5,
> ADV60 >= $5,000,000, listing_days >= 252,
> Common+Preferred only on NYSE / NASDAQ / AMEX. Documented as a
> known deviation; full Russell-N-equivalent run is a follow-up.

## Headline metrics (net of costs)

| Metric                | Value |
| --------------------- | ----- |
| Total return          | +1041.96% |
| Annualised return     | +17.75% |
| Annualised volatility | 29.22% |
| Sharpe ratio          | 0.62 |
| Sortino ratio         | 0.80 |
| Max drawdown          | -41.47% |
| Calmar ratio          | 0.43 |
| Total costs (USD)     | 68,084.33 |
| Avg annual turnover   | 764.79% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+581.29%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2010 |  0.0016 | 0.0203 |   1.2175 | 234.0000 |
|   2011 |  0.0002 | 0.0232 |   0.1302 | 252.0000 |
|   2012 |  0.0009 | 0.0124 |   1.2009 | 250.0000 |
|   2013 |  0.0018 | 0.0121 |   2.4039 | 252.0000 |
|   2014 |  0.0001 | 0.0171 |   0.1332 | 252.0000 |
|   2015 |  0.0002 | 0.0144 |   0.2456 | 252.0000 |
|   2016 |  0.0003 | 0.0129 |   0.3267 | 252.0000 |
|   2017 |  0.0012 | 0.0105 |   1.8524 | 251.0000 |
|   2018 | -0.0000 | 0.0167 |  -0.0380 | 251.0000 |
|   2019 |  0.0012 | 0.0114 |   1.6676 | 252.0000 |
|   2020 |  0.0023 | 0.0286 |   1.2516 | 253.0000 |
|   2021 |  0.0012 | 0.0254 |   0.7205 | 252.0000 |
|   2022 | -0.0003 | 0.0206 |  -0.2391 | 251.0000 |
|   2023 |  0.0006 | 0.0198 |   0.4508 | 250.0000 |
|   2024 |  0.0011 | 0.0195 |   0.9341 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | -0.087 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.211 |
| Strategy market beta (vs SPY)           | +1.313 |
| Strategy alpha (monthly, vs SPY)        | +0.0017 |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +1109.74%      | +18.21%             |     0.63 | -41.15%        |        43,598 |
|               10 | +1041.96%      | +17.75%             |     0.62 | -41.47%        |        68,084 |
|               20 | +917.44%       | +16.84%             |     0.59 | -42.09%        |       111,420 |
|               30 | +806.33%       | +15.94%             |     0.57 | -42.72%        |       148,033 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +1041.96% | +91.27% | +581.29% |
| Annualised return | +17.75% | +4.45% | +13.67% |
| Annualised vol | 29.22% | 28.08% | - |
| Sharpe ratio | 0.62 | 0.21 | - |
| Sortino ratio | 0.80 | 0.25 | - |
| Max drawdown | -41.47% | -45.10% | - |
| Calmar ratio | 0.43 | 0.10 | - |
| Avg annual turnover | 764.79% | 1605.74% | - |
| Total costs (USD) | 68,084 | 75,868 | - |
| UMD raw correlation | -0.087 | +0.782 | - |
| UMD residual correlation | +0.211 | +0.742 | - |
| Market beta vs SPY | +1.313 | -0.235 | - |
| Monthly alpha vs SPY | +0.0017 | +0.0056 | - |

See `../momentum_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `momentum_validation.md` -- this report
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
