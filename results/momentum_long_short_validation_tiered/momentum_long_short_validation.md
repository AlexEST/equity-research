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
| Total return          | +20.07% |
| Annualised return     | +1.69% |
| Annualised volatility | 26.62% |
| Sharpe ratio          | 0.14 |
| Sortino ratio         | 0.18 |
| Max drawdown          | -40.75% |
| Calmar ratio          | 0.04 |
| Total costs (USD)     | 41,107.37 |
| Avg annual turnover   | 1574.16% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0007 | 0.0096 |  -1.2158 | 232.0000 |
|   2015 |  0.0007 | 0.0133 |   0.8252 | 252.0000 |
|   2016 | -0.0012 | 0.0136 |  -1.4251 | 252.0000 |
|   2017 |  0.0003 | 0.0101 |   0.5126 | 251.0000 |
|   2018 |  0.0005 | 0.0101 |   0.7237 | 251.0000 |
|   2019 | -0.0002 | 0.0121 |  -0.2423 | 252.0000 |
|   2020 |  0.0011 | 0.0330 |   0.5425 | 253.0000 |
|   2021 |  0.0003 | 0.0188 |   0.2817 | 252.0000 |
|   2022 |  0.0013 | 0.0225 |   0.9468 | 251.0000 |
|   2023 | -0.0005 | 0.0135 |  -0.6407 | 250.0000 |
|   2024 |  0.0006 | 0.0119 |   0.8395 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | +0.887 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.820 |
| Strategy market beta (vs SPY)           | -0.313 |
| Strategy alpha (monthly, vs SPY)        | +0.0048 |
| Alpha SE (monthly)                      | 0.0047 |
| Alpha t-stat                            | +1.02 |
| Alpha 95% CI (annualised)               | [-5.28%, +16.73%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +20.07% | +351.76% | +288.81% |
| Annualised return | +1.69% | +14.83% | +13.16% |
| Annualised vol | 26.62% | 25.72% | - |
| Sharpe ratio | 0.14 | 0.61 | - |
| Sortino ratio | 0.18 | 0.78 | - |
| Max drawdown | -40.75% | -39.96% | - |
| Calmar ratio | 0.04 | 0.37 | - |
| Avg annual turnover | 1574.16% | 745.25% | - |
| Total costs (USD) | 41,107 | 32,702 | - |
| UMD raw correlation | +0.887 | -0.101 | - |
| UMD residual correlation | +0.820 | +0.327 | - |
| Market beta vs SPY | -0.313 | +1.203 | - |
| Monthly alpha vs SPY | +0.0048 | +0.0003 | - |
| Alpha t-stat | +1.02 | +0.08 | - |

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
