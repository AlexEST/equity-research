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
| Total return          | +324.04% |
| Annualised return     | +14.17% |
| Annualised volatility | 24.88% |
| Sharpe ratio          | 0.60 |
| Sortino ratio         | 0.76 |
| Max drawdown          | -34.33% |
| Calmar ratio          | 0.41 |
| Total costs (USD)     | 29,129.67 |
| Avg annual turnover   | 778.15% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0007 | 0.0125 |   0.9514 | 232.0000 |
|   2015 |  0.0003 | 0.0115 |   0.3774 | 252.0000 |
|   2016 | -0.0002 | 0.0104 |  -0.2408 | 252.0000 |
|   2017 |  0.0010 | 0.0089 |   1.7511 | 251.0000 |
|   2018 |  0.0001 | 0.0167 |   0.1165 | 251.0000 |
|   2019 |  0.0009 | 0.0093 |   1.5648 | 252.0000 |
|   2020 |  0.0026 | 0.0271 |   1.5454 | 253.0000 |
|   2021 |  0.0005 | 0.0193 |   0.4085 | 252.0000 |
|   2022 | -0.0003 | 0.0182 |  -0.2424 | 251.0000 |
|   2023 |  0.0005 | 0.0117 |   0.6743 | 250.0000 |
|   2024 |  0.0009 | 0.0167 |   0.8476 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 215 / 200 / 211**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 210
* 2020-02-28: 208
* 2020-03-31: 208
* 2020-04-30: 208
* 2020-05-29: 209
* 2020-06-30: 210

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.022 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.429 |
| Strategy market beta (vs SPY)           | +1.039 |
| Strategy alpha (monthly, vs SPY)        | +0.0010 |
| Alpha SE (monthly)                      | 0.0031 |
| Alpha t-stat                            | +0.31 |
| Alpha 95% CI (annualised)               | [-6.25%, +8.56%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +324.04% | +26.03% | +288.81% |
| Annualised return | +14.17% | +2.14% | +13.16% |
| Annualised vol | 24.88% | 24.94% | - |
| Sharpe ratio | 0.60 | 0.15 | - |
| Sortino ratio | 0.76 | 0.20 | - |
| Max drawdown | -34.33% | -39.28% | - |
| Calmar ratio | 0.41 | 0.05 | - |
| Avg annual turnover | 778.15% | 1660.65% | - |
| Total costs (USD) | 29,130 | 39,155 | - |
| UMD raw correlation | -0.022 | +0.776 | - |
| UMD residual correlation | +0.429 | +0.730 | - |
| Market beta vs SPY | +1.039 | -0.181 | - |
| Monthly alpha vs SPY | +0.0010 | +0.0039 | - |
| Alpha t-stat | +0.31 | +0.80 | - |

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
