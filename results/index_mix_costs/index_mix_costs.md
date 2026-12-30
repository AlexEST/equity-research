# The index with gold and trend after costs and tax

The protocol was fixed before the first run; see
`scripts/validate_index_mix_costs.py`. The mix holds 80% US stock market, 10% gold
and 10% trend following, in euros, and is reset once a year, in December.

**Worth holding in euros after costs and tax: yes.**

- **Holds up** (at most 1 point a year behind the index and a drawdown at least a quarter smaller, in all six cases): **yes**
- **Beats cash** (earns more and falls less than 80% index, 20% cash, in all six cases): **yes**

Each cell is the return a year after the final sale and the largest drawdown.
Drawdowns are measured on month-ends. Tax is a flat rate on realised gains; real
tax law differs from country to country.

## Since 1999, the test that decides: 1999-02 to 2026-05

| Case | Index | 80% index, 20% cash | **Mix, reset yearly** | Mix, reset monthly |
|---|---|---|---|---|
| No costs, no tax | 8.94% / -58.2% | 7.77% / -45.4% | 9.17% / -40.9% | 9.08% / -41.5% |
| 30,000 euros, 0% tax | 8.93% / -58.2% | 7.75% / -45.5% | 9.14% / -41.0% | 8.91% / -41.9% |
| 30,000 euros, 20% tax | 8.14% / -58.2% | 6.89% / -45.9% | 8.15% / -41.4% | 7.77% / -42.5% |
| 30,000 euros, 30% tax | 7.68% / -58.2% | 6.41% / -46.1% | 7.59% / -41.6% | 7.14% / -42.8% |
| 100,000 euros, 0% tax | 8.93% / -58.2% | 7.76% / -45.4% | 9.16% / -40.9% | 9.00% / -41.7% |
| 100,000 euros, 20% tax | 8.14% / -58.2% | 6.90% / -45.9% | 8.16% / -41.4% | 7.85% / -42.3% |
| 100,000 euros, 30% tax | 7.68% / -58.2% | 6.41% / -46.1% | 7.60% / -41.6% | 7.21% / -42.6% |

## What the mix pays

Euros over the whole span, the final sale included; for the index in brackets.

| Case | Order costs | Tax | Left after the sale |
|---|---|---|---|
| 30,000 euros, 0% tax | 667 (341) | 0 (0) | 327,860 (310,745) |
| 30,000 euros, 20% tax | 636 (341) | 56,383 (56,149) | 255,531 (254,596) |
| 30,000 euros, 30% tax | 623 (341) | 82,167 (84,224) | 221,724 (226,522) |
| 100,000 euros, 0% tax | 1,617 (1,137) | 0 (0) | 1,096,563 (1,035,817) |
| 100,000 euros, 20% tax | 1,522 (1,137) | 188,549 (187,163) | 854,196 (848,654) |
| 100,000 euros, 30% tax | 1,474 (1,137) | 274,704 (280,745) | 740,977 (755,072) |

## The month of the yearly reset: 30,000 euros, 30% tax

| Reset at the end of | Mix | Holds up | Beats cash |
|---|---|---|---|
| January | 7.61% / -41.3% | yes | yes |
| February | 7.66% / -41.3% | yes | yes |
| March | 7.67% / -40.8% | yes | yes |
| April | 7.53% / -40.7% | yes | yes |
| May | 7.53% / -41.1% | yes | yes |
| June | 7.53% / -41.4% | yes | yes |
| July | 7.52% / -41.4% | yes | yes |
| August | 7.51% / -41.4% | yes | yes |
| September | 7.54% / -41.5% | yes | yes |
| October | 7.53% / -41.7% | yes | yes |
| November | 7.52% / -42.0% | yes | yes |
| December | 7.59% / -41.6% | yes | yes |

## Real funds, shown only: 2017-10 to 2026-11

| Case | Index | 80% index, 20% cash | **Mix, reset yearly** | Mix, reset monthly |
|---|---|---|---|---|
| No costs, no tax | 14.89% / -17.6% | 12.29% / -14.2% | 13.81% / -14.3% | 13.80% / -14.5% |
| 30,000 euros, 0% tax | 14.87% / -17.6% | 12.25% / -14.2% | 13.78% / -14.3% | 13.56% / -14.5% |
| 30,000 euros, 20% tax | 12.94% / -17.6% | 10.49% / -14.2% | 11.86% / -14.2% | 11.58% / -14.7% |
| 30,000 euros, 30% tax | 11.86% / -17.6% | 9.53% / -14.2% | 10.81% / -14.2% | 10.50% / -14.8% |
| 100,000 euros, 0% tax | 14.87% / -17.6% | 12.25% / -14.2% | 13.78% / -14.3% | 13.69% / -14.5% |
| 100,000 euros, 20% tax | 12.94% / -17.6% | 10.50% / -14.2% | 11.87% / -14.2% | 11.68% / -14.7% |
| 100,000 euros, 30% tax | 11.86% / -17.6% | 9.53% / -14.2% | 10.82% / -14.2% | 10.59% / -14.8% |

## Real funds as far back as their prices go, shown only: 2015-01 to 2026-11

| Case | Index | 80% index, 20% cash | **Mix, reset yearly** | Mix, reset monthly |
|---|---|---|---|---|
| No costs, no tax | 13.74% / -17.6% | 11.27% / -14.2% | 12.56% / -14.3% | 12.60% / -14.5% |
| 30,000 euros, 0% tax | 13.72% / -17.6% | 11.24% / -14.2% | 12.52% / -14.3% | 12.39% / -14.5% |
| 30,000 euros, 20% tax | 12.10% / -17.6% | 9.73% / -14.2% | 10.91% / -14.2% | 10.67% / -14.7% |
| 30,000 euros, 30% tax | 11.19% / -17.6% | 8.90% / -14.3% | 10.01% / -14.2% | 9.73% / -14.8% |
| 100,000 euros, 0% tax | 13.72% / -17.6% | 11.24% / -14.2% | 12.53% / -14.3% | 12.50% / -14.5% |
| 100,000 euros, 20% tax | 12.10% / -17.6% | 9.74% / -14.2% | 10.92% / -14.2% | 10.76% / -14.7% |
| 100,000 euros, 30% tax | 11.19% / -17.6% | 8.90% / -14.3% | 10.02% / -14.2% | 9.81% / -14.8% |
