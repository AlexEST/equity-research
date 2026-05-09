"""End-to-end tearsheet writer for a :class:`BacktestResults`.

Outputs a self-contained run directory under
``output_dir / run_name`` with:

* ``tearsheet.md`` — Markdown summary embedding the three plots.
* ``equity.png``, ``drawdown.png``, ``monthly_returns.png`` — plots.
* ``daily_returns.csv``, ``equity_curve.csv``,
  ``costs_per_rebalance.csv`` — raw exports for downstream analysis.

The format is intentionally the lowest-friction possible: a Markdown
file renders nicely in any IDE / Git host, the PNGs are a paste-into-
Slack-ready summary, the CSV exports unblock notebook follow-ups.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from equity_research.backtester.results import BacktestResults
from equity_research.logging import get_logger
from equity_research.reporting.plots import (
    plot_drawdown,
    plot_equity_curve,
    plot_monthly_returns_heatmap,
)

_log = get_logger(__name__)


def write_tearsheet(
    results: BacktestResults,
    *,
    output_dir: Path,
    run_name: str | None = None,
) -> Path:
    """Write the tearsheet under ``output_dir / run_name`` and return
    the run directory path.

    ``run_name`` defaults to a UTC timestamp so successive runs
    don't clobber each other.
    """
    run_name = run_name or datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
    run_dir = Path(output_dir) / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    plot_equity_curve(results.daily_portfolio_value, run_dir / "equity.png")
    plot_drawdown(results.daily_portfolio_value, run_dir / "drawdown.png")
    plot_monthly_returns_heatmap(results.daily_total_returns, run_dir / "monthly_returns.png")

    md_path = run_dir / "tearsheet.md"
    md_path.write_text(_render_markdown(results), encoding="utf-8")

    if not results.daily_total_returns.empty:
        results.daily_total_returns.to_csv(run_dir / "daily_returns.csv")
    if not results.daily_portfolio_value.empty:
        results.daily_portfolio_value.to_csv(run_dir / "equity_curve.csv")
    if not results.costs_per_rebalance.empty:
        results.costs_per_rebalance.to_csv(run_dir / "costs_per_rebalance.csv")

    _log.info(
        "reporting.tearsheet.written",
        run_dir=str(run_dir),
        total_return=results.total_return,
        sharpe=results.sharpe_ratio,
    )
    return run_dir


def _render_markdown(results: BacktestResults) -> str:
    cb = results.cost_breakdown
    return f"""# Backtest tearsheet

## Performance

| Metric                | Value |
| --------------------- | ----- |
| Total return          | {results.total_return:+.2%} |
| Annualised return     | {results.annualized_return:+.2%} |
| Annualised volatility | {results.annualized_volatility:.2%} |
| Sharpe ratio          | {results.sharpe_ratio:.2f} |
| Sortino ratio         | {results.sortino_ratio:.2f} |
| Max drawdown          | {results.max_drawdown:.2%} |
| Calmar ratio          | {results.calmar_ratio:.2f} |

## Costs

| Component       | Total (USD) |
| --------------- | ----------- |
| Spread + impact | {cb.get("spread_impact", 0.0):,.2f} |
| Commission      | {cb.get("commission", 0.0):,.2f} |
| Borrow          | {cb.get("borrow", 0.0):,.2f} |
| **Total**       | **{results.total_costs:,.2f}** |

Average annual turnover: {results.average_turnover_annual:.2%}

## Plots

![Equity curve](equity.png)

![Drawdown](drawdown.png)

![Monthly returns](monthly_returns.png)

## Files

* `tearsheet.md` — this report
* `equity.png` / `drawdown.png` / `monthly_returns.png` — plots
* `daily_returns.csv` — gross daily returns
* `equity_curve.csv` — net portfolio value
* `costs_per_rebalance.csv` — per-rebalance cost breakdown
"""


__all__ = ["write_tearsheet"]
