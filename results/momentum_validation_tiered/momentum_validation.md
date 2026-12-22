# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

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
| Total return          | +351.76% |
| Annualised return     | +14.83% |
| Annualised volatility | 25.72% |
| Sharpe ratio          | 0.61 |
| Sortino ratio         | 0.78 |
| Max drawdown          | -39.96% |
| Calmar ratio          | 0.37 |
| Total costs (USD)     | 32,702.00 |
| Avg annual turnover   | 745.25% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0002 | 0.0144 |   0.2483 | 232.0000 |
|   2015 |  0.0001 | 0.0136 |   0.1445 | 252.0000 |
|   2016 |  0.0002 | 0.0115 |   0.2727 | 252.0000 |
|   2017 |  0.0014 | 0.0105 |   2.0600 | 251.0000 |
|   2018 |  0.0001 | 0.0163 |   0.0768 | 251.0000 |
|   2019 |  0.0013 | 0.0115 |   1.8176 | 252.0000 |
|   2020 |  0.0023 | 0.0268 |   1.3449 | 253.0000 |
|   2021 |  0.0009 | 0.0211 |   0.6785 | 252.0000 |
|   2022 | -0.0005 | 0.0183 |  -0.4128 | 251.0000 |
|   2023 |  0.0005 | 0.0121 |   0.7062 | 250.0000 |
|   2024 |  0.0009 | 0.0144 |   1.0047 | 252.0000 |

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
| Strategy alpha (monthly, vs SPY)        | +0.0003 |
| Alpha SE (monthly)                      | 0.0034 |
| Alpha t-stat                            | +0.08 |
| Alpha 95% CI (annualised)               | [-7.72%, +8.39%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +351.76% | +20.07% | +288.81% |
| Annualised return | +14.83% | +1.69% | +13.16% |
| Annualised vol | 25.72% | 26.62% | - |
| Sharpe ratio | 0.61 | 0.14 | - |
| Sortino ratio | 0.78 | 0.18 | - |
| Max drawdown | -39.96% | -40.75% | - |
| Calmar ratio | 0.37 | 0.04 | - |
| Avg annual turnover | 745.25% | 1574.16% | - |
| Total costs (USD) | 32,702 | 41,107 | - |
| UMD raw correlation | -0.101 | +0.887 | - |
| UMD residual correlation | +0.327 | +0.820 | - |
| Market beta vs SPY | +1.203 | -0.313 | - |
| Monthly alpha vs SPY | +0.0003 | +0.0048 | - |
| Alpha t-stat | +0.08 | +1.02 | - |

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
