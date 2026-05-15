# Low Volatility 252 Long-only top decile validation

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
| Total return          | +211.38% |
| Annualised return     | +10.98% |
| Annualised volatility | 15.94% |
| Sharpe ratio          | 0.58 |
| Sortino ratio         | 0.65 |
| Max drawdown          | -40.95% |
| Calmar ratio          | 0.27 |
| Total costs (USD)     | 9,672.63 |
| Avg annual turnover   | 265.13% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0007 | 0.0065 |   1.7862 | 232.0000 |
|   2015 |  0.0003 | 0.0086 |   0.5651 | 252.0000 |
|   2016 |  0.0007 | 0.0089 |   1.1739 | 252.0000 |
|   2017 |  0.0006 | 0.0041 |   2.2736 | 251.0000 |
|   2018 |  0.0000 | 0.0083 |   0.0725 | 251.0000 |
|   2019 |  0.0010 | 0.0061 |   2.6667 | 252.0000 |
|   2020 |  0.0005 | 0.0216 |   0.4022 | 253.0000 |
|   2021 |  0.0009 | 0.0080 |   1.7261 | 252.0000 |
|   2022 | -0.0003 | 0.0121 |  -0.3801 | 251.0000 |
|   2023 |  0.0001 | 0.0078 |   0.1350 | 250.0000 |
|   2024 |  0.0006 | 0.0067 |   1.3237 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **621 / 1075 / 621 / 1054**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 988
* 2020-02-28: 981
* 2020-03-31: 927
* 2020-04-30: 960
* 2020-05-29: 984
* 2020-06-30: 1000

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)    | +0.822 |
| Strategy alpha (monthly, vs SPY) | -0.0000 |

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +214.75%       | +11.09%             |     0.58 | -41.13%        |         6,876 |
|               10 | +213.00%       | +11.03%             |     0.58 | -40.82%        |         9,690 |
|               20 | +202.68%       | +10.69%             |     0.56 | -41.10%        |        15,194 |
|               30 | +193.55%       | +10.38%             |     0.54 | -41.02%        |        20,526 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +211.38% | -72.55% | +288.81% |
| Annualised return | +10.98% | -11.18% | +13.16% |
| Annualised vol | 15.94% | 29.88% | - |
| Sharpe ratio | 0.58 | -0.33 | - |
| Sortino ratio | 0.65 | -0.50 | - |
| Max drawdown | -40.95% | -86.04% | - |
| Calmar ratio | 0.27 | -0.13 | - |
| Avg annual turnover | 265.13% | 803.52% | - |
| Total costs (USD) | 9,673 | 17,633 | - |
| Market beta vs SPY | +0.822 | -0.783 | - |
| Monthly alpha vs SPY | -0.0000 | -0.0015 | - |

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
* Risk-free rate: flat 2.50% (FRED not configured
  in this run)
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
