"""Matplotlib plot helpers for the tearsheet.

Each plot writes to a path the caller supplies and closes the
figure so a long batch run does not leak file handles.

The ``Agg`` backend is forced at import time so tests and headless
production runs do not depend on a display server.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

_FIGSIZE_WIDE = (10.0, 4.0)
_FIGSIZE_DRAWDOWN = (10.0, 3.0)
_DPI = 100
_MONTH_LABELS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def plot_equity_curve(equity: pd.Series, output_path: Path) -> Path:
    """Render the equity curve as a single line chart.

    Returns the output path so the caller can chain into a list.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=_FIGSIZE_WIDE)
    if not equity.empty:
        ax.plot(equity.index, equity.values, linewidth=1.5)
    ax.set_title("Equity curve")
    ax.set_xlabel("Date")
    ax.set_ylabel("Portfolio value")
    ax.grid(visible=True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=_DPI)
    plt.close(fig)
    return output_path


def plot_drawdown(equity: pd.Series, output_path: Path) -> Path:
    """Render the drawdown series (filled, negative-only)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=_FIGSIZE_DRAWDOWN)
    if not equity.empty:
        peak = equity.cummax()
        drawdown = (equity - peak) / peak
        ax.fill_between(drawdown.index, drawdown.values, 0, color="red", alpha=0.4)
        ax.plot(drawdown.index, drawdown.values, color="red", linewidth=1.0)
    ax.set_title("Drawdown")
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown")
    ax.grid(visible=True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=_DPI)
    plt.close(fig)
    return output_path


def plot_monthly_returns_heatmap(returns: pd.Series, output_path: Path) -> Path:
    """Render an annotated year-by-month heatmap of compounded returns.

    Empty years are dropped from the heatmap so a 2-month backtest
    doesn't spread one row across a 30-row grid.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8.0, 3.0))
    if returns.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        fig.tight_layout()
        fig.savefig(output_path, dpi=_DPI)
        plt.close(fig)
        return output_path

    monthly = (1.0 + returns).resample("ME").prod() - 1.0
    df = pd.DataFrame(
        {
            "year": monthly.index.year,
            "month": monthly.index.month,
            "return": monthly.values,
        }
    )
    pivot = df.pivot(index="year", columns="month", values="return")
    # Re-index columns to all 12 months so absent months show as NaN cells.
    pivot = pivot.reindex(columns=range(1, 13))

    fig, ax = plt.subplots(figsize=(8.0, max(2.0, len(pivot) * 0.5)))
    cax = ax.imshow(pivot.values, cmap="RdYlGn", aspect="auto", vmin=-0.10, vmax=0.10)
    ax.set_xticks(range(12))
    ax.set_xticklabels(_MONTH_LABELS, fontsize=8)
    ax.set_yticks(range(len(pivot)))
    ax.set_yticklabels(pivot.index, fontsize=8)
    ax.set_title("Monthly returns")
    fig.colorbar(cax, ax=ax, format="%.0f%%")
    for i in range(len(pivot)):
        for j in range(12):
            value = pivot.iloc[i, j]
            if pd.notna(value):
                ax.text(
                    j,
                    i,
                    f"{float(value) * 100:.1f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                )
    fig.tight_layout()
    fig.savefig(output_path, dpi=_DPI)
    plt.close(fig)
    return output_path


__all__ = [
    "plot_drawdown",
    "plot_equity_curve",
    "plot_monthly_returns_heatmap",
]
