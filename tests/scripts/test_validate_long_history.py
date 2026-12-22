"""Inputs of the long-history report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from scripts.validate_long_history import load_long_history, monthly_returns

from equity_research.data.factors.french import FrenchDataFetcher

_MONTHS = pd.date_range("1963-07-31", periods=3, freq="ME", name="date")


def _cached(cache_dir: Path, name: str, values: list[float], first: int = 0) -> None:
    index = _MONTHS[first : first + len(values)]
    pd.DataFrame({name: pd.Series(values, index=index)}).to_parquet(
        cache_dir / f"{name}_monthly.parquet"
    )


def test_portfolios_pay_costs_and_start_when_every_series_exists(tmp_path: Path) -> None:
    _cached(tmp_path, "momentum_top_decile", [0.05, 0.04, 0.03])
    _cached(tmp_path, "low_vol_decile", [0.02, 0.01], first=1)
    _cached(tmp_path, "mkt_rf", [0.01, 0.01, 0.01])
    _cached(tmp_path, "rf", [0.002, 0.002, 0.002])

    history = load_long_history(FrenchDataFetcher(cache_dir=tmp_path))

    momentum, low_vol = 0.04 - 0.0139 / 12, 0.02 - 0.0058 / 12
    assert list(history.portfolios.index) == list(_MONTHS[1:])
    assert history.portfolios.iloc[0].tolist() == pytest.approx(
        [momentum, low_vol, (momentum + low_vol) / 2]
    )
    assert history.market.tolist() == pytest.approx([0.012, 0.012])


def test_daily_returns_compound_to_full_months() -> None:
    days = pd.to_datetime(["2014-01-31", "2014-02-03", "2014-02-28", "2014-03-31"])
    daily = pd.DataFrame({"momentum": [-0.5, 0.10, 0.10, 0.02]}, index=days)

    by_month = monthly_returns(daily)

    assert by_month["momentum"].tolist() == pytest.approx([0.21, 0.02])
    assert list(by_month.index) == [pd.Timestamp("2014-02-28"), pd.Timestamp("2014-03-31")]
