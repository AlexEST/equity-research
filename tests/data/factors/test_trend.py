"""The trend-following factor of AQR and what a fund would keep of it."""

from __future__ import annotations

from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest
import respx

from equity_research.data.factors.trend import FundFees, after_fund_fees, fetch_trend_excess_monthly
from tests.data.factors.workbooks import Row, workbook

# Layout of the file, with made-up returns. 31078 is 1985-01-31 in Excel;
# the second month ends on a Friday, three days before the calendar month.
# Below the last month the file has rows of empty text.
_SHEET: list[Row] = [
    ["AQR Capital Management, LLC - Time Series Momentum: Factors, Monthly"],
    [None],
    [None, "TSMOM", "TSMOM^CM"],
    [31078, 0.02, 0.5],
    [31104, -0.01, 0.5],
    ["", "", ""],
]


def test_the_factor_over_all_assets_is_dated_at_month_end(tmp_path: Path) -> None:
    with respx.mock:
        route = respx.get(host="www.aqr.com").mock(
            return_value=httpx.Response(
                200, content=workbook({"TSMOM Factors": _SHEET, "Disclosures": [["x"]]})
            )
        )
        first = fetch_trend_excess_monthly(tmp_path)
        second = fetch_trend_excess_monthly(tmp_path)

    assert first.to_dict() == {pd.Timestamp("1985-01-31"): 0.02, pd.Timestamp("1985-02-28"): -0.01}
    assert route.call_count == 1
    pd.testing.assert_series_equal(first, second)


_FEES = FundFees(management_per_year=0.024, performance_share=0.20)
_MONTHLY_FEE = 0.002


def _two_years(first_year: float, second_year: float) -> pd.Series:
    """Months that grow by the given yearly rates once the management fee is paid."""
    months = pd.date_range("2001-01-31", periods=24, freq="ME")
    rates = np.repeat([first_year, second_year], 12)
    return pd.Series((1.0 + rates) ** (1 / 12) - 1.0 + _MONTHLY_FEE, index=months)


@pytest.mark.parametrize(
    ("first_year", "second_year", "kept_first", "kept_second"),
    [
        pytest.param(0.10, 0.10, 0.08, 0.08, id="a fifth of every gain"),
        pytest.param(-0.10, 0.05, -0.10, 0.05, id="nothing until the loss is made up"),
        pytest.param(-0.10, 0.20, -0.10, 1.064 / 0.9 - 1.0, id="only the part above the old peak"),
    ],
)
def test_performance_fee_is_paid_on_new_highs_only(
    first_year: float, second_year: float, kept_first: float, kept_second: float
) -> None:
    kept = after_fund_fees(_two_years(first_year, second_year), _FEES)

    assert (1.0 + kept.iloc[:12]).prod() - 1.0 == pytest.approx(kept_first)
    assert (1.0 + kept.iloc[12:]).prod() - 1.0 == pytest.approx(kept_second)


def test_a_gain_lost_within_the_year_costs_no_performance_fee() -> None:
    months = pd.date_range("2001-01-31", periods=12, freq="ME")
    up_then_back = pd.Series([0.10, 1 / 1.10 - 1.0, *[0.0] * 10], index=months) + _MONTHLY_FEE

    kept = after_fund_fees(up_then_back, _FEES)

    assert kept.iloc[0] == pytest.approx(0.08)
    assert (1.0 + kept).prod() == pytest.approx(1.0)
