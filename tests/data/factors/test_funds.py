"""Returns of funds from price files kept by hand."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from equity_research.data.factors.funds import read_fund_returns


def _save(funds_dir: Path, rows: str) -> None:
    (funds_dir / "FUND.csv").write_text(f"month,close,distribution\n{rows}", encoding="utf-8")


def test_a_distribution_counts_as_return(tmp_path: Path) -> None:
    _save(tmp_path, "2025-11,10,0\n2025-12,9.5,1\n2026-01,9.69,0\n")

    returns = read_fund_returns(tmp_path, "FUND")

    assert returns.name == "FUND"
    assert returns.to_dict() == pytest.approx(
        {pd.Timestamp("2025-12-31"): 0.05, pd.Timestamp("2026-01-31"): 0.02}
    )


@pytest.mark.parametrize(
    ("rows", "complaint"),
    [
        pytest.param("2025-11,10,0\n2026-01,11,0\n", "consecutive", id="a month is missing"),
        pytest.param("2025-12,10,0\n2025-11,11,0\n", "consecutive", id="out of order"),
        pytest.param("2025-11,10,0\n2025-12,0,0\n", "above zero", id="no price"),
        pytest.param("2025-11,10,0\n2025-12,,0\n", "above zero", id="empty price"),
        pytest.param("2025-11,10,0\n2025-12,10,-1\n", "distribution", id="negative distribution"),
        pytest.param("2025-11,10,0\n2025-12,10,\n", "distribution", id="unknown distribution"),
    ],
)
def test_a_broken_file_is_refused(tmp_path: Path, rows: str, complaint: str) -> None:
    _save(tmp_path, rows)

    with pytest.raises(ValueError, match=complaint):
        read_fund_returns(tmp_path, "FUND")
