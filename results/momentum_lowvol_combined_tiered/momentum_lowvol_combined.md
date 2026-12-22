# Combined 50/50 momentum + low-vol portfolio

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000 (split 50/50 between sleeves)
**Universe rule:** top-1000 by market cap,
10% buffer band; price >= $5,
ADV60 >= $5,000,000, mcap >= $1,000,000,000.
**Rebalance:** monthly (both sleeves) + capital reset to 50/50 on the same dates.
**Weights inside each sleeve:** equal.
**Sleeve costs:** 6 to 30 bps round-trip by market cap (`MCapTieredCostConfig`).
**Sleeve-to-sleeve transfer:** **10.0 bps** on each
50/50 reset, applied to the dollars that actually move.

## Headline decision

**Adding the momentum sleeve hurts.** Combined Sharpe of **0.62** is below the low-vol-only baseline of **0.65** by **-0.03**. The momentum sleeve drags the book.

* Sleeve-to-sleeve correlation (monthly): **+0.665**.
  Lower correlation drives the diversification benefit; if this is
  close to 1.0 the two sleeves are running similar bets.
* Combined annualised return: **+11.50%**
  (vs low-vol-only **+10.23%**, momentum-only
  **+12.13%**).
* Combined max drawdown: **-38.46%**
  (vs low-vol-only **-39.31%**).
* Total sleeve-to-sleeve transfer cost over the window:
  **$227** over
  **132** rebalances.

## Side-by-side (net of all costs)

| Strategy | Total return | Annualised | Vol | Sharpe | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +228.29% | +11.50% | 17.80% | 0.62 | -38.46% |
| Momentum 12-1 LO | +248.45% | +12.13% | 24.55% | 0.53 | -38.78% |
| Low Vol 252 LO | +189.23% | +10.23% | 14.32% | 0.65 | -39.31% |
| SPY | +288.81% | +13.16% | 17.13% | 0.72 | -33.72% |
| MTUM | +297.64% | +13.39% | 19.57% | 0.66 | -34.08% |
| USMV | +211.17% | +10.89% | 14.21% | 0.69 | -33.10% |

## Monthly correlation matrix

| | Combined | Momentum | Low-vol | SPY | MTUM | USMV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Combined** | +1.00 | +0.95 | +0.86 | +0.89 | +0.89 | +0.87 |
| **Momentum** | +0.95 | +1.00 | +0.67 | +0.81 | +0.86 | +0.72 |
| **Low-vol** | +0.86 | +0.67 | +1.00 | +0.82 | +0.75 | +0.94 |
| **SPY** | +0.89 | +0.81 | +0.82 | +1.00 | +0.89 | +0.91 |
| **MTUM** | +0.89 | +0.86 | +0.75 | +0.89 | +1.00 | +0.85 |
| **USMV** | +0.87 | +0.72 | +0.94 | +0.91 | +0.85 | +1.00 |

## CAPM regressions vs SPY (monthly)

| Strategy | Beta | Monthly alpha | Annualised alpha | Alpha t-stat | Annualised CI (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +0.936 | -0.0006 | -0.68% | -0.31 | [-4.90%, +3.55%] |
| Momentum sleeve (LO) | +1.163 | -0.0015 | -1.83% | -0.49 | [-9.11%, +5.45%] |
| Low-vol sleeve (LO) | +0.710 | +0.0004 | +0.50% | +0.22 | [-3.83%, +4.82%] |

**Significance read:** an alpha t-stat with absolute value above 2
clears the conventional bar for "alpha is distinguishable from zero
on this sample". A 95% CI that includes zero means the realised
alpha is statistically indistinguishable from noise.

## Cumulative return chart

![Equity combined](equity_combined.png)

## Drawdown

![Drawdown combined](drawdown_combined.png)

## Sleeve weights (drift between resets)

![Sleeve weights](sleeve_weights.png)

## Interpretation

For a retail allocator deciding between **MTUM + USMV at fixed
ratios** vs **building the two sleeves in-house from the top-1000
universe**, the relevant comparisons are in the side-by-side above.
The retail-ETF benchmarks (MTUM, USMV) deliver factor-tilted
exposure with low management fees but include some of the
construction inefficiencies of broad-cap underlying indices; the
in-house sleeves trade a tighter top-decile universe but pay
explicit transaction costs (and would pay tax drag and tracking
costs that the ETF wrapper absorbs).

The book-level monthly correlation between the two sleeves
(**+0.665**) is the load-bearing diversification number.
Low correlation means the combined book's volatility falls below
the simple average of the two sleeves' vols (true diversification);
high correlation means the two are essentially running the same
bet and combining them produces little risk-adjusted improvement.

## Files

* `momentum_lowvol_combined.md` — this report
* `equity_combined.png` — combined + sleeve + ETF cumulative-return chart
* `drawdown_combined.png` — combined net drawdown
* `sleeve_weights.png` — drift of sleeve weights between monthly resets

## What is intentionally not in this report

* No walk-forward; this is a single-window backtest.
* No allocation-size optimisation. The 50/50 split is the deliberate
  "to start" choice the user named; risk-parity or signal-strength-
  weighted blends are out of scope.
