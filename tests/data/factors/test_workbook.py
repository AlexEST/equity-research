"""Reading a sheet of an .xlsx file."""

from __future__ import annotations

import pytest

from equity_research.data.factors.workbook import read_sheet
from tests.data.factors.workbooks import workbook


def test_a_sheet_is_found_by_name_and_its_cells_by_column() -> None:
    content = workbook({"Notes": [["R&D"]], "Prices": [["Date", "Close"], [None, 1.5]]})

    assert read_sheet(content, "Prices") == [{"A": "Date", "B": "Close"}, {"B": "1.5"}]
    assert read_sheet(content, "Notes") == [{"A": "R&D"}]


def test_a_missing_sheet_is_an_error() -> None:
    with pytest.raises(ValueError, match="Prices"):
        read_sheet(workbook({"Notes": [["x"]]}), "Prices")
