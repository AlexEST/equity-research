# Selling later: hold a stock to the top 20% of the signal

Half momentum, half low volatility, top 1000 US stocks, monthly, after tiered
costs. The protocol was fixed before the first run; see the docstring of
`scripts/validate_holding_buffer.py`.

- **Worth doing** (higher Sharpe in both blends over the whole span): **no**
- **Proven** (95% interval above zero in both): **no**
- **Keeps the goal** (market-cap weights against SPY, both periods): **no**

Net gain = costs saved + change of the return before costs. The second part comes
from which stocks the rule kept, and much of it is luck.

## Market-cap weights

| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD | Costs p.a. | Goal |
|---|---|---|---|---|---|---|---|
| Whole span | SPY | 14.17% | 17.3% | 0.75 | -33.7% | - | - |
| Whole span | Sold at once | 15.96% | 18.0% | 0.81 | -31.5% | 0.74% | higher return than SPY |
| Whole span | Held to the top 20% | 13.43% | 17.6% | 0.70 | -32.3% | 0.59% | no |
| 2014-2024 | SPY | 13.47% | 17.2% | 0.73 | -33.7% | - | - |
| 2014-2024 | Sold at once | 14.63% | 17.8% | 0.77 | -31.5% | 0.77% | higher return than SPY |
| 2014-2024 | Held to the top 20% | 12.68% | 17.5% | 0.68 | -32.3% | 0.61% | no |
| From 2025 on | SPY | 19.99% | 18.2% | 0.87 | -18.8% | - | - |
| From 2025 on | Sold at once | 27.34% | 19.6% | 1.13 | -18.2% | 0.50% | higher return than SPY |
| From 2025 on | Held to the top 20% | 19.66% | 18.8% | 0.84 | -19.0% | 0.37% | no |

| Period | Costs saved | Return before costs | Net gain | Sharpe difference |
|---|---|---|---|---|
| Whole span | +0.15% | -2.68% | -2.53% | -0.111 [-0.192, -0.032] |
| 2014-2024 | +0.16% | -2.10% | -1.94% | -0.086 [-0.158, -0.014] |
| From 2025 on | +0.13% | -7.81% | -7.68% | -0.291 [-0.629, +0.109] |

## Equal weights

| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD | Costs p.a. | Goal |
|---|---|---|---|---|---|---|---|
| Whole span | SPY | 14.17% | 17.3% | 0.75 | -33.7% | - | - |
| Whole span | Sold at once | 12.87% | 17.8% | 0.67 | -38.4% | 0.97% | no |
| Whole span | Held to the top 20% | 12.24% | 17.7% | 0.64 | -39.1% | 0.86% | no |
| 2014-2024 | SPY | 13.47% | 17.2% | 0.73 | -33.7% | - | - |
| 2014-2024 | Sold at once | 11.49% | 17.8% | 0.61 | -38.4% | 1.00% | no |
| 2014-2024 | Held to the top 20% | 11.24% | 17.6% | 0.61 | -39.1% | 0.88% | no |
| From 2025 on | SPY | 19.99% | 18.2% | 0.87 | -18.8% | - | - |
| From 2025 on | Sold at once | 24.70% | 18.2% | 1.08 | -16.9% | 0.69% | higher return than SPY |
| From 2025 on | Held to the top 20% | 20.70% | 17.8% | 0.92 | -17.0% | 0.62% | higher return than SPY |

| Period | Costs saved | Return before costs | Net gain | Sharpe difference |
|---|---|---|---|---|
| Whole span | +0.11% | -0.74% | -0.63% | -0.027 [-0.075, +0.025] |
| 2014-2024 | +0.12% | -0.37% | -0.25% | -0.009 [-0.058, +0.044] |
| From 2025 on | +0.08% | -4.07% | -4.00% | -0.160 [-0.361, +0.037] |

## The two halves over the whole span

Turnover counts buys and sells: swapping the whole book once is 200%. The
commission is a part of the costs; its column was added after the first run.

| Blend | Half | Rule | Turnover p.a. | Names | Costs p.a. | Commission p.a. | Return p.a. | Sharpe |
|---|---|---|---|---|---|---|---|---|
| Market-cap weights | Momentum | Sold at once | 816% | 102 | 1.03% | 0.48% | 19.92% | 0.75 |
| Market-cap weights | Momentum | Held to the top 20% | 481% | 135 | 0.83% | 0.50% | 15.71% | 0.64 |
| Market-cap weights | Low volatility | Sold at once | 256% | 103 | 0.45% | 0.30% | 11.17% | 0.72 |
| Market-cap weights | Low volatility | Held to the top 20% | 116% | 144 | 0.33% | 0.25% | 10.51% | 0.66 |
| Equal weights | Momentum | Sold at once | 751% | 102 | 1.36% | 0.57% | 14.84% | 0.60 |
| Equal weights | Momentum | Held to the top 20% | 478% | 135 | 1.16% | 0.62% | 14.11% | 0.59 |
| Equal weights | Low volatility | Sold at once | 271% | 103 | 0.57% | 0.34% | 10.18% | 0.63 |
| Equal weights | Low volatility | Held to the top 20% | 137% | 144 | 0.54% | 0.40% | 9.82% | 0.60 |
