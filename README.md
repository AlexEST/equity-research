# equity-research

Personal systematic equity factor research platform for cross-sectional
US equity strategies. PIT-correct bitemporal data layer, EDGAR-sourced
fundamentals, and an explicit-cost backtester. Built single-user,
research-grade.

**Status:** platform complete (data layer + backtester + walk-forward
+ reporting). The first research cycle and the follow-up studies are
closed. None found a portfolio that clearly beats a plain index fund — see
[Research findings](#research-findings) below for the honest summary.

> **Known limit: survivorship bias.** The database lists 16,319 delisted
> securities, but holds no prices for them. Every backtest on our own data
> covers only the 6,684 securities that were still listed when the prices
> were loaded, so long-only results are, if anything, too flattering. The
> Ken French library, which includes delisted companies, serves as the
> [cross-check](#do-the-ideas-hold-once-delisted-companies-are-counted).

> **Not** a fund product. Priority: data integrity (point-in-time
> correctness, realistic costs) over feature breadth. A clean negative
> result is treated as a successful research output, not a problem to
> engineer around.

## Design principles

- **Data integrity > feature richness.** Better to support fewer factors correctly than many with hidden bugs.
- **Bitemporal storage.** Every fact has both an effective date (when it applies to) and a knowable date (when it was first available). Fundamentals use SEC filing dates, not period-end dates.
- **As-reported by default.** Restatements are kept but not used in backtests unless explicitly requested.
- **No look-ahead** at the data layer, enforced by point-in-time query APIs. Survivorship bias is not solved; see the known limit above.

## Build order

The platform was built in checkpointed steps; each step shipped with
tests and a brief design doc.

| Step | Scope | Status |
| ---- | ----- | ------ |
| 1 | Project bootstrap (tooling, package skeleton, logging/config) | done |
| 2 | PostgreSQL schema + migrations (bitemporal fundamentals, securities, corporate actions, universe membership) | done |
| 3 | SEC EDGAR fundamentals ingestion (rate-limited, point-in-time) | done |
| 4 | EODHD security list (active + delisted), daily prices + corporate actions (active only), sanity reports | done |
| 5a | Universe construction (criteria + optional top-N + Russell-style buffer band) | done |
| 5b | Rebalance scheduling (NYSE calendar; daily/weekly/monthly/quarterly) | done |
| 5c-i | Portfolio constructors (LongOnlyDecile, LongShortDecile) | done |
| 5c-ii | Transaction costs (flat: spread + commission + borrow; tiered: per-mcap spread) | done |
| 5c-iii-A | Returns core (daily portfolio aggregation + weight drift) | done |
| 5c-iii-B | Risk-free rates (Flat + FRED 3M T-bill) + BacktestResults metrics (Sharpe, Sortino, max DD, Calmar, t-stat, 95% CI) | done |
| 5c-iii-C | Backtester engine (full pipeline composition) | done |
| 5d | Walk-forward validation (expanding + rolling; embargo; runner) | done |
| 5e | Reporting / tearsheet (Markdown + PNG plots + CSV exports) | done |
| 6 | Live data backfill: CIK resolver (SEC company-tickers + override file), EDGAR mass ingest, universe-rule fixes (ADV uses ``adjusted_close * volume`` with sentinel filter), mcap panel | done |
| 7 | Factor signal library: Momentum 12-1, Low-Vol 252 (sign-flipped) | done |
| 8 | Multi-factor combined backtest (50/50 capital reset on monthly rebal, sleeve-transfer cost) | done |
| 9 | Decision document: realistic costs + large-cap check — no statistically significant alpha; single-factor work closed | done |

Vendor strategy and the rationale for self-recomputed adjusted close
live in [docs/data-sources.md](docs/data-sources.md).

## Research findings

Mostly negative results, recorded here so future me does not re-run
the same studies expecting a different answer. In every study after the
first, the rules were committed before the first run, and near misses
count as misses.

| Question | Answer |
| --- | --- |
| [Do momentum and low volatility beat SPY after costs?](#setup) | No. Every alpha is indistinguishable from zero, and the factor ETFs have higher Sharpe ratios. |
| [Does market timing help?](#does-market-timing-help) | No. The chosen rule cut the drawdown, and the Sharpe with it. |
| [Do the ideas hold once delisted companies are counted?](#do-the-ideas-hold-once-delisted-companies-are-counted) | Not lately. The edge comes from before 1994. |
| [Does the blend beat SPY with market-cap weights?](#does-the-blend-beat-spy-with-market-cap-weights) | It was ahead in both periods, but by no more than chance explains. |
| [Can the index return be had with a smaller drawdown?](#can-the-index-return-be-had-with-a-smaller-drawdown) | No. None of five portfolios met the goal from 2014 on. |
| [Do profitability and value improve the blend?](#do-profitability-and-value-improve-the-blend) | No. |
| [Does profitability help momentum in Europe and Japan?](#does-profitability-help-momentum-in-europe-and-japan) | No. |
| [Does it pay to sell later?](#does-it-pay-to-sell-later) | No. It saves costs and loses more in return. |
| [Do gold and trend following make the drawdown smaller?](#do-gold-and-trend-following-make-the-drawdown-smaller) | A near miss: seven of eight conditions met. |
| [Does the 80/10/10 mix hold up with funds one can buy?](#does-the-801010-mix-hold-up-with-funds-one-can-buy) | No. The drawdown shrinks, but the return falls too far behind. |
| [Does a plain index with gold and trend following fall less?](#does-a-plain-index-with-gold-and-trend-following-fall-less) | A near miss: enough in euros, not in dollars. |
| [Does that mix survive costs and tax in euros?](#does-that-mix-survive-costs-and-tax-in-euros) | Yes, since 1999: about the return of the index with a drawdown of -41% against -58%. With real funds since 2017 it trails by a point a year. |

The first study takes up the next three sections; each later one has its
own. The first study's decision document with all numbers and CIs is at
[results/step_2_realistic_costs_decision.md](results/step_2_realistic_costs_decision.md).

### Setup

* **Window:** 2014-01-01 → 2024-12-31, monthly rebalance, $100k
  initial capital. The window starts at 2014 because EDGAR XBRL
  coverage was still phasing in for many issuers in 2010-2013 — the
  earlier years run on a 100-200 name universe rather than the
  full top-1000 (documented in
  [results/delta_top1000_vs_full_universe.md](results/delta_top1000_vs_full_universe.md)).
* **Universe:** top-1000 by market cap, $1B mcap floor, $5M ADV60
  floor, $5 price floor, listing-days ≥ 252, common stock on NYSE
  / NASDAQ / AMEX, 10% Russell-style buffer band. Market cap is
  the EDGAR share count (cover page first) times the raw close at t-1. Also separately
  tested on the top-200 segment.
* **Cost models:** two — flat 10 bps round-trip, and tiered
  6 / 10 / 20 / 30 bps for the >$50B / $10B-$50B / $2B-$10B /
  $1B-$2B mcap buckets. Both include the engine's commission and
  short-borrow components.
* **Benchmarks:** SPY (buy-and-hold), MTUM (iShares Momentum ETF),
  USMV (iShares Min-Vol ETF), all priced from EODHD parquet.

### Strategies tested

| Strategy | Construction |
| --- | --- |
| Momentum 12-1 LO | Top-decile by 12-1 return (skip-month). Equal weight. |
| Momentum 12-1 LS | Top-decile long, bottom-decile short, 200% gross / 0% net. |
| Low-Vol 252 LO | Top-decile by ``-stdev(252-day daily returns)``. Equal weight. |
| Low-Vol 252 LS | Top-decile long, bottom-decile short. |
| Combined 50/50 | Two LO sleeves with monthly 50/50 capital reset and sleeve-transfer cost. |
| Combined 50/50, cap weights | The same two sleeves, each weighted by market cap. |
| Momentum LO top-200 | Same as momentum LO but restricted to the top-200 by mcap, to test whether a flat-cost assumption was masking a large-cap edge. |

### Result

| Variant (tiered costs) | Sharpe | Annualised | Alpha t-stat vs SPY | Ann. alpha 95% CI |
| --- | ---: | ---: | ---: | --- |
| Momentum LO top-1000 | 0.54 | +12.45% | **-0.42** | [-8.83%, +5.73%] |
| Momentum LO top-200  | 0.56 | +13.01% | **+0.07** | [-6.32%, +6.78%] |
| Low-Vol LO top-1000  | 0.65 | +10.35% | **+0.29** | [-3.68%, +4.96%] |
| Combined 50/50       | 0.61 | +11.49% | **-0.31** | [-4.89%, +3.54%] |
| **SPY (buy-hold)**   | **0.72** | +13.16% | — | — |
| MTUM (buy-hold)      | 0.66 | +13.39% | — | — |
| USMV (buy-hold)      | 0.69 | +10.89% | — | — |

Every in-house variant in this table produces an alpha t-stat with
absolute value **below 0.45**, far under the conventional |t| > 2 bar
for "alpha distinguishable from zero on this sample". Every 95% CI on
annualised alpha includes zero. SPY (Sharpe 0.72), USMV (0.69) and MTUM
(0.66) all beat every one of them. The cap-weighted blend has its own
section below.

The tiered costs published before 2026-12-22 were too high: a bug gave
almost no company a market cap, so nearly every trade paid the small-cap
rate. The same fix brought JPM, BAC, USB and other wrongly typed common
stocks into the universe. The conclusions did not change.

These rows are, if anything, flattering: prices are loaded only for
companies that still trade, so the names that went bankrupt or were
bought out since 2014 are missing from the backtests.

The honest summary:

> **At retail cost levels, in-house single-factor construction does
> not beat factor ETFs over 2014-2024.** Momentum and low-vol
> single-factor work is closed; the platform stays, but the search
> over signal definitions / blends inside this scope was not
> motivated.

### Does market timing help?

[results/market_timing/market_timing.md](results/market_timing/market_timing.md)
asks whether cutting exposure can beat SPY, or match its Sharpe with a
smaller drawdown. The rules and the test were committed before the first
run. The rule chosen on SPY 1994-2013 (ten-month trend plus a 12%
volatility target) met the goal on none of the five portfolios over
2014-2024: on SPY itself it cut the drawdown from -33.7% to -18.1% but
the Sharpe fell from 0.73 to 0.58.

### Do the ideas hold once delisted companies are counted?

[results/long_history/long_history.md](results/long_history/long_history.md)
judges the same two ideas on the Ken French library portfolios (CRSP,
delisted companies included, 1963-07 to 2026-10), after our own trading
costs. Half momentum, half low volatility had a Sharpe of 0.60 against
0.46 for the market over the whole history, but the edge comes from
before 1994: from 2014 on it is 0.76 against 0.78, with a smaller
drawdown (-19.4% against -24.8%, month-ends). Momentum alone returned
more than the market in both, at about one and a half times its risk.

### Does the blend beat SPY with market-cap weights?

[results/blend_vs_spy/blend_vs_spy.md](results/blend_vs_spy/blend_vs_spy.md)
weights each sleeve of the 50/50 blend by market cap instead of equally.
Tiered costs, SPY on the same days:

| Period | Portfolio | Annualised | Sharpe | Max DD |
| --- | --- | ---: | ---: | ---: |
| 2014-01-31 to 2024 | SPY | 13.47% | 0.73 | -33.7% |
| | Blend, cap weights | 14.63% | 0.77 | -31.5% |
| | Blend, equal weights | 11.49% | 0.61 | -38.4% |
| 2025 to 2026-05-08 | SPY | 19.99% | 0.87 | -18.8% |
| | Blend, cap weights | 27.34% | 1.13 | -18.2% |
| | Blend, equal weights | 24.70% | 1.08 | -16.9% |

It met the goal (a higher return than SPY) in both periods. That is not
yet evidence of an edge:

* Both intervals of the Sharpe difference contain zero: +0.04
  [-0.23, +0.27] and +0.25 [-0.78, +1.01].
* It was ahead of SPY in 6 of 13 calendar years. Without April 2026 it
  returned 14.46% a year since 2025, SPY 12.17%.
* The library's version, which includes delisted companies, led the
  market by 0.5 points a year in 2014-2024 and trailed it from 2025 on
  (9.73% against 17.63%).
* The period from 2025 was added after the first result was seen, and
  earlier runs had already used those years.

### Can the index return be had with a smaller drawdown?

[results/smaller_drawdown/smaller_drawdown.md](results/smaller_drawdown/smaller_drawdown.md)
tries five fixed portfolios on the whole US market, daily since 1927 (the
bond mixes since 1962). The protocol was committed before the first run.
Goal: the Sharpe of the index with a smaller drawdown than both the index
and an index + T-bill mix of the same volatility, in each of three periods.
**No portfolio met it in all three.** Before 2014 nearly all did; from 2014
on none did. Return a year, max drawdown and Sharpe of the main ones:

| Portfolio | 1927-1993 | 1994-2013 | 2014 to 2026-10 |
| --- | --- | --- | --- |
| Index | 9.96%, -83.9%, 0.43 | 9.42%, -54.7%, 0.42 | 13.21%, -34.3%, 0.69 |
| 90% index, 10% T-bills | 9.46%, -80.3%, 0.43 | 8.93%, -50.4%, 0.42 | 12.18%, -31.2%, 0.69 |
| 12% volatility target | 9.52%, -58.5%, 0.52 | 8.98%, -34.4%, 0.53 | 9.68%, -21.6%, 0.65 |
| 16% target, up to 150% | 11.18%, -71.0%, 0.50 | 11.05%, -45.9%, 0.54 | 12.07%, -28.2%, 0.63 |

* T-bills keep the Sharpe for certain, and the return shrinks with the
  drawdown. Keeping the return as well takes a higher Sharpe than the
  index has, and no rule here has shown one since 2014.
* Every interval of the Sharpe difference over the whole history contains
  zero, so even the early lead may be noise.
* The closest without borrowing is the half momentum, half low volatility
  blend of the previous sections. In the library version, month-ends, it
  returned 12.83% with a -19.4% drawdown from 2014 on, the market 13.20%
  with -24.8%.

### Do profitability and value improve the blend?

[results/accounting_factors/accounting_factors.md](results/accounting_factors/accounting_factors.md)
adds the most profitable and the cheapest tenth of US stocks to the half
momentum, half low volatility blend: library portfolios, delisted
companies included, monthly from 1963-07 to 2026-10. The protocol was
committed before the first run, and only equal parts of all four decide.
**The blend did not improve.** Sharpe ratios after costs:

| Portfolio | Whole history | Before 1994 | 1994-2013 | From 2014 on |
| --- | ---: | ---: | ---: | ---: |
| US market | 0.46 | 0.33 | 0.48 | 0.78 |
| Half momentum, half low volatility | 0.60 | 0.56 | 0.57 | 0.76 |
| **Quarters of all four** | 0.59 | 0.51 | 0.58 | 0.78 |
| Thirds with profitability | 0.58 | 0.47 | 0.60 | 0.83 |
| Thirds with value | 0.60 | 0.57 | 0.56 | 0.72 |

* Over the whole history the quarters differ from the half and half by
  -0.01 [-0.09, +0.07]: no visible difference either way.
* Value hurts since 2014: 0.53 on its own, with a -53.5% drawdown.
* The thirds with profitability met the goal in all three periods. From
  2014 on they returned 13.74% with a -18.7% drawdown, the market 13.20%
  with -24.8%. That is a lead to test on other data, not a result: the
  protocol did not let this portfolio decide, and before 1994 it was worse
  than the half and half by more than chance explains. The next section
  tests it.

### Does profitability help momentum in Europe and Japan?

[results/profitability_abroad/profitability_abroad.md](results/profitability_abroad/profitability_abroad.md)
tests that lead on two markets that did not suggest it: big stocks from the
Ken French library, monthly in US dollars from 1990-11 to 2026-10. The
library has no low-volatility portfolios there, so the question is narrower:
is momentum better off with profitability in its other half than with the
index? The protocol was committed before the first run. **It is not, so no
profitability signal is built.** Sharpe ratios after costs:

| Portfolio | Europe before 2014 | Europe from 2014 on | Japan before 2014 | Japan from 2014 on | Both, whole history |
| --- | ---: | ---: | ---: | ---: | ---: |
| Regional market | 0.40 | 0.37 | 0.00 | 0.50 | 0.29 |
| Momentum | 0.43 | 0.35 | -0.03 | 0.32 | 0.26 |
| Profitability | 0.49 | 0.36 | -0.01 | 0.30 | 0.29 |
| **Half momentum, half profitability** | 0.47 | 0.37 | -0.02 | 0.33 | 0.28 |
| Half momentum, half index | 0.44 | 0.37 | -0.02 | 0.42 | 0.29 |

* Profitability had to win in Europe from 2014 on, in Japan from 2014 on and
  in both over the whole history. It won in none of the three.
* Over the whole history the difference is 0.00 [-0.07, +0.05]: no visible
  difference either way, not proof that profitability is useless.
* The goal was met in Europe before 2014 only. From 2014 on the drawdown was
  -29.9% in Europe (market -31.1%) and -35.3% in Japan (market -28.9%).
* This says nothing about low volatility abroad, which was not tested.

### Does it pay to sell later?

[results/holding_buffer/holding_buffer.md](results/holding_buffer/holding_buffer.md)
runs the 50/50 blend with the 10%/20% rule of Novy-Marx and Velikov (2016):
buy a stock in the top 10% of the signal, sell it below the top 20% instead
of at once. One rule, fixed before the first run. **It does not pay, so the
blend keeps selling at once.** Tiered costs, 2014-01-31 to 2026-05-08:

| Blend | Rule | Annualised | Sharpe | Max DD | Costs a year |
| --- | --- | ---: | ---: | ---: | ---: |
| Cap weights | Sold at once | 15.96% | 0.81 | -31.5% | 0.74% |
| | Held to the top 20% | 13.43% | 0.70 | -32.3% | 0.59% |
| Equal weights | Sold at once | 12.87% | 0.67 | -38.4% | 0.97% |
| | Held to the top 20% | 12.24% | 0.64 | -39.1% | 0.86% |
| SPY | | 14.17% | 0.75 | -33.7% | |

* Costs fell by 0.15 and 0.11 points a year, the return before costs by 2.68
  and 0.74.
* With cap weights the loss is larger than chance explains: the Sharpe
  difference is -0.11 [-0.19, -0.03], and the blend no longer beats SPY.
  With equal weights it may be noise: -0.03 [-0.08, +0.03].
* Turnover fell by 36% to 55%, costs by much less. About half of them is
  commission with a minimum per trade, on an account of $100,000, and the
  rule holds 32% to 41% more names, each trimmed every month.

### Do gold and trend following make the drawdown smaller?

[results/gold_and_trend/gold_and_trend.md](results/gold_and_trend/gold_and_trend.md)
moves a fifth of the blend into gold and a trend-following fund, half each.
The same fifth in T-bills makes the drawdown smaller for free, so the mix had
to beat that, with a higher Sharpe and a smaller drawdown in each of four
tests fixed before the first run. **It missed one of these eight conditions,
narrowly, so by the protocol it is not adopted.** Sharpe ratio and drawdown
on month-ends, trend after assumed trading costs and fees:

| Portfolio | Library 1985-1993 | Library 1994-2013 | Library from 2014 on | Own blend, cap weights, from 2014-02 |
| --- | ---: | ---: | ---: | ---: |
| Index | 0.63 / -29.9% | 0.48 / -50.3% | 0.81 / -24.8% | 0.85 / -23.9% |
| Blend alone | 0.85 / -25.2% | 0.57 / -43.4% | 0.82 / -19.4% | 0.93 / -20.4% |
| 80% blend, 20% T-bills | 0.85 / -20.2% | 0.57 / -36.0% | 0.82 / -15.6% | 0.93 / -16.4% |
| **80% blend, 10% gold, 10% trend** | 0.91 / -20.5% | 0.65 / -33.5% | 0.89 / -14.4% | 0.99 / -15.3% |

* The miss is the drawdown before 1994: -20.5% against -20.2% with T-bills.
* The Sharpe is higher in all four tests, and over the library's whole span
  by more than chance explains: +0.07 [+0.03, +0.12]. The goal is met in all
  four, but so it is by the blend alone and with T-bills.
* Most of the smaller drawdown comes from holding fewer stocks. For the own
  blend T-bills take off 4.0 points, gold and trend 1.1 more. What they add
  is mainly return: 13.95% a year against 12.76% (SPY 13.98%).
* The two did not work at the same time. A fifth in trend alone added 0.15
  and 0.12 to the Sharpe before 2014 and 0.01 after; a fifth in gold alone
  -0.05 and +0.03 before and 0.12 after. Gold was picked knowing that it had
  just risen, so its good years prove little.
* Before December 2004 gold is a monthly average price, which understates its
  swings, and the 1% a year for trading the trend factor is a guess.

### Does the 80/10/10 mix hold up with funds one can buy?

[results/real_funds/real_funds.md](results/real_funds/real_funds.md) builds
the mix of the previous section from real funds: 40% momentum, 40% low
volatility, 10% gold, 10% trend. The test in euros, with funds sold in
Europe, decides; American funds in dollars reach further back. The protocol
was committed before the first run. The mix had to stay within one point a
year of the S&P 500 fund and make the drawdown at least a quarter smaller.
**It does not hold up: the drawdown shrinks, but the return falls too far
behind.** Return a year, Sharpe ratio and drawdown on month-ends:

| Portfolio | In euros, 2017-10 to 2026-11 | In dollars, 2013-05 to 2026-04 |
| --- | ---: | ---: |
| S&P 500 fund | 14.89% / 0.96 / -17.6% | 14.21% / 0.88 / -23.9% |
| Half momentum fund, half low-volatility fund | 12.69% / 0.83 / -16.9% | 12.95% / 0.87 / -22.2% |
| 80% of that, 20% cash | 10.44% / 0.83 / -13.7% | 10.76% / 0.87 / -17.9% |
| **80% of that, 10% gold, 10% trend** | 12.05% / 0.94 / -13.0% | 11.92% / 0.95 / -15.9% |

* The mix trails by 2.8 points a year in euros and 2.3 in dollars. The
  stock funds alone trail by 2.2 and 1.3: the lead of the project's own
  blend, 1.4 points on month-ends, is not to be had with these funds.
* In euros the index with cash, at the volatility of the mix, has a
  drawdown of -14.4% and the Sharpe of the index, 0.96. The mix gains 1.4
  points of drawdown over it and has a Sharpe of 0.94.
* Gold and trend did help once more: +0.11 [+0.00, +0.22] in Sharpe over
  cash in euros, +0.08 [-0.03, +0.18] in dollars. In euros that was gold;
  the trend fund returned 2.52% a year with a drawdown of -33.5%.
* Nine and thirteen years prove little: every interval against the index
  contains zero. Commissions and taxes of the owner are left out.
* The fund prices are licensed and not in git; `data/raw/funds` needs one
  CSV per fund to run `scripts/validate_real_funds.py`.

### Does a plain index with gold and trend following fall less?

[results/index_gold_trend/index_gold_trend.md](results/index_gold_trend/index_gold_trend.md)
drops the stock funds that failed above: 80% US stock market, 10% gold, 10%
trend, in dollars since 1985 and in euros since 1999. The mix was found by
looking at the study above, so the protocol, committed before the first run,
asks for more: the same two bars in both currencies (at most one point a
year behind, a drawdown at least a quarter smaller) and the goal in all four
tests. **It misses, by a little, so it is not adopted.** Return a year,
Sharpe ratio and drawdown on month-ends:

| Portfolio | In dollars, 1985-01 to 2026-05 | In euros, 1999-02 to 2026-05 |
| --- | ---: | ---: |
| US stock market | 12.01% / 0.61 / -50.3% | 8.94% / 0.53 / -58.2% |
| 80% index, 20% cash | 10.42% / 0.61 / -42.2% | 7.63% / 0.53 / -46.3% |
| **80% index, 10% gold, 10% trend** | 11.60% / 0.69 / -39.9% | 9.08% / 0.63 / -41.5% |

* In euros both bars are met. In dollars the drawdown is a fifth smaller,
  not a quarter.
* The goal is met in three tests of four. Before 1994 the drawdown equals
  that of the index with cash at the same volatility, -24.3%.
* Against the index the Sharpe is higher in all four tests, and over both
  whole spans by more than chance explains: +0.08 [+0.04, +0.13] in dollars,
  +0.11 [+0.06, +0.16] in euros.
* Most of the smaller drawdown again comes from holding fewer stocks. Gold
  and trend add 2.3 points in dollars and 4.8 in euros to what cash does,
  and 1.2 and 1.5 points of return a year.
* The two took turns: trend carried the years before 2014, gold the years
  since. Alone, the trend fund returned 1.91% a year from 2014 on.

### Does that mix survive costs and tax in euros?

[results/index_mix_costs/index_mix_costs.md](results/index_mix_costs/index_mix_costs.md)
takes the mix of the previous section, 80% index, 10% gold, 10% trend, and
charges it what a private holder pays: commissions, half the bid-ask gap and
tax on realised gains. The shares are reset once a year, in December. The
protocol was committed before the first run. In six cases (30,000 and 100,000
euros; 0%, 20% and 30% tax) the mix had to meet the two bars of the previous
section and beat 80% index, 20% cash in return and drawdown. **It does in all
six.** Return a year after the final sale and drawdown on month-ends, for
30,000 euros from 1999-02 to 2026-05:

| Portfolio | No tax | 20% tax | 30% tax |
| --- | ---: | ---: | ---: |
| US stock market, bought once | 8.93% / -58.2% | 8.14% / -58.2% | 7.68% / -58.2% |
| 80% index, 20% cash | 7.75% / -45.5% | 6.89% / -45.9% | 6.41% / -46.1% |
| **80% index, 10% gold, 10% trend, reset yearly** | 9.14% / -41.0% | 8.15% / -41.4% | 7.59% / -41.6% |
| The same, reset monthly | 8.91% / -41.9% | 7.77% / -42.5% | 7.14% / -42.8% |

* Once a year is enough. Without costs it did as well as monthly resets, and
  after them it kept 0.2 to 0.5 points a year more. Any other month than
  December passes too.
* Commissions and spreads hardly matter: 667 euros in 27 years. Tax takes the
  small lead over the index; what is left is the smaller drawdown.
* Real funds did less well. From 2017-10 to 2026-11 the mix returned 13.78%
  before tax with a drawdown of -14.3%, the S&P 500 fund 14.87% with -17.6%.
  It would miss both bars there, though it earned more than with cash.
* The years are those that suggested the mix, so this shows that costs do not
  spoil it, not that it will work again. The near miss in dollars stands.
* Tax is a flat rate on gains when a fund is sold. Real tax law differs from
  country to country.

### What the studies deliberately did **not** cover

* No walk-forward / out-of-sample for the single factors — there is no
  point doing OOS on a near-zero in-sample point estimate.
* No search across formation / holding period variations — motivated
  parameter search at this point. The one later selling rule came from a
  paper.
* No blends of more than two factors on our own data. Profitability and
  value were tried on library portfolios only and did not earn a signal.
* No tax modelling for our own stock portfolios — adding it would only
  sharpen the negative conclusion (top-decile rebalances realise
  short-term gains).

## Tech stack

- Python 3.12, managed by [uv](https://github.com/astral-sh/uv)
- PostgreSQL 16 (via Docker Compose locally)
- Parquet (via PyArrow + Polars) for time-series at rest
- pydantic + pydantic-settings for config
- structlog for JSON logging
- ruff + mypy strict for lint / types
- pytest (with branch coverage on the data layer)

Libraries are added per build step, not up-front, to keep the dependency surface minimal.

## Local setup

Prerequisites: Python 3.12+ (uv will manage the actual interpreter), [uv](https://github.com/astral-sh/uv), Docker Desktop, Git.

All commands below run in the root of the repository.

```powershell
# 1. clone
git clone https://github.com/AlexEST/equity-research.git
cd equity-research

# 2. install deps (creates .venv with Python 3.12 pinned via uv)
uv sync

# 3. environment
Copy-Item .env.example .env
# edit .env for any local overrides

# 4. start Postgres
docker compose up -d

# 5. apply DB migrations
uv run alembic upgrade head

# 6. install pre-commit hooks
uv run pre-commit install

# 7. run the test suite (DB-backed tests are tagged `integration`)
uv run pytest                        # all tests (Postgres must be running)
uv run pytest -m "not integration"   # smoke only, no DB needed
```

### Day-to-day

```powershell
uv run alembic revision -m "add foo"   # new migration
uv run alembic upgrade head            # apply pending migrations
uv run alembic downgrade -1            # roll back one migration
uv run pytest                          # tests
uv run ruff check                      # lint
uv run ruff format                     # format
uv run mypy                            # types (strict)
```

### Ingest data end-to-end

```powershell
# .env: set EDGAR_USER_AGENT to a real "Org Name contact@example.com" string
# (SEC requires identifying contact info on every request).

# 1. EODHD: load the list of US securities (NYSE / NASDAQ / AMEX,
#    common + preferred, active + delisted).
uv run python -m scripts.ingest_eodhd --mode universe

# 2. EODHD: per-ticker daily prices, splits and dividends. The script
#    iterates the active universe and ingests one ticker at a time.
#    (ingest_eodhd --mode prices without --ticker loads a short sample only.)
uv run python -m scripts.backfill_all_prices

# 3. CIK resolver: link EODHD securities to SEC CIKs by matching against
#    SEC's company_tickers_exchange.json and an override CSV.
#    Default is dry-run; --apply commits UPDATEs to securities.cik.
uv run python -m scripts.resolve_ciks
uv run python -m scripts.resolve_ciks --apply

# 4. Select EDGAR backfill scope (median ADV60 >= $10M over 2020-2024),
#    write data/edgar_backfill_scope.csv, preview top-50 + bottom-50.
uv run python -m scripts.select_backfill_scope

# 5. EDGAR: ingest fundamentals for every CIK in the scope CSV.
uv run python -m scripts.ingest_edgar `
    --cik-file data/edgar_backfill_scope.csv --commit-per-cik

# 6. (Optional) Seed and price benchmark ETFs used by the combined report.
uv run python -m scripts.seed_spy
uv run python -m scripts.seed_factor_etfs
uv run python -m scripts.ingest_eodhd --mode prices --ticker SPY  --primary-exchange ARCA
uv run python -m scripts.ingest_eodhd --mode prices --ticker MTUM --primary-exchange BATS
uv run python -m scripts.ingest_eodhd --mode prices --ticker USMV --primary-exchange BATS
```

Cached EDGAR JSON lands under `data/raw/edgar/{submissions,companyfacts}/`
(gitignored); SEC's ticker-exchange snapshot lands under `data/raw/sec/`.
Re-running the parser/loader on the cache costs zero SEC requests; only
`--refresh` re-hits the API.

### Run a factor validation

```powershell
# Momentum + low-vol on top-1000 by mcap, default 2014-2024 window,
# flat 10 bps cost model.
uv run python -m scripts.validate_factor --factor momentum
uv run python -m scripts.validate_factor --factor low_vol

# Same, but with the mcap-tiered cost model (6 / 10 / 20 / 30 bps).
# Output dirs auto-suffix with _tiered so the flat baseline is preserved.
uv run python -m scripts.validate_factor --factor momentum --cost-model tiered

# Top-200 large-cap-only check.
uv run python -m scripts.validate_factor `
    --factor momentum --cost-model tiered --max-universe-size 200

# Combined 50/50 momentum + low-vol portfolio with monthly capital reset.
uv run python -m scripts.validate_combined
uv run python -m scripts.validate_combined --cost-model tiered

```

Each run writes a Markdown report, three PNGs, and a CSV of universe
sizes per rebalance. The cross-variant summary (`<factor>_strategy_summary.md`)
sits next to the per-variant report dirs.

### Rerun the later studies

Each script writes one Markdown report to `results/<study>/`. Its docstring
holds the protocol.

```powershell
# Public downloads only, no database.
uv run python -m scripts.validate_smaller_drawdown
uv run python -m scripts.validate_accounting_factors
uv run python -m scripts.validate_profitability_abroad
uv run python -m scripts.validate_index_gold_trend

# These two read the daily returns that validate_combined --cost-model tiered
# writes (committed). Market timing also needs the database and the prices.
uv run python -m scripts.validate_long_history
uv run python -m scripts.validate_timing

# The blend against SPY, with equal and with market-cap weights.
uv run python -m scripts.validate_combined --cost-model tiered --weighting equal `
    --end 2026-05-08 --output-dir results/blend_vs_spy/equal
uv run python -m scripts.validate_combined --cost-model tiered --weighting cap `
    --end 2026-05-08 --output-dir results/blend_vs_spy/cap
uv run python -m scripts.validate_blend

# Gold and trend following next to the blend; needs the cap-weighted run above.
uv run python -m scripts.validate_gold_and_trend

# Selling later; needs both runs above and the same two with the rule.
uv run python -m scripts.validate_combined --cost-model tiered --weighting equal `
    --hold-deciles 2 --end 2026-05-08 --output-dir results/holding_buffer/equal
uv run python -m scripts.validate_combined --cost-model tiered --weighting cap `
    --hold-deciles 2 --end 2026-05-08 --output-dir results/holding_buffer/cap
uv run python -m scripts.validate_holding_buffer

# Real funds; needs one price file per fund in data/raw/funds, not in git.
uv run python -m scripts.validate_real_funds

# The index mix after costs and tax; needs the same price files.
uv run python -m scripts.validate_index_mix_costs
```

The public series come from the Ken French library, FRED, the World Bank,
the GLD fund, AQR and the European Central Bank. They are downloaded once
and cached under `data/raw/`. The modules in
[src/equity_research/data/factors/](src/equity_research/data/factors/)
describe each source and its limits.

See [docs/schema.md](docs/schema.md) for the bitemporal-query rationale,
[docs/data-sources.md](docs/data-sources.md) for the vendor-convention
notes (including the EODHD ``close`` / ``adjusted_close`` / ``volume``
alignment subtlety that drives the universe-rule ADV formula), and
[src/equity_research/data/ingestion/edgar/](src/equity_research/data/ingestion/edgar/)
for module-level docstrings on each ingestion stage.

## Repository layout

```
equity-research/
├── pyproject.toml                  # dependencies, ruff, mypy, pytest config
├── docker-compose.yml              # local Postgres 16
├── alembic.ini                     # migration config
├── alembic/versions/               # migration scripts
├── .pre-commit-config.yaml         # ruff, mypy, hygiene hooks
├── .env.example                    # template for local secrets
├── docs/
│   ├── schema.md                   # bitemporal data model rationale
│   └── data-sources.md             # EODHD + EDGAR conventions, ADV formula
├── data/
│   └── cik_overrides.csv           # operator-maintained CIK exceptions
├── scripts/
│   ├── ingest_eodhd.py             # EODHD universe + prices + CAs
│   ├── backfill_all_prices.py      # prices + CAs of every active security
│   ├── ingest_edgar.py             # SEC EDGAR fundamentals (per CIK or CSV)
│   ├── resolve_ciks.py             # SEC ticker file -> securities.cik
│   ├── select_backfill_scope.py    # pick CIKs to backfill by liquidity
│   ├── seed_spy.py                 # SPY benchmark security row
│   ├── seed_factor_etfs.py         # MTUM + USMV benchmark rows
│   ├── validate_factor.py          # per-factor LO + LS validation
│   ├── validate_combined.py        # 50/50 momentum + low-vol portfolio
│   ├── validate_timing.py          # market timing against SPY
│   ├── validate_long_history.py    # both ideas on Ken French portfolios
│   ├── validate_blend.py           # cap-weighted blend against SPY
│   ├── validate_smaller_drawdown.py     # index return, smaller drawdown
│   ├── validate_accounting_factors.py   # profitability and value
│   ├── validate_profitability_abroad.py # profitability in Europe and Japan
│   ├── validate_holding_buffer.py       # selling later
│   ├── validate_gold_and_trend.py       # blend + gold + trend following
│   ├── validate_real_funds.py           # the same mix with real funds
│   ├── validate_index_gold_trend.py     # index + gold + trend following
│   └── validate_index_mix_costs.py      # the same after costs and tax
├── src/equity_research/
│   ├── config.py                   # pydantic-settings, .env, defaults
│   ├── logging.py                  # structlog JSON
│   ├── data/
│   │   ├── ingestion/
│   │   │   ├── edgar/              # SEC EDGAR loader + CIK resolver
│   │   │   └── eodhd/              # EODHD universe / prices / CA loaders
│   │   ├── access/                 # point-in-time share counts
│   │   ├── factors/                # mcap panel; French, FRED, ECB, gold, trend, fund prices
│   │   └── storage/                # DB models, session helpers
│   ├── universe/                   # builder + PIT data access readers
│   ├── signals/                    # Momentum 12-1, Low-Vol 252
│   ├── portfolio/                  # decile portfolios (equal or cap weights), market timing
│   ├── backtester/                 # engine, costs (flat + mcap-tiered), returns, results, a private holder's account
│   ├── reporting/                  # tearsheet and plots
│   └── validation/                 # walk-forward, Sharpe difference intervals
├── results/                        # committed reports, one folder per study
│   └── step_2_realistic_costs_decision.md   # closes single-factor work
└── tests/                          # mirrors src/ and scripts/
```

## Conventions

- `src/` layout (no `equity_research/` at repo root) so test imports always go through the installed package.
- Type hints everywhere; `mypy --strict` is enforced.
- New modules ship with tests in the same commit; data-layer coverage target is >80%.
- Notebooks are exploratory only and not committed (`notebooks/scratch/` is gitignored). Anything reusable migrates to `src/`.
