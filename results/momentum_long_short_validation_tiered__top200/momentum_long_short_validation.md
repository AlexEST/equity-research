# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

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
| Total return          | +22.41% |
| Annualised return     | +1.87% |
| Annualised volatility | 25.08% |
| Sharpe ratio          | 0.14 |
| Sortino ratio         | 0.18 |
| Max drawdown          | -46.26% |
| Calmar ratio          | 0.04 |
| Total costs (USD)     | 44,668.31 |
| Avg annual turnover   | 1617.03% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0001 | 0.0099 |   0.1159 | 232.0000 |
|   2015 |  0.0007 | 0.0118 |   0.9589 | 252.0000 |
|   2016 | -0.0010 | 0.0125 |  -1.3072 | 252.0000 |
|   2017 |  0.0006 | 0.0106 |   0.8982 | 251.0000 |
|   2018 |  0.0009 | 0.0123 |   1.1044 | 251.0000 |
|   2019 | -0.0003 | 0.0108 |  -0.3784 | 252.0000 |
|   2020 |  0.0018 | 0.0274 |   1.0351 | 253.0000 |
|   2021 | -0.0004 | 0.0203 |  -0.3035 | 252.0000 |
|   2022 |  0.0004 | 0.0183 |   0.3453 | 251.0000 |
|   2023 | -0.0010 | 0.0131 |  -1.2452 | 250.0000 |
|   2024 |  0.0005 | 0.0171 |   0.4244 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | +0.723 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.693 |
| Strategy market beta (vs SPY)           | -0.102 |
| Strategy alpha (monthly, vs SPY)        | +0.0028 |
| Alpha SE (monthly)                      | 0.0048 |
| Alpha t-stat                            | +0.58 |
| Alpha 95% CI (annualised)               | [-7.90%, +14.59%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +22.41% | +405.09% | +288.81% |
| Annualised return | +1.87% | +16.01% | +13.16% |
| Annualised vol | 25.08% | 25.18% | - |
| Sharpe ratio | 0.14 | 0.66 | - |
| Sortino ratio | 0.18 | 0.83 | - |
| Max drawdown | -46.26% | -37.75% | - |
| Calmar ratio | 0.04 | 0.42 | - |
| Avg annual turnover | 1617.03% | 761.47% | - |
| Total costs (USD) | 44,668 | 33,143 | - |
| UMD raw correlation | +0.723 | -0.067 | - |
| UMD residual correlation | +0.693 | +0.362 | - |
| Market beta vs SPY | -0.102 | +1.122 | - |
| Monthly alpha vs SPY | +0.0028 | +0.0017 | - |
| Alpha t-stat | +0.58 | +0.51 | - |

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
* Risk-free rate: Ken French `RF` (1-month T-bill, monthly), mean
  1.52% p.a. over the window
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
