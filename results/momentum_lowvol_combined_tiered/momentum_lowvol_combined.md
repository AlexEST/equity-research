# Combined 50/50 momentum + low-vol portfolio

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000 (split 50/50 between sleeves)
**Universe rule:** top-1000 by market cap,
10% buffer band; price >= $5,
ADV60 >= $5,000,000, mcap >= $1,000,000,000.
**Rebalance:** monthly (both sleeves) + capital reset to 50/50 on the same dates.
**Sleeve costs:** default `TransactionCostConfig` (10 bps round-trip,
50 bps annual short borrow — N/A here since both sleeves are long-only).
**Sleeve-to-sleeve transfer:** **10.0 bps** on each
50/50 reset, applied to the dollars that actually move.

## Headline decision

**Adding the momentum sleeve is roughly neutral.** Combined Sharpe **0.55** vs low-vol-only **0.54** (Δ +0.02); the diversification benefit is real but the cost drag of the momentum sleeve offsets it.

* Sleeve-to-sleeve correlation (monthly): **+0.655**.
  Lower correlation drives the diversification benefit; if this is
  close to 1.0 the two sleeves are running similar bets.
* Combined annualised return: **+12.20%**
  (vs low-vol-only **+10.25%**, momentum-only
  **+13.28%**).
* Combined max drawdown: **-37.80%**
  (vs low-vol-only **-40.85%**).
* Total sleeve-to-sleeve transfer cost over the window:
  **$287** over
  **132** rebalances.

## Side-by-side (net of all costs)

| Strategy | Total return | Annualised | Vol | Sharpe | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +252.04% | +12.20% | 19.93% | 0.55 | -37.80% |
| Momentum 12-1 LO | +289.56% | +13.28% | 27.77% | 0.50 | -37.81% |
| Low Vol 252 LO | +189.91% | +10.25% | 15.94% | 0.54 | -40.85% |
| SPY | +288.81% | +13.16% | 17.13% | 0.66 | -33.72% |
| MTUM | +297.64% | +13.39% | 19.57% | 0.61 | -34.08% |
| USMV | +211.17% | +10.89% | 14.21% | 0.62 | -33.10% |

## Monthly correlation matrix

| | Combined | Momentum | Low-vol | SPY | MTUM | USMV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Combined** | +1.00 | +0.95 | +0.86 | +0.85 | +0.84 | +0.85 |
| **Momentum** | +0.95 | +1.00 | +0.65 | +0.77 | +0.80 | +0.68 |
| **Low-vol** | +0.86 | +0.65 | +1.00 | +0.80 | +0.74 | +0.93 |
| **SPY** | +0.85 | +0.77 | +0.80 | +1.00 | +0.89 | +0.91 |
| **MTUM** | +0.84 | +0.80 | +0.74 | +0.89 | +1.00 | +0.85 |
| **USMV** | +0.85 | +0.68 | +0.93 | +0.91 | +0.85 | +1.00 |

## CAPM regressions vs SPY (monthly)

| Strategy | Beta | Monthly alpha | Annualised alpha | Alpha t-stat | Annualised CI (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 50/50 | +1.048 | -0.0008 | -0.93% | -0.33 | [-6.49%, +4.62%] |
| Momentum sleeve (LO) | +1.274 | -0.0010 | -1.16% | -0.25 | [-10.40%, +8.08%] |
| Low-vol sleeve (LO) | +0.823 | -0.0006 | -0.68% | -0.25 | [-6.02%, +4.65%] |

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
(**+0.655**) is the load-bearing diversification number.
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
* No per-mcap-tier cost differentiation — flat 10 bps round-trip
  across all names in both sleeves. The variable-cost work in step 2
  of the roadmap is its own follow-up.
* No allocation-size optimisation. The 50/50 split is the deliberate
  "to start" choice the user named; risk-parity or signal-strength-
  weighted blends are out of scope.
