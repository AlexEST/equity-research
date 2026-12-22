# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

Gross exposure: 100%, net exposure: +100%.

> Universe: top-200 by market cap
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
| Total return          | +279.69% |
| Annualised return     | +13.01% |
| Annualised volatility | 24.22% |
| Sharpe ratio          | 0.56 |
| Sortino ratio         | 0.71 |
| Max drawdown          | -36.38% |
| Calmar ratio          | 0.36 |
| Total costs (USD)     | 7,793.16 |
| Avg annual turnover   | 783.24% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0007 | 0.0119 |   0.8833 | 232.0000 |
|   2015 |  0.0002 | 0.0113 |   0.2320 | 252.0000 |
|   2016 | -0.0001 | 0.0101 |  -0.2119 | 252.0000 |
|   2017 |  0.0008 | 0.0085 |   1.5682 | 251.0000 |
|   2018 |  0.0001 | 0.0161 |   0.1005 | 251.0000 |
|   2019 |  0.0010 | 0.0092 |   1.7957 | 252.0000 |
|   2020 |  0.0018 | 0.0268 |   1.0493 | 253.0000 |
|   2021 |  0.0007 | 0.0173 |   0.6505 | 252.0000 |
|   2022 | -0.0002 | 0.0181 |  -0.1583 | 251.0000 |
|   2023 |  0.0005 | 0.0115 |   0.6849 | 250.0000 |
|   2024 |  0.0012 | 0.0170 |   1.0760 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 215 / 200 / 208**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 210
* 2020-02-28: 208
* 2020-03-31: 205
* 2020-04-30: 205
* 2020-05-29: 205
* 2020-06-30: 209

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.016 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.538 |
| Strategy market beta (vs SPY)           | +1.014 |
| Strategy alpha (monthly, vs SPY)        | +0.0002 |
| Alpha SE (monthly)                      | 0.0028 |
| Alpha t-stat                            | +0.07 |
| Alpha 95% CI (annualised)               | [-6.32%, +6.78%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +279.69% | +7.10% | +288.81% |
| Annualised return | +13.01% | +0.63% | +13.16% |
| Annualised vol | 24.22% | 24.67% | - |
| Sharpe ratio | 0.56 | 0.09 | - |
| Sortino ratio | 0.71 | 0.11 | - |
| Max drawdown | -36.38% | -41.00% | - |
| Calmar ratio | 0.36 | 0.02 | - |
| Avg annual turnover | 783.24% | 1657.21% | - |
| Total costs (USD) | 7,793 | 16,570 | - |
| UMD raw correlation | +0.016 | +0.830 | - |
| UMD residual correlation | +0.538 | +0.770 | - |
| Market beta vs SPY | +1.014 | -0.266 | - |
| Monthly alpha vs SPY | +0.0002 | +0.0035 | - |
| Alpha t-stat | +0.07 | +0.73 | - |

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
