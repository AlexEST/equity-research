# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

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
| Total return          | +10.50% |
| Annualised return     | +0.92% |
| Annualised volatility | 26.60% |
| Sharpe ratio          | 0.11 |
| Sortino ratio         | 0.14 |
| Max drawdown          | -44.47% |
| Calmar ratio          | 0.02 |
| Total costs (USD)     | 41,439.05 |
| Avg annual turnover   | 1579.58% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0005 | 0.0084 |  -1.0362 | 232.0000 |
|   2015 |  0.0008 | 0.0130 |   1.0363 | 252.0000 |
|   2016 | -0.0012 | 0.0136 |  -1.4514 | 252.0000 |
|   2017 |  0.0002 | 0.0093 |   0.3032 | 251.0000 |
|   2018 |  0.0001 | 0.0094 |   0.1367 | 251.0000 |
|   2019 | -0.0002 | 0.0119 |  -0.2511 | 252.0000 |
|   2020 |  0.0013 | 0.0324 |   0.6593 | 253.0000 |
|   2021 | -0.0002 | 0.0197 |  -0.1958 | 252.0000 |
|   2022 |  0.0017 | 0.0234 |   1.1439 | 251.0000 |
|   2023 | -0.0009 | 0.0141 |  -0.9785 | 250.0000 |
|   2024 |  0.0009 | 0.0121 |   1.1163 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **876 / 1072 / 876 / 1048**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 1061
* 2020-02-28: 1059
* 2020-03-31: 1050
* 2020-04-30: 1054
* 2020-05-29: 1053
* 2020-06-30: 1061

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.889 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.820 |
| Strategy market beta (vs SPY)           | -0.329 |
| Strategy alpha (monthly, vs SPY)        | +0.0044 |
| Alpha SE (monthly)                      | 0.0048 |
| Alpha t-stat                            | +0.91 |
| Alpha 95% CI (annualised)               | [-6.03%, +16.53%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +10.50% | +269.79% | +288.81% |
| Annualised return | +0.92% | +12.74% | +13.16% |
| Annualised vol | 26.60% | 24.81% | - |
| Sharpe ratio | 0.11 | 0.55 | - |
| Sortino ratio | 0.14 | 0.70 | - |
| Max drawdown | -44.47% | -38.11% | - |
| Calmar ratio | 0.02 | 0.33 | - |
| Avg annual turnover | 1579.58% | 756.57% | - |
| Total costs (USD) | 41,439 | 29,467 | - |
| UMD raw correlation | +0.889 | -0.077 | - |
| UMD residual correlation | +0.820 | +0.367 | - |
| Market beta vs SPY | -0.329 | +1.164 | - |
| Monthly alpha vs SPY | +0.0044 | -0.0010 | - |
| Alpha t-stat | +0.91 | -0.30 | - |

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
