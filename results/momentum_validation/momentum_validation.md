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
| Total return          | +301.46% |
| Annualised return     | +13.59% |
| Annualised volatility | 24.80% |
| Sharpe ratio          | 0.58 |
| Sortino ratio         | 0.74 |
| Max drawdown          | -38.07% |
| Calmar ratio          | 0.36 |
| Total costs (USD)     | 14,279.27 |
| Avg annual turnover   | 756.57% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0004 | 0.0133 |   0.4517 | 232.0000 |
|   2015 |  0.0002 | 0.0125 |   0.2855 | 252.0000 |
|   2016 |  0.0002 | 0.0110 |   0.3175 | 252.0000 |
|   2017 |  0.0011 | 0.0095 |   1.8745 | 251.0000 |
|   2018 | -0.0002 | 0.0152 |  -0.2529 | 251.0000 |
|   2019 |  0.0011 | 0.0104 |   1.7405 | 252.0000 |
|   2020 |  0.0022 | 0.0261 |   1.3221 | 253.0000 |
|   2021 |  0.0005 | 0.0207 |   0.4166 | 252.0000 |
|   2022 | -0.0004 | 0.0181 |  -0.3483 | 251.0000 |
|   2023 |  0.0006 | 0.0121 |   0.8067 | 250.0000 |
|   2024 |  0.0011 | 0.0147 |   1.1993 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | -0.078 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.367 |
| Strategy market beta (vs SPY)           | +1.165 |
| Strategy alpha (monthly, vs SPY)        | -0.0004 |
| Alpha SE (monthly)                      | 0.0033 |
| Alpha t-stat                            | -0.12 |
| Alpha 95% CI (annualised)               | [-8.24%, +7.32%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +309.94%       | +13.81%             |     0.58 | -38.06%        |        10,163 |
|               10 | +301.46%       | +13.59%             |     0.58 | -38.07%        |        14,279 |
|               20 | +285.03%       | +13.16%             |     0.56 | -38.09%        |        22,197 |
|               30 | +269.26%       | +12.73%             |     0.55 | -38.12%        |        29,711 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +301.46% | +32.20% | +288.81% |
| Annualised return | +13.59% | +2.59% | +13.16% |
| Annualised vol | 24.80% | 26.59% | - |
| Sharpe ratio | 0.58 | 0.17 | - |
| Sortino ratio | 0.74 | 0.21 | - |
| Max drawdown | -38.07% | -40.00% | - |
| Calmar ratio | 0.36 | 0.06 | - |
| Avg annual turnover | 756.57% | 1579.58% | - |
| Total costs (USD) | 14,279 | 27,743 | - |
| UMD raw correlation | -0.078 | +0.888 | - |
| UMD residual correlation | +0.367 | +0.820 | - |
| Market beta vs SPY | +1.165 | -0.327 | - |
| Monthly alpha vs SPY | -0.0004 | +0.0057 | - |
| Alpha t-stat | -0.12 | +1.19 | - |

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
