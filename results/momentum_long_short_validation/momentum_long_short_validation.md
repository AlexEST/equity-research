# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2010-01-01 -> 2024-12-31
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
| Total return          | +25.57% |
| Annualised return     | +1.54% |
| Annualised volatility | 25.65% |
| Sharpe ratio          | 0.09 |
| Sortino ratio         | 0.12 |
| Max drawdown          | -39.21% |
| Calmar ratio          | 0.04 |
| Total costs (USD)     | 50,737.11 |
| Avg annual turnover   | 1604.68% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+581.29%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2010 |  0.0006 | 0.0097 |   0.9990 | 234.0000 |
|   2011 | -0.0000 | 0.0113 |  -0.0606 | 252.0000 |
|   2012 | -0.0004 | 0.0102 |  -0.6992 | 250.0000 |
|   2013 |  0.0006 | 0.0087 |   1.1706 | 252.0000 |
|   2014 | -0.0006 | 0.0105 |  -0.8658 | 252.0000 |
|   2015 |  0.0007 | 0.0150 |   0.7829 | 252.0000 |
|   2016 | -0.0012 | 0.0142 |  -1.3023 | 252.0000 |
|   2017 |  0.0003 | 0.0102 |   0.4928 | 251.0000 |
|   2018 |  0.0005 | 0.0108 |   0.6748 | 251.0000 |
|   2019 | -0.0003 | 0.0125 |  -0.3219 | 252.0000 |
|   2020 |  0.0012 | 0.0360 |   0.5127 | 253.0000 |
|   2021 |  0.0004 | 0.0201 |   0.3333 | 252.0000 |
|   2022 |  0.0013 | 0.0234 |   0.8555 | 251.0000 |
|   2023 | -0.0006 | 0.0139 |  -0.6777 | 250.0000 |
|   2024 |  0.0004 | 0.0126 |   0.4682 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **119 / 1075 / 119 / 1055**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 985
* 2020-02-28: 980
* 2020-03-31: 923
* 2020-04-30: 960
* 2020-05-29: 984
* 2020-06-30: 1000

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **180**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.802 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.766 |
| Strategy market beta (vs SPY)           | -0.181 |
| Strategy alpha (monthly, vs SPY)        | +0.0023 |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +49.11%        | +2.72%              |     0.14 | -36.12%        |        40,015 |
|               10 | +29.87%        | +1.77%              |     0.1  | -37.80%        |        51,221 |
|               20 | +1.68%         | +0.11%              |     0.04 | -46.90%        |        69,591 |
|               30 | -22.34%        | -1.68%              |    -0.03 | -52.72%        |        83,797 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +25.57% | +1027.31% | +581.29% |
| Annualised return | +1.54% | +17.65% | +13.67% |
| Annualised vol | 25.65% | 27.48% | - |
| Sharpe ratio | 0.09 | 0.64 | - |
| Sortino ratio | 0.12 | 0.83 | - |
| Max drawdown | -39.21% | -37.32% | - |
| Calmar ratio | 0.04 | 0.47 | - |
| Avg annual turnover | 1604.68% | 763.49% | - |
| Total costs (USD) | 50,737 | 59,510 | - |
| UMD raw correlation | +0.802 | -0.095 | - |
| UMD residual correlation | +0.766 | +0.231 | - |
| Market beta vs SPY | -0.181 | +1.274 | - |
| Monthly alpha vs SPY | +0.0023 | +0.0016 | - |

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
