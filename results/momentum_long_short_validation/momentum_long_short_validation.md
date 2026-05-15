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
| Total return          | +7.92% |
| Annualised return     | +0.70% |
| Annualised volatility | 28.29% |
| Sharpe ratio          | 0.08 |
| Sortino ratio         | 0.10 |
| Max drawdown          | -37.92% |
| Calmar ratio          | 0.02 |
| Total costs (USD)     | 33,396.85 |
| Avg annual turnover   | 1595.62% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0007 | 0.0106 |  -1.0942 | 232.0000 |
|   2015 |  0.0007 | 0.0148 |   0.8026 | 252.0000 |
|   2016 | -0.0012 | 0.0141 |  -1.3654 | 252.0000 |
|   2017 |  0.0003 | 0.0102 |   0.5287 | 251.0000 |
|   2018 |  0.0005 | 0.0107 |   0.6985 | 251.0000 |
|   2019 | -0.0003 | 0.0125 |  -0.3645 | 252.0000 |
|   2020 |  0.0013 | 0.0358 |   0.5559 | 253.0000 |
|   2021 |  0.0003 | 0.0200 |   0.2527 | 252.0000 |
|   2022 |  0.0013 | 0.0232 |   0.9068 | 251.0000 |
|   2023 | -0.0006 | 0.0139 |  -0.6819 | 250.0000 |
|   2024 |  0.0004 | 0.0126 |   0.4479 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **620 / 1078 / 620 / 1056**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 981
* 2020-02-28: 978
* 2020-03-31: 924
* 2020-04-30: 969
* 2020-05-29: 985
* 2020-06-30: 1001

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.830 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.772 |
| Strategy market beta (vs SPY)           | -0.266 |
| Strategy alpha (monthly, vs SPY)        | +0.0026 |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +20.96%        | +1.76%              |     0.12 | -36.46%        |        26,200 |
|               10 | +10.28%        | +0.90%              |     0.09 | -37.75%        |        33,853 |
|               20 | -8.52%         | -0.81%              |     0.03 | -42.32%        |        46,025 |
|               30 | -23.41%        | -2.42%              |    -0.03 | -49.04%        |        55,942 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +7.92% | +360.10% | +288.81% |
| Annualised return | +0.70% | +15.02% | +13.16% |
| Annualised vol | 28.29% | 27.69% | - |
| Sharpe ratio | 0.08 | 0.55 | - |
| Sortino ratio | 0.10 | 0.72 | - |
| Max drawdown | -37.92% | -37.96% | - |
| Calmar ratio | 0.02 | 0.40 | - |
| Avg annual turnover | 1595.62% | 756.79% | - |
| Total costs (USD) | 33,397 | 24,271 | - |
| UMD raw correlation | +0.830 | -0.132 | - |
| UMD residual correlation | +0.772 | +0.252 | - |
| Market beta vs SPY | -0.266 | +1.284 | - |
| Monthly alpha vs SPY | +0.0026 | +0.0002 | - |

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
