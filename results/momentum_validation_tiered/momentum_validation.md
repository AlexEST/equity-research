# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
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
| Total return          | +314.64% |
| Annualised return     | +13.93% |
| Annualised volatility | 27.72% |
| Sharpe ratio          | 0.52 |
| Sortino ratio         | 0.67 |
| Max drawdown          | -38.51% |
| Calmar ratio          | 0.36 |
| Total costs (USD)     | 58,412.38 |
| Avg annual turnover   | 755.93% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0002 | 0.0169 |   0.1920 | 232.0000 |
|   2015 |  0.0001 | 0.0157 |   0.1259 | 252.0000 |
|   2016 |  0.0002 | 0.0131 |   0.2694 | 252.0000 |
|   2017 |  0.0013 | 0.0111 |   1.8573 | 251.0000 |
|   2018 |  0.0001 | 0.0170 |   0.1391 | 251.0000 |
|   2019 |  0.0013 | 0.0118 |   1.7429 | 252.0000 |
|   2020 |  0.0022 | 0.0282 |   1.2424 | 253.0000 |
|   2021 |  0.0010 | 0.0223 |   0.6787 | 252.0000 |
|   2022 | -0.0005 | 0.0197 |  -0.3853 | 251.0000 |
|   2023 |  0.0005 | 0.0131 |   0.5992 | 250.0000 |
|   2024 |  0.0009 | 0.0158 |   0.8765 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **623 / 1077 / 623 / 1059**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 989
* 2020-02-28: 975
* 2020-03-31: 926
* 2020-04-30: 964
* 2020-05-29: 983
* 2020-06-30: 1001

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.137 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.242 |
| Strategy market beta (vs SPY)           | +1.281 |
| Strategy alpha (monthly, vs SPY)        | -0.0005 |
| Alpha SE (monthly)                      | 0.0039 |
| Alpha t-stat                            | -0.13 |
| Alpha 95% CI (annualised)               | [-9.89%, +8.63%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +314.64% | -23.48% | +288.81% |
| Annualised return | +13.93% | -2.42% | +13.16% |
| Annualised vol | 27.72% | 28.38% | - |
| Sharpe ratio | 0.52 | -0.03 | - |
| Sortino ratio | 0.67 | -0.04 | - |
| Max drawdown | -38.51% | -48.77% | - |
| Calmar ratio | 0.36 | -0.05 | - |
| Avg annual turnover | 755.93% | 1595.92% | - |
| Total costs (USD) | 58,412 | 55,990 | - |
| UMD raw correlation | -0.137 | +0.828 | - |
| UMD residual correlation | +0.242 | +0.771 | - |
| Market beta vs SPY | +1.281 | -0.257 | - |
| Monthly alpha vs SPY | -0.0005 | -0.0001 | - |
| Alpha t-stat | -0.13 | -0.01 | - |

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
