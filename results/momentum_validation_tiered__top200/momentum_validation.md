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
| Total return          | +405.09% |
| Annualised return     | +16.01% |
| Annualised volatility | 25.18% |
| Sharpe ratio          | 0.66 |
| Sortino ratio         | 0.83 |
| Max drawdown          | -37.75% |
| Calmar ratio          | 0.42 |
| Total costs (USD)     | 33,143.24 |
| Avg annual turnover   | 761.47% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0009 | 0.0127 |   1.0703 | 232.0000 |
|   2015 |  0.0003 | 0.0123 |   0.4249 | 252.0000 |
|   2016 | -0.0001 | 0.0105 |  -0.1287 | 252.0000 |
|   2017 |  0.0012 | 0.0098 |   1.9507 | 251.0000 |
|   2018 |  0.0002 | 0.0173 |   0.1598 | 251.0000 |
|   2019 |  0.0012 | 0.0104 |   1.8141 | 252.0000 |
|   2020 |  0.0026 | 0.0267 |   1.5468 | 253.0000 |
|   2021 |  0.0005 | 0.0198 |   0.4314 | 252.0000 |
|   2022 | -0.0005 | 0.0170 |  -0.4738 | 251.0000 |
|   2023 |  0.0004 | 0.0118 |   0.5710 | 250.0000 |
|   2024 |  0.0012 | 0.0174 |   1.0600 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 215 / 200 / 210**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 209
* 2020-02-28: 212
* 2020-03-31: 209
* 2020-04-30: 209
* 2020-05-29: 208
* 2020-06-30: 210

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.067 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.362 |
| Strategy market beta (vs SPY)           | +1.122 |
| Strategy alpha (monthly, vs SPY)        | +0.0017 |
| Alpha SE (monthly)                      | 0.0034 |
| Alpha t-stat                            | +0.51 |
| Alpha 95% CI (annualised)               | [-5.84%, +10.00%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +405.09% | +22.41% | +288.81% |
| Annualised return | +16.01% | +1.87% | +13.16% |
| Annualised vol | 25.18% | 25.08% | - |
| Sharpe ratio | 0.66 | 0.14 | - |
| Sortino ratio | 0.83 | 0.18 | - |
| Max drawdown | -37.75% | -46.26% | - |
| Calmar ratio | 0.42 | 0.04 | - |
| Avg annual turnover | 761.47% | 1617.03% | - |
| Total costs (USD) | 33,143 | 44,668 | - |
| UMD raw correlation | -0.067 | +0.723 | - |
| UMD residual correlation | +0.362 | +0.693 | - |
| Market beta vs SPY | +1.122 | -0.102 | - |
| Monthly alpha vs SPY | +0.0017 | +0.0028 | - |
| Alpha t-stat | +0.51 | +0.58 | - |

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
