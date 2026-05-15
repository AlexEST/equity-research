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
| Total return          | +360.10% |
| Annualised return     | +15.02% |
| Annualised volatility | 27.69% |
| Sharpe ratio          | 0.55 |
| Sortino ratio         | 0.72 |
| Max drawdown          | -37.96% |
| Calmar ratio          | 0.40 |
| Total costs (USD)     | 24,270.87 |
| Avg annual turnover   | 756.79% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0002 | 0.0169 |   0.2169 | 232.0000 |
|   2015 |  0.0002 | 0.0159 |   0.1581 | 252.0000 |
|   2016 |  0.0003 | 0.0132 |   0.3125 | 252.0000 |
|   2017 |  0.0013 | 0.0111 |   1.8900 | 251.0000 |
|   2018 |  0.0002 | 0.0172 |   0.1956 | 251.0000 |
|   2019 |  0.0013 | 0.0119 |   1.6743 | 252.0000 |
|   2020 |  0.0023 | 0.0280 |   1.2775 | 253.0000 |
|   2021 |  0.0009 | 0.0222 |   0.6794 | 252.0000 |
|   2022 | -0.0004 | 0.0195 |  -0.3244 | 251.0000 |
|   2023 |  0.0005 | 0.0130 |   0.6603 | 250.0000 |
|   2024 |  0.0010 | 0.0158 |   0.9612 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **620 / 1078 / 620 / 1056**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 981
* 2020-02-28: 978
* 2020-03-31: 924
* 2020-04-30: 969
* 2020-05-29: 985
* 2020-06-30: 1001

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.132 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.252 |
| Strategy market beta (vs SPY)           | +1.284 |
| Strategy alpha (monthly, vs SPY)        | +0.0002 |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +389.78%       | +15.68%             |     0.57 | -38.14%        |        15,393 |
|               10 | +364.29%       | +15.12%             |     0.56 | -38.01%        |        24,695 |
|               20 | +326.61%       | +14.23%             |     0.53 | -37.80%        |        41,796 |
|               30 | +294.07%       | +13.40%             |     0.5  | -37.12%        |        56,843 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +360.10% | +7.92% | +288.81% |
| Annualised return | +15.02% | +0.70% | +13.16% |
| Annualised vol | 27.69% | 28.29% | - |
| Sharpe ratio | 0.55 | 0.08 | - |
| Sortino ratio | 0.72 | 0.10 | - |
| Max drawdown | -37.96% | -37.92% | - |
| Calmar ratio | 0.40 | 0.02 | - |
| Avg annual turnover | 756.79% | 1595.62% | - |
| Total costs (USD) | 24,271 | 33,397 | - |
| UMD raw correlation | -0.132 | +0.830 | - |
| UMD residual correlation | +0.252 | +0.772 | - |
| Market beta vs SPY | +1.284 | -0.266 | - |
| Monthly alpha vs SPY | +0.0002 | +0.0026 | - |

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
