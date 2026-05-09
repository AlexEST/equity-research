"""Tests for :func:`write_tearsheet` and the plot helpers.

The matplotlib backend is forced to ``Agg`` inside the plot module
so these tests run without a display server. We assert on
*existence* and *non-emptiness* of the output files rather than on
pixel-exact rendering.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from equity_research.backtester.results import BacktestResults
from equity_research.reporting.plots import (
    plot_drawdown,
    plot_equity_curve,
    plot_monthly_returns_heatmap,
)
from equity_research.reporting.tearsheet import write_tearsheet


def _synthetic_results(periods: int = 120) -> BacktestResults:
    """Build a small but non-trivial BacktestResults: linear-up
    equity curve over 120 trading days with random daily returns
    around it."""
    idx = pd.date_range("2024-01-02", periods=periods, freq="B")
    returns = pd.Series(
        [0.001 if i % 2 == 0 else -0.0005 for i in range(periods)],
        index=idx,
        dtype="float64",
        name="portfolio_return",
    )
    equity = (1.0 + returns).cumprod() * 1_000_000.0
    excess = returns - 0.04 / 252.0
    costs = pd.DataFrame(
        {
            "spread_impact": [100.0, 110.0],
            "commission": [10.0, 12.0],
            "borrow": [0.0, 0.0],
            "total": [110.0, 122.0],
        },
        index=pd.to_datetime(["2024-03-29", "2024-06-28"]),
    )
    turnover = pd.Series(
        [1.0, 0.30],
        index=pd.to_datetime(["2024-03-29", "2024-06-28"]),
        name="turnover",
    )
    return BacktestResults(
        daily_total_returns=returns,
        daily_gross_returns=returns,
        daily_excess_returns=excess.rename("excess_return"),
        daily_portfolio_value=equity.rename("portfolio_value"),
        turnover_per_rebalance=turnover,
        costs_per_rebalance=costs,
    )


# ----- plot helpers ------------------------------------------------------


def test_plot_equity_curve_writes_png(tmp_path: Path) -> None:
    out = tmp_path / "equity.png"
    plot_equity_curve(_synthetic_results().daily_portfolio_value, out)
    assert out.exists()
    assert out.stat().st_size > 0


def test_plot_drawdown_writes_png(tmp_path: Path) -> None:
    out = tmp_path / "drawdown.png"
    plot_drawdown(_synthetic_results().daily_portfolio_value, out)
    assert out.exists()
    assert out.stat().st_size > 0


def test_plot_monthly_heatmap_writes_png(tmp_path: Path) -> None:
    out = tmp_path / "heatmap.png"
    plot_monthly_returns_heatmap(_synthetic_results().daily_total_returns, out)
    assert out.exists()
    assert out.stat().st_size > 0


def test_plots_handle_empty_series(tmp_path: Path) -> None:
    """An empty equity / returns Series should still produce a PNG
    (with an axes-only or 'No data' message). Engine-empty results
    must not crash the report writer."""
    empty_equity = pd.Series(dtype="float64")
    empty_returns = pd.Series(dtype="float64")
    plot_equity_curve(empty_equity, tmp_path / "e.png")
    plot_drawdown(empty_equity, tmp_path / "d.png")
    plot_monthly_returns_heatmap(empty_returns, tmp_path / "h.png")
    for f in ("e.png", "d.png", "h.png"):
        assert (tmp_path / f).exists()
        assert (tmp_path / f).stat().st_size > 0


# ----- write_tearsheet ---------------------------------------------------


def test_write_tearsheet_creates_full_run_directory(tmp_path: Path) -> None:
    run_dir = write_tearsheet(_synthetic_results(), output_dir=tmp_path, run_name="test_run_001")
    assert run_dir == tmp_path / "test_run_001"
    expected = {
        "tearsheet.md",
        "equity.png",
        "drawdown.png",
        "monthly_returns.png",
        "daily_returns.csv",
        "equity_curve.csv",
        "costs_per_rebalance.csv",
    }
    assert {p.name for p in run_dir.iterdir()} == expected


def test_tearsheet_markdown_contains_metric_labels(tmp_path: Path) -> None:
    run_dir = write_tearsheet(_synthetic_results(), output_dir=tmp_path, run_name="run")
    md = (run_dir / "tearsheet.md").read_text(encoding="utf-8")
    for label in (
        "Total return",
        "Annualised return",
        "Annualised volatility",
        "Sharpe ratio",
        "Sortino ratio",
        "Max drawdown",
        "Calmar ratio",
        "Spread + impact",
        "Commission",
        "Borrow",
        "Average annual turnover",
    ):
        assert label in md


def test_tearsheet_default_run_name_is_timestamp(tmp_path: Path) -> None:
    run_dir = write_tearsheet(_synthetic_results(), output_dir=tmp_path)
    # YYYYMMDD_HHMMSS — 15 chars including underscore.
    name = run_dir.name
    assert len(name) == 15
    assert name[8] == "_"
    assert name.replace("_", "").isdigit()


def test_tearsheet_handles_empty_results_without_crashing(tmp_path: Path) -> None:
    run_dir = write_tearsheet(BacktestResults(), output_dir=tmp_path, run_name="empty")
    # Markdown + PNGs always written; CSV exports skipped when their
    # source series is empty (no point in a 0-row CSV).
    assert (run_dir / "tearsheet.md").exists()
    assert (run_dir / "equity.png").exists()
    assert (run_dir / "drawdown.png").exists()
    assert (run_dir / "monthly_returns.png").exists()
    assert not (run_dir / "daily_returns.csv").exists()
    assert not (run_dir / "equity_curve.csv").exists()
    assert not (run_dir / "costs_per_rebalance.csv").exists()


def test_tearsheet_markdown_has_image_links(tmp_path: Path) -> None:
    """Inline image links must reference the PNGs in the same dir
    so the Markdown is portable when the run directory is moved."""
    run_dir = write_tearsheet(_synthetic_results(), output_dir=tmp_path, run_name="run")
    md = (run_dir / "tearsheet.md").read_text(encoding="utf-8")
    assert "![Equity curve](equity.png)" in md
    assert "![Drawdown](drawdown.png)" in md
    assert "![Monthly returns](monthly_returns.png)" in md


def test_tearsheet_csv_round_trip(tmp_path: Path) -> None:
    """The CSVs we emit should be reloadable via pandas without
    type contortions, so notebooks can pick them up immediately."""
    results = _synthetic_results()
    run_dir = write_tearsheet(results, output_dir=tmp_path, run_name="run")
    re_returns = pd.read_csv(run_dir / "daily_returns.csv", index_col=0, parse_dates=True)
    assert len(re_returns) == len(results.daily_total_returns)
    re_costs = pd.read_csv(run_dir / "costs_per_rebalance.csv", index_col=0, parse_dates=True)
    assert "total" in re_costs.columns
    assert re_costs["total"].sum() == pytest.approx(results.costs_per_rebalance["total"].sum())
