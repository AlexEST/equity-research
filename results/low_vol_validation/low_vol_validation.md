# Low Volatility 252 Long-only top decile validation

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
| Total return          | +193.96% |
| Annualised return     | +10.39% |
| Annualised volatility | 14.34% |
| Sharpe ratio          | 0.66 |
| Sortino ratio         | 0.73 |
| Max drawdown          | -39.24% |
| Calmar ratio          | 0.26 |
| Total costs (USD)     | 7,226.37 |
| Avg annual turnover   | 276.85% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0008 | 0.0054 |   2.1999 | 232.0000 |
|   2015 |  0.0003 | 0.0080 |   0.6261 | 252.0000 |
|   2016 |  0.0005 | 0.0070 |   1.2263 | 252.0000 |
|   2017 |  0.0006 | 0.0037 |   2.5755 | 251.0000 |
|   2018 |  0.0000 | 0.0075 |   0.0824 | 251.0000 |
|   2019 |  0.0010 | 0.0055 |   2.8057 | 252.0000 |
|   2020 |  0.0004 | 0.0206 |   0.2757 | 253.0000 |
|   2021 |  0.0008 | 0.0065 |   1.9411 | 252.0000 |
|   2022 | -0.0001 | 0.0104 |  -0.2133 | 251.0000 |
|   2023 |  0.0000 | 0.0067 |   0.0012 | 250.0000 |
|   2024 |  0.0006 | 0.0054 |   1.6274 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **866 / 1072 / 866 / 1052**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 1068
* 2020-02-28: 1063
* 2020-03-31: 1048
* 2020-04-30: 1055
* 2020-05-29: 1058
* 2020-06-30: 1062

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)        | +0.707 |
| Strategy alpha (monthly, vs SPY)     | +0.0006 |
| Alpha SE (monthly)                   | 0.0018 |
| Alpha t-stat                         | +0.31 |
| Alpha 95% CI (monthly)               | [-0.0030, +0.0042] |
| Alpha 95% CI (annualised, x12)       | [-3.65%, +4.99%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +196.21%       | +10.47%             |     0.66 | -39.24%        |         5,787 |
|               10 | +193.96%       | +10.39%             |     0.66 | -39.24%        |         7,226 |
|               20 | +189.52%       | +10.24%             |     0.65 | -39.25%        |        10,066 |
|               30 | +185.14%       | +10.09%             |     0.64 | -39.26%        |        12,856 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +193.96% | -51.83% | +288.81% |
| Annualised return | +10.39% | -6.48% | +13.16% |
| Annualised vol | 14.34% | 27.63% | - |
| Sharpe ratio | 0.66 | -0.16 | - |
| Sortino ratio | 0.73 | -0.24 | - |
| Max drawdown | -39.24% | -76.62% | - |
| Calmar ratio | 0.26 | -0.08 | - |
| Avg annual turnover | 276.85% | 739.37% | - |
| Total costs (USD) | 7,226 | 17,727 | - |
| Market beta vs SPY | +0.707 | -0.898 | - |
| Monthly alpha vs SPY | +0.0006 | +0.0049 | - |
| Alpha t-stat | +0.31 | +0.90 | - |

See `../low_vol_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `low_vol_validation.md` -- this report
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
