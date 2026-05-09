"""Tests for the Kenneth French data fetcher.

Network is mocked via ``respx``; the parser is exercised against a
fixture that mirrors the multi-section layout of the real CSV
(monthly section, blank gap, annual header, annual section).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from equity_research.data.factors.french import FrenchDataFetcher

_REAL_LIKE_CSV = """This file was created by ...
Some metadata about the construction.

,Mom
192702,  0.18
192703,  0.50
192704, -0.30
202410, -0.42
202411,  1.50
202412,  0.34

 Annual Factors:
,Mom
1927,  1.21
1928,  3.45

Copyright 2025 Kenneth R French
"""


def _make_zip_bytes(csv_text: str, csv_name: str = "F-F_Momentum_Factor.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(csv_name, csv_text)
    return buf.getvalue()


def test_fetch_umd_monthly_parses_real_like_layout(tmp_path: Path) -> None:
    zip_bytes = _make_zip_bytes(_REAL_LIKE_CSV)
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get("/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip").mock(
            return_value=httpx.Response(200, content=zip_bytes)
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        series = fetcher.fetch_umd_monthly()

    # Six monthly rows; annual section ignored.
    assert len(series) == 6
    # Percent -> decimal (0.18% -> 0.0018).
    assert series.iloc[0] == pytest.approx(0.0018)
    assert series.iloc[3] == pytest.approx(-0.0042)
    # Index at month-end.
    assert series.index[0] == pd.Timestamp("1927-02-28")
    assert series.index[-1] == pd.Timestamp("2024-12-31")
    assert series.name == "umd"


def test_fetch_umd_monthly_uses_cache_on_second_call(tmp_path: Path) -> None:
    zip_bytes = _make_zip_bytes(_REAL_LIKE_CSV)
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        route = mock.get("/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip").mock(
            return_value=httpx.Response(200, content=zip_bytes)
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        first = fetcher.fetch_umd_monthly()
        # Network mock disposed after the with-block. Second call must
        # not need it because the parquet cache exists.
        second = fetcher.fetch_umd_monthly()

    assert route.call_count == 1
    pd.testing.assert_series_equal(first, second)
    assert (tmp_path / "umd_monthly.parquet").exists()


def test_force_refresh_re_fetches_even_with_cache(tmp_path: Path) -> None:
    zip_bytes = _make_zip_bytes(_REAL_LIKE_CSV)
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        route = mock.get("/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip").mock(
            return_value=httpx.Response(200, content=zip_bytes)
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        fetcher.fetch_umd_monthly()
        fetcher.fetch_umd_monthly(force_refresh=True)

    assert route.call_count == 2


def test_empty_archive_raises(tmp_path: Path) -> None:
    """A zip with no CSV inside is a vendor bug; we should fail loud."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "no CSV here")
    bad_zip = buf.getvalue()

    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get("/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip").mock(
            return_value=httpx.Response(200, content=bad_zip)
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        with pytest.raises(ValueError, match="no CSV"):
            fetcher.fetch_umd_monthly()
