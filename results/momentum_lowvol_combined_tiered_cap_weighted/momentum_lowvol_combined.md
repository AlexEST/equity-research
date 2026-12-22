# Combined 50/50 momentum + low-vol portfolio

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000 (split 50/50 between sleeves)
**Universe rule:** top-1000 by market cap,
10% buffer band; price >= $5,
ADV60 >= $5,000,000, mcap >= $1,000,000,000.
**Rebalance:** monthly (both sleeves) + capital reset to 50/50 on the same dates.
**Weights inside each sleeve:** market cap, an issuer's cap split between its share classes.
**Sleeve costs:** 6 to 30 bps round-trip by market cap (`MCapTieredCostConfig`).
**Sleeve-to-sleeve transfer:** **10.0 bps** on each
50/50 reset, applied to the dollars that actually move.

## Headline decision

**Adding the momentum sleeve helps.** Combined Sharpe of **0.76** is above the low-vol-only baseline of **0.72** by **+0.04**.

* Sleeve-to-sleeve correlation (monthly): **+0.600**.
  Lower correlation drives the diversification benefit; if this is
  close to 1.0 the two sleeves are running similar bets.
* Combined annualised return: **+14.51%**
  (vs low-vol-only **+11.10%**, momentum-only
  **+17.32%**).
* Combined max drawdown: **-31.61%**
  (vs low-vol-only **-30.97%**).
* Total sleeve-to-sleeve transfer cost over the window:
  **$262** over
  **132** rebalances.

## Side-by-side (net of all costs)

| Strategy | Total return | Annualised | Vol | Sharpe | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +338.85% | +14.51% | 17.80% | 0.76 | -31.61% |
| Momentum 12-1 LO | +470.68% | +17.32% | 25.35% | 0.70 | -36.15% |
| Low Vol 252 LO | +215.19% | +11.10% | 13.75% | 0.72 | -30.97% |
| SPY | +288.81% | +13.16% | 17.13% | 0.72 | -33.72% |
| MTUM | +297.64% | +13.39% | 19.57% | 0.66 | -34.08% |
| USMV | +211.17% | +10.89% | 14.21% | 0.69 | -33.10% |

## Monthly correlation matrix

| | Combined | Momentum | Low-vol | SPY | MTUM | USMV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Combined** | +1.00 | +0.94 | +0.83 | +0.90 | +0.95 | +0.86 |
| **Momentum** | +0.94 | +1.00 | +0.60 | +0.80 | +0.90 | +0.67 |
| **Low-vol** | +0.83 | +0.60 | +1.00 | +0.83 | +0.77 | +0.93 |
| **SPY** | +0.90 | +0.80 | +0.83 | +1.00 | +0.89 | +0.91 |
| **MTUM** | +0.95 | +0.90 | +0.77 | +0.89 | +1.00 | +0.85 |
| **USMV** | +0.86 | +0.67 | +0.93 | +0.91 | +0.85 | +1.00 |

## CAPM regressions vs SPY (monthly)

| Strategy | Beta | Monthly alpha | Annualised alpha | Alpha t-stat | Annualised CI (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +0.875 | +0.0021 | +2.53% | +1.35 | [-1.15%, +6.21%] |
| Momentum sleeve (LO) | +1.071 | +0.0029 | +3.54% | +0.98 | [-3.52%, +10.59%] |
| Low-vol sleeve (LO) | +0.679 | +0.0013 | +1.54% | +0.77 | [-2.40%, +5.49%] |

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
(**+0.600**) is the load-bearing diversification number.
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
