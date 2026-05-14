# Momentum 12-1 Long-only top decile validation

**Window:** 2010-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 100%, net exposure: +100%.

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
| Total return          | +1027.31% |
| Annualised return     | +17.65% |
| Annualised volatility | 27.48% |
| Sharpe ratio          | 0.64 |
| Sortino ratio         | 0.83 |
| Max drawdown          | -37.32% |
| Calmar ratio          | 0.47 |
| Total costs (USD)     | 59,510.19 |
| Avg annual turnover   | 763.49% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+581.29%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2010 |  0.0015 | 0.0184 |   1.3175 | 234.0000 |
|   2011 | -0.0002 | 0.0223 |  -0.1121 | 252.0000 |
|   2012 |  0.0011 | 0.0121 |   1.4042 | 250.0000 |
|   2013 |  0.0017 | 0.0122 |   2.1453 | 252.0000 |
|   2014 |  0.0003 | 0.0168 |   0.3246 | 252.0000 |
|   2015 |  0.0002 | 0.0158 |   0.1540 | 252.0000 |
|   2016 |  0.0003 | 0.0132 |   0.3101 | 252.0000 |
|   2017 |  0.0014 | 0.0110 |   1.9518 | 251.0000 |
|   2018 |  0.0002 | 0.0172 |   0.1500 | 251.0000 |
|   2019 |  0.0013 | 0.0118 |   1.7592 | 252.0000 |
|   2020 |  0.0023 | 0.0283 |   1.3033 | 253.0000 |
|   2021 |  0.0009 | 0.0223 |   0.6361 | 252.0000 |
|   2022 | -0.0004 | 0.0197 |  -0.3360 | 251.0000 |
|   2023 |  0.0005 | 0.0131 |   0.6608 | 250.0000 |
|   2024 |  0.0009 | 0.0158 |   0.9537 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | -0.095 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.231 |
| Strategy market beta (vs SPY)           | +1.274 |
| Strategy alpha (monthly, vs SPY)        | +0.0016 |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +1114.49%      | +18.24%             |     0.66 | -37.44%        |        35,555 |
|               10 | +1049.62%      | +17.80%             |     0.64 | -37.83%        |        59,953 |
|               20 | +910.29%       | +16.79%             |     0.61 | -38.14%        |       102,859 |
|               30 | +753.57%       | +15.47%             |     0.57 | -38.14%        |       134,962 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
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
