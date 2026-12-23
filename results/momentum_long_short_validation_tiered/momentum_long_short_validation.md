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
| Total return          | +6.25% |
| Annualised return     | +0.56% |
| Annualised volatility | 26.02% |
| Sharpe ratio          | 0.09 |
| Sortino ratio         | 0.12 |
| Max drawdown          | -47.34% |
| Calmar ratio          | 0.01 |
| Total costs (USD)     | 30,353.44 |
| Avg annual turnover   | 1581.14% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0005 | 0.0079 |  -1.0835 | 232.0000 |
|   2015 |  0.0009 | 0.0130 |   1.0829 | 252.0000 |
|   2016 | -0.0014 | 0.0136 |  -1.5830 | 252.0000 |
|   2017 |  0.0001 | 0.0090 |   0.1644 | 251.0000 |
|   2018 |  0.0000 | 0.0091 |   0.0652 | 251.0000 |
|   2019 | -0.0001 | 0.0116 |  -0.1495 | 252.0000 |
|   2020 |  0.0010 | 0.0319 |   0.5130 | 253.0000 |
|   2021 | -0.0004 | 0.0190 |  -0.3158 | 252.0000 |
|   2022 |  0.0017 | 0.0223 |   1.2395 | 251.0000 |
|   2023 | -0.0008 | 0.0144 |  -0.8432 | 250.0000 |
|   2024 |  0.0010 | 0.0120 |   1.3738 | 252.0000 |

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

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.906 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.836 |
| Strategy market beta (vs SPY)           | -0.345 |
| Strategy alpha (monthly, vs SPY)        | +0.0041 |
| Alpha SE (monthly)                      | 0.0046 |
| Alpha t-stat                            | +0.90 |
| Alpha 95% CI (annualised)               | [-5.82%, +15.73%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +6.25% | +259.34% | +288.81% |
| Annualised return | +0.56% | +12.45% | +13.16% |
| Annualised vol | 26.02% | 24.55% | - |
| Sharpe ratio | 0.09 | 0.54 | - |
| Sortino ratio | 0.12 | 0.69 | - |
| Max drawdown | -47.34% | -38.77% | - |
| Calmar ratio | 0.01 | 0.32 | - |
| Avg annual turnover | 1581.14% | 765.31% | - |
| Total costs (USD) | 30,353 | 17,775 | - |
| UMD raw correlation | +0.906 | -0.088 | - |
| UMD residual correlation | +0.836 | +0.376 | - |
| Market beta vs SPY | -0.345 | +1.163 | - |
| Monthly alpha vs SPY | +0.0041 | -0.0013 | - |
| Alpha t-stat | +0.90 | -0.42 | - |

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
