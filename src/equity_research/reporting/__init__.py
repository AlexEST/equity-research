"""Performance reports (step 5e).

The MVP entry point is :func:`write_tearsheet`: take a
:class:`BacktestResults` and write a self-contained run directory
with a Markdown summary, three PNG plots (equity curve, drawdown,
monthly-returns heatmap), and CSV exports of the underlying time
series.

Plotting helpers in :mod:`.plots` are reusable from notebooks; the
tearsheet just orchestrates them.
"""

from equity_research.reporting.plots import (
    plot_drawdown,
    plot_equity_curve,
    plot_monthly_returns_heatmap,
)
from equity_research.reporting.tearsheet import write_tearsheet

__all__ = [
    "plot_drawdown",
    "plot_equity_curve",
    "plot_monthly_returns_heatmap",
    "write_tearsheet",
]
