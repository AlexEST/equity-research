# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** flat `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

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
| Total return          | +389.83% |
| Annualised return     | +15.69% |
| Annualised volatility | 25.72% |
| Sharpe ratio          | 0.64 |
| Sortino ratio         | 0.82 |
| Max drawdown          | -39.91% |
| Calmar ratio          | 0.39 |
| Total costs (USD)     | 15,167.79 |
| Avg annual turnover   | 745.25% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0003 | 0.0144 |   0.2825 | 232.0000 |
|   2015 |  0.0002 | 0.0136 |   0.1781 | 252.0000 |
|   2016 |  0.0002 | 0.0115 |   0.3181 | 252.0000 |
|   2017 |  0.0014 | 0.0105 |   2.1008 | 251.0000 |
|   2018 |  0.0001 | 0.0163 |   0.1033 | 251.0000 |
|   2019 |  0.0013 | 0.0115 |   1.8617 | 252.0000 |
|   2020 |  0.0023 | 0.0268 |   1.3619 | 253.0000 |
|   2021 |  0.0009 | 0.0211 |   0.7003 | 252.0000 |
|   2022 | -0.0004 | 0.0183 |  -0.3883 | 251.0000 |
|   2023 |  0.0006 | 0.0121 |   0.7467 | 250.0000 |
|   2024 |  0.0009 | 0.0144 |   1.0376 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **616 / 1076 / 616 / 1054**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 985
* 2020-02-28: 974
* 2020-03-31: 921
* 2020-04-30: 961
* 2020-05-29: 985
* 2020-06-30: 1000

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.101 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.327 |
| Strategy market beta (vs SPY)           | +1.203 |
| Strategy alpha (monthly, vs SPY)        | +0.0009 |
| Alpha SE (monthly)                      | 0.0034 |
| Alpha t-stat                            | +0.26 |
| Alpha 95% CI (annualised)               | [-6.99%, +9.13%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +399.98%       | +15.90%             |     0.64 | -39.90%        |        10,419 |
|               10 | +389.83%       | +15.69%             |     0.64 | -39.91%        |        15,168 |
|               20 | +370.13%       | +15.25%             |     0.62 | -39.94%        |        24,295 |
|               30 | +351.21%       | +14.82%             |     0.61 | -39.96%        |        32,945 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +389.83% | +43.50% | +288.81% |
| Annualised return | +15.69% | +3.37% | +13.16% |
| Annualised vol | 25.72% | 26.61% | - |
| Sharpe ratio | 0.64 | 0.20 | - |
| Sortino ratio | 0.82 | 0.25 | - |
| Max drawdown | -39.91% | -38.34% | - |
| Calmar ratio | 0.39 | 0.09 | - |
| Avg annual turnover | 745.25% | 1574.16% | - |
| Total costs (USD) | 15,168 | 27,080 | - |
| UMD raw correlation | -0.101 | +0.887 | - |
| UMD residual correlation | +0.327 | +0.819 | - |
| Market beta vs SPY | +1.203 | -0.312 | - |
| Monthly alpha vs SPY | +0.0009 | +0.0061 | - |
| Alpha t-stat | +0.26 | +1.31 | - |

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
* Risk-free rate: Ken French `RF` (1-month T-bill, monthly), mean
  1.52% p.a. over the window
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
