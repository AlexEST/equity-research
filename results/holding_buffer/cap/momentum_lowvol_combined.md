# Combined 50/50 momentum + low-vol portfolio

**Window:** 2014-01-01 -> 2026-05-08
**Initial capital:** 100,000 (split 50/50 between sleeves)
**Universe rule:** top-1000 by market cap,
10% buffer band; price >= $5,
ADV60 >= $5,000,000, mcap >= $1,000,000,000.
**Rebalance:** monthly (both sleeves) + capital reset to 50/50 on the same dates.
**Weights inside each sleeve:** market cap, an issuer's cap split between its share classes.
**Holding:** bought in the top 10% of the signal, sold below the top 20%.
**Sleeve costs:** 6 to 30 bps round-trip by market cap (`MCapTieredCostConfig`).
**Sleeve-to-sleeve transfer:** **10.0 bps** on each
50/50 reset, applied to the dollars that actually move.

## Headline decision

**Adding the momentum sleeve helps.** Combined Sharpe of **0.70** is above the low-vol-only baseline of **0.66** by **+0.04**.

* Sleeve-to-sleeve correlation (monthly): **+0.570**.
  Lower correlation drives the diversification benefit; if this is
  close to 1.0 the two sleeves are running similar bets.
* Combined annualised return: **+13.43%**
  (vs low-vol-only **+10.51%**, momentum-only
  **+15.71%**).
* Combined max drawdown: **-32.29%**
  (vs low-vol-only **-31.97%**).
* Total sleeve-to-sleeve transfer cost over the window:
  **$301** over
  **148** rebalances.

## Side-by-side (net of all costs)

| Strategy | Total return | Annualised | Vol | Sharpe | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +368.33% | +13.43% | 17.60% | 0.70 | -32.29% |
| Momentum 12-1 LO | +497.14% | +15.71% | 24.83% | 0.64 | -33.43% |
| Low Vol 252 LO | +239.95% | +10.51% | 13.74% | 0.66 | -31.97% |
| SPY | +396.45% | +13.88% | 17.25% | 0.74 | -33.72% |
| MTUM | +486.16% | +15.43% | 20.01% | 0.73 | -34.08% |
| USMV | +235.88% | +10.33% | 13.97% | 0.65 | -33.10% |

## Monthly correlation matrix

| | Combined | Momentum | Low-vol | SPY | MTUM | USMV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Combined** | +1.00 | +0.94 | +0.82 | +0.91 | +0.95 | +0.84 |
| **Momentum** | +0.94 | +1.00 | +0.57 | +0.82 | +0.93 | +0.63 |
| **Low-vol** | +0.82 | +0.57 | +1.00 | +0.81 | +0.72 | +0.95 |
| **SPY** | +0.91 | +0.82 | +0.81 | +1.00 | +0.88 | +0.87 |
| **MTUM** | +0.95 | +0.93 | +0.72 | +0.88 | +1.00 | +0.78 |
| **USMV** | +0.84 | +0.63 | +0.95 | +0.87 | +0.78 | +1.00 |

## CAPM regressions vs SPY (monthly)

| Strategy | Beta | Monthly alpha | Annualised alpha | Alpha t-stat | Annualised CI (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +0.888 | +0.0007 | +0.82% | +0.50 | [-2.41%, +4.04%] |
| Momentum sleeve (LO) | +1.105 | +0.0009 | +1.06% | +0.33 | [-5.31%, +7.43%] |
| Low-vol sleeve (LO) | +0.672 | +0.0005 | +0.59% | +0.30 | [-3.30%, +4.48%] |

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
(**+0.570**) is the load-bearing diversification number.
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
