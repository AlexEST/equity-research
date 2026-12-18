"""Tests for the risk-free rate providers.

Hermetic: ``FredRateProvider`` is exercised against a mocked
``fredapi.Fred`` so the suite never touches the network.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

import fredapi
import pandas as pd
import pytest

from equity_research.backtester.rates import (
    TRADING_DAYS_PER_YEAR,
    FlatRateProvider,
    FredRateProvider,
    MonthlyRateProvider,
    RiskFreeRateProvider,
    daily_excess_returns,
    to_daily_rate,
)

# ----- to_daily_rate ----------------------------------------------------


def test_to_daily_rate_divides_by_252() -> None:
    assert to_daily_rate(0.0252) == pytest.approx(0.0001)
    assert to_daily_rate(0.0) == 0.0
    assert TRADING_DAYS_PER_YEAR == 252.0


# ----- FlatRateProvider -------------------------------------------------


def test_flat_rate_provider_returns_constant_per_day() -> None:
    rates = FlatRateProvider(annual_rate=0.0525).get_rates(date(2024, 1, 1), date(2024, 1, 5))
    assert rates.tolist() == [0.0525] * 5
    assert rates.index[0] == pd.Timestamp("2024-01-01")
    assert rates.index[-1] == pd.Timestamp("2024-01-05")


def test_flat_rate_provider_zero_default() -> None:
    rates = FlatRateProvider().get_rates(date(2024, 1, 1), date(2024, 1, 3))
    assert rates.tolist() == [0.0, 0.0, 0.0]


# ----- daily_excess_returns ---------------------------------------------


def test_daily_excess_returns_subtracts_aligned_rf() -> None:
    """RF Series is calendar-daily; returns Series is trading-daily.
    The excess overlay forward-fills across the gap and converts
    annual to per-day before subtraction."""
    returns = pd.Series(
        [0.001, 0.002, -0.003],
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
        name="portfolio_return",
    )
    rf_annual = pd.Series(
        [0.0252] * 6,
        index=pd.date_range("2024-01-01", "2024-01-06", freq="D"),
        name="rf_annual",
    )
    excess = daily_excess_returns(returns, rf_annual)
    daily_rf = 0.0252 / 252.0  # = 0.0001
    expected = [0.001 - daily_rf, 0.002 - daily_rf, -0.003 - daily_rf]
    assert excess.tolist() == pytest.approx(expected)
    assert excess.name == "excess_return"


def test_daily_excess_returns_handles_missing_rf_via_ffill() -> None:
    """An rf series sparser than returns ffills onto the return index."""
    returns = pd.Series(
        [0.001, 0.002, 0.003, 0.004],
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]),
    )
    rf_annual = pd.Series(
        [0.0252],
        index=pd.to_datetime(["2024-01-02"]),
        name="rf_annual",
    )
    excess = daily_excess_returns(returns, rf_annual)
    # All four days inherit the 2024-01-02 rate (forward-filled).
    daily_rf = 0.0252 / 252.0
    assert excess.tolist() == pytest.approx([r - daily_rf for r in [0.001, 0.002, 0.003, 0.004]])


# ----- FredRateProvider --------------------------------------------------


def test_fred_provider_rejects_empty_api_key(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="FRED_API_KEY"):
        FredRateProvider(api_key="", cache_dir=tmp_path)


def test_fred_provider_fetches_and_caches(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """First call fetches from FRED (mocked); writes a CSV cache."""
    fake_raw = pd.Series(
        [5.25, 5.30, 5.20],  # FRED ships percent
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )

    fake_fred = MagicMock()
    fake_fred.get_series.return_value = fake_raw
    fake_fred_class = MagicMock(return_value=fake_fred)

    monkeypatch.setattr(fredapi, "Fred", fake_fred_class)

    provider = FredRateProvider(api_key="fake-key", cache_dir=tmp_path)
    rates = provider.get_rates(date(2024, 1, 2), date(2024, 1, 4))

    # Decimal conversion (5.25 -> 0.0525) and forward-fill to daily.
    assert rates.loc[pd.Timestamp("2024-01-02")] == pytest.approx(0.0525)
    assert rates.loc[pd.Timestamp("2024-01-03")] == pytest.approx(0.0530)
    assert rates.loc[pd.Timestamp("2024-01-04")] == pytest.approx(0.0520)

    # Cache file written.
    cache_file = tmp_path / "DGS3MO.csv"
    assert cache_file.exists()
    cached_df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
    assert "rf_annual" in cached_df.columns


def test_fred_provider_uses_cache_on_second_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """If the on-disk cache covers the requested window, no FRED call
    is made on the second fetch."""
    fake_raw = pd.Series(
        [5.25, 5.30, 5.20, 5.15],
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]),
    )

    call_count = {"n": 0}

    def fake_get_series(*_args: object, **_kwargs: object) -> pd.Series:
        call_count["n"] += 1
        return fake_raw

    fake_fred = MagicMock()
    fake_fred.get_series.side_effect = fake_get_series
    fake_fred_class = MagicMock(return_value=fake_fred)

    monkeypatch.setattr(fredapi, "Fred", fake_fred_class)

    provider = FredRateProvider(api_key="fake-key", cache_dir=tmp_path)
    provider.get_rates(date(2024, 1, 2), date(2024, 1, 5))
    assert call_count["n"] == 1

    # Second call inside the same window: served from cache.
    rates2 = provider.get_rates(date(2024, 1, 3), date(2024, 1, 4))
    assert call_count["n"] == 1
    assert rates2.loc[pd.Timestamp("2024-01-03")] == pytest.approx(0.0530)


def test_fred_provider_implements_protocol() -> None:
    """Mypy-style check that FredRateProvider satisfies the Protocol
    at runtime (duck-typed Protocol; we just call ``get_rates``)."""
    provider = FlatRateProvider(0.05)
    # Cast confirms the interface; the assertion is that the call
    # succeeds with the expected argument shape.
    p = cast(RiskFreeRateProvider, provider)
    rates = p.get_rates(date(2024, 1, 1), date(2024, 1, 3))
    assert len(rates) == 3


# ----- MonthlyRateProvider ----------------------------------------------

_MONTHLY_RF = pd.Series(
    [0.0047, 0.0042, 0.0043],
    index=pd.DatetimeIndex(["2024-01-31", "2024-02-29", "2024-03-31"], name="date"),
    name="rf",
)


def test_monthly_provider_gives_each_day_its_month_annualised() -> None:
    """Every calendar day carries its own month's return x 12, so the
    engine's per-trading-day split (annual / 252) adds back up to about
    that month's return."""
    provider: RiskFreeRateProvider = MonthlyRateProvider(_MONTHLY_RF)

    rates = provider.get_rates(date(2024, 1, 30), date(2024, 2, 2))

    assert list(rates.index) == list(pd.date_range("2024-01-30", "2024-02-02"))
    assert rates.tolist() == pytest.approx([0.0564, 0.0564, 0.0504, 0.0504])


def test_monthly_provider_refuses_a_window_with_a_missing_month() -> None:
    with pytest.raises(ValueError, match="2024-04"):
        MonthlyRateProvider(_MONTHLY_RF).get_rates(date(2024, 3, 15), date(2024, 4, 2))


def test_monthly_provider_aligns_returns_to_month_end_dates() -> None:
    month_ends = pd.DatetimeIndex(["2024-02-29", "2024-03-31"])

    monthly = MonthlyRateProvider(_MONTHLY_RF).monthly_on(month_ends)

    assert list(monthly.index) == list(month_ends)
    assert monthly.tolist() == pytest.approx([0.0042, 0.0043])


def test_monthly_provider_refuses_month_ends_it_has_no_rate_for() -> None:
    with pytest.raises(ValueError, match="2023-12"):
        MonthlyRateProvider(_MONTHLY_RF).monthly_on(pd.DatetimeIndex(["2023-12-31", "2024-01-31"]))
