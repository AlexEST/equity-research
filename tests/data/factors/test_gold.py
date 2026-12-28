"""Monthly gold returns from the World Bank's price table and the GLD fund."""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from equity_research.data.factors.gold import fetch_gold_fund_monthly
from tests.data.factors.workbooks import Row, workbook

# Layout of the World Bank's table, with made-up prices.
_WORLD_BANK: list[Row] = [
    ["World Bank Commodity Price Data (The Pink Sheet)"],
    [None, "Crude oil, average", "Gold", "Silver"],
    [None, "($/bbl)", "($/troy oz)", "($/troy oz)"],
    ["2004M09", 40.0, 400.0, 6.0],
    ["2004M10", 50.0, 420.0, 7.0],
    ["2004M11", 45.0, 441.0, 8.0],
    ["2004M12", 40.0, 999.0, 7.0],
]
# Layout of the fund's archive, with made-up prices.
_GLD: list[Row] = [
    ["Date", "Closing Price", "Ounces of Gold per Share"],
    ["18-Nov-2004", 44.0, 0.1],
    ["25-Nov-2004", "US Holiday", "US Holiday"],
    ["30-Nov-2004", 45.0, 0.1],
    ["30-Dec-2004", 40.0, 0.1],
    ["31-Dec-2004", 45.9, 0.1],
    ["31-Jan-2005", 44.982, 0.1],
    ["01-Feb-2005", 50.0, 0.1],
]


def test_the_fund_replaces_the_price_table_once_it_trades(tmp_path: Path) -> None:
    with respx.mock:
        table = respx.get(host="thedocs.worldbank.org").mock(
            return_value=httpx.Response(
                200, content=workbook({"Description": [["x"]], "Monthly Prices": _WORLD_BANK})
            )
        )
        gld = respx.get(host="api.spdrgoldshares.com").mock(
            return_value=httpx.Response(
                200, content=workbook({"Disclaimer": [["x"]], "US GLD Historical Archive": _GLD})
            )
        )
        first = fetch_gold_fund_monthly(tmp_path)
        second = fetch_gold_fund_monthly(tmp_path)

    fund_fee = 0.004 / 12
    assert first.to_dict() == pytest.approx(
        {
            pd.Timestamp("2004-10-31"): 0.05 - fund_fee,
            pd.Timestamp("2004-11-30"): 0.05 - fund_fee,
            # The fund's own price already pays its fee. February has only begun.
            pd.Timestamp("2004-12-31"): 0.02,
            pd.Timestamp("2005-01-31"): -0.02,
        }
    )
    assert table.call_count == gld.call_count == 1
    pd.testing.assert_series_equal(first, second)
