# Low Volatility 252 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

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
| Total return          | -72.55% |
| Annualised return     | -11.18% |
| Annualised volatility | 29.88% |
| Sharpe ratio          | -0.33 |
| Sortino ratio         | -0.50 |
| Max drawdown          | -86.04% |
| Calmar ratio          | -0.13 |
| Total costs (USD)     | 17,632.74 |
| Avg annual turnover   | 803.52% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0001 | 0.0143 |   0.0893 | 232.0000 |
|   2015 |  0.0001 | 0.0133 |   0.1764 | 252.0000 |
|   2016 | -0.0002 | 0.0194 |  -0.1290 | 252.0000 |
|   2017 | -0.0009 | 0.0113 |  -1.2669 | 251.0000 |
|   2018 | -0.0001 | 0.0154 |  -0.0811 | 251.0000 |
|   2019 | -0.0009 | 0.0156 |  -0.9372 | 252.0000 |
|   2020 | -0.0024 | 0.0249 |  -1.5012 | 253.0000 |
|   2021 |  0.0001 | 0.0217 |   0.0651 | 252.0000 |
|   2022 |  0.0017 | 0.0296 |   0.8889 | 251.0000 |
|   2023 | -0.0010 | 0.0179 |  -0.8754 | 250.0000 |
|   2024 |  0.0002 | 0.0154 |   0.2470 | 252.0000 |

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
| Strategy market beta (vs SPY)    | -0.783 |
| Strategy alpha (monthly, vs SPY) | -0.0015 |

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | -71.48%        | -10.87%             |    -0.32 | -85.76%        |        15,150 |
|               10 | -72.52%        | -11.17%             |    -0.33 | -85.94%        |        17,569 |
|               20 | -74.22%        | -11.69%             |    -0.35 | -86.36%        |        22,391 |
|               30 | -77.37%        | -12.74%             |    -0.39 | -86.96%        |        26,187 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -72.55% | +211.38% | +288.81% |
| Annualised return | -11.18% | +10.98% | +13.16% |
| Annualised vol | 29.88% | 15.94% | - |
| Sharpe ratio | -0.33 | 0.58 | - |
| Sortino ratio | -0.50 | 0.65 | - |
| Max drawdown | -86.04% | -40.95% | - |
| Calmar ratio | -0.13 | 0.27 | - |
| Avg annual turnover | 803.52% | 265.13% | - |
| Total costs (USD) | 17,633 | 9,673 | - |
| Market beta vs SPY | -0.783 | +0.822 | - |
| Monthly alpha vs SPY | -0.0015 | -0.0000 | - |

See `../low_vol_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `low_vol_long_short_validation.md` -- this report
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
