"""Ten-year Treasury yields from FRED and the bond returns they imply."""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from equity_research.data.factors.treasury import fetch_ten_year_yields, par_bond_returns

# Real fragment of fredgraph.csv?id=DGS10: 1962-02-12 was a holiday.
_FRED_FRAGMENT = """observation_date,DGS10
1962-02-09,4.05
1962-02-12,
1962-02-13,4.03
"""


def test_yields_are_decimals_without_holidays_and_are_fetched_once(tmp_path: Path) -> None:
    with respx.mock(base_url="https://fred.stlouisfed.org") as mock:
        route = mock.get("/graph/fredgraph.csv", params={"id": "DGS10"}).mock(
            return_value=httpx.Response(200, text=_FRED_FRAGMENT)
        )
        first = fetch_ten_year_yields(tmp_path)
        second = fetch_ten_year_yields(tmp_path)

    assert route.call_count == 1
    assert first.to_dict() == pytest.approx(
        {pd.Timestamp("1962-02-09"): 0.0405, pd.Timestamp("1962-02-13"): 0.0403}
    )
    pd.testing.assert_series_equal(first, second)


@pytest.mark.parametrize(
    ("yield_after", "price_change"),
    [
        pytest.param(0.04, 0.0, id="unchanged yield earns the coupon"),
        # A 4% ten-year bond priced to yield 5% is worth 92.2054, to yield 3% 108.5843.
        pytest.param(0.05, -0.077946, id="higher yield costs the duration"),
        pytest.param(0.03, 0.085843, id="lower yield gains it"),
    ],
)
def test_a_bond_earns_its_coupon_and_the_move_in_its_price(
    yield_after: float, price_change: float
) -> None:
    friday_and_monday = pd.DatetimeIndex(["2024-01-05", "2024-01-08"])

    returns = par_bond_returns(pd.Series([0.04, yield_after], friday_and_monday))

    three_days_of_coupon = 0.04 * 3 / 365
    assert returns.to_dict() == pytest.approx(
        {pd.Timestamp("2024-01-08"): price_change + three_days_of_coupon}, abs=1e-6
    )
