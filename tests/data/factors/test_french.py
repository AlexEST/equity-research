"""Tests for the Kenneth French data fetcher.

Network is mocked via ``respx``; the parser is exercised against a
fixture that mirrors the multi-section layout of the real CSV
(monthly section, blank gap, annual header, annual section).
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from equity_research.data.factors.french import FrenchDataFetcher, Region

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


# Real fragment of F-F_Research_Data_Factors.csv (2026-10 vintage):
# preamble, monthly section, blank line, annual section.
_FF3_FRAGMENT = """This file was created using the 202610 CRSP database.
The 1-month TBill rate data until 202405 are from Ibbotson Associates.
The annual TBill return is compounded from the monthly T-bill rates from January to December.

,Mkt-RF,SMB,HML,RF
202401,   0.74,  -4.91,  -2.43,   0.47
202402,   5.07,  -0.11,  -3.59,   0.42
202403,   2.84,  -2.52,   4.14,   0.43

 Annual Factors: January-December
,Mkt-RF,SMB,HML,RF
  1927,  29.44,  -3.05,  -3.36,   3.12
  1928,  35.56,   3.73,  -5.26,   3.56

Copyright 2026 Eugene F. Fama and Kenneth R. French
"""

# Fragment of 10_Portfolios_Prior_12_2.csv (2026-10 vintage), columns 3-8
# left out: the value-weighted section comes first, then the same columns
# again equal-weighted.
_MOMENTUM_DECILES_FRAGMENT = """This file was created using the 202610 CRSP database.
It contains value- and equal-weighted returns for  10 prior-return portfolios.


  Value Weight Returns -- Monthly
,Lo PRIOR,PRIOR 2,PRIOR 9,Hi PRIOR
202401,  -8.00,  -3.00,   2.00,   4.00
202402,   1.00,   2.00,   6.00,   9.00


  Average Equal Weighted Returns -- Monthly
,Lo PRIOR,PRIOR 2,PRIOR 9,Hi PRIOR
202401, -11.00,  -5.00,  -1.00,  -2.00
202402,   3.00,   4.00,   5.00,   7.00
"""

_FF3_ROUTE = "/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip"
_UMD_ROUTE = "/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip"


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


def test_fetch_rf_monthly_reads_the_rf_column_not_the_first(tmp_path: Path) -> None:
    zip_bytes = _make_zip_bytes(_FF3_FRAGMENT, "F-F_Research_Data_Factors.csv")
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(_FF3_ROUTE).mock(return_value=httpx.Response(200, content=zip_bytes))
        series = FrenchDataFetcher(cache_dir=tmp_path).fetch_rf_monthly()

    expected = pd.Series(
        [0.0047, 0.0042, 0.0043],
        index=pd.DatetimeIndex(
            [pd.Timestamp("2024-01-31"), pd.Timestamp("2024-02-29"), pd.Timestamp("2024-03-31")],
            name="date",
        ),
        name="rf",
    )
    pd.testing.assert_series_equal(series, expected)


def test_rf_and_umd_do_not_share_a_cache_entry(tmp_path: Path) -> None:
    """Both series live in the same cache dir; asking for RF after UMD
    must not hand back the cached UMD numbers."""
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(_UMD_ROUTE).mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(_REAL_LIKE_CSV))
        )
        mock.get(_FF3_ROUTE).mock(
            return_value=httpx.Response(
                200, content=_make_zip_bytes(_FF3_FRAGMENT, "F-F_Research_Data_Factors.csv")
            )
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        umd = fetcher.fetch_umd_monthly()
        rf = fetcher.fetch_rf_monthly()

    assert rf.name == "rf"
    assert rf.iloc[0] == pytest.approx(0.0047)
    assert umd.iloc[0] == pytest.approx(0.0018)


@pytest.mark.parametrize("sentinel", ["-99.99", "-999"])
def test_missing_value_sentinels_are_dropped_not_parsed(tmp_path: Path, sentinel: str) -> None:
    """The library marks missing months with -99.99 or -999; read as a
    number that would be a -99.99% monthly return."""
    csv_text = _FF3_FRAGMENT.replace(
        "202402,   5.07,  -0.11,  -3.59,   0.42",
        f"202402,   5.07,  -0.11,  -3.59,   {sentinel}",
    )
    zip_bytes = _make_zip_bytes(csv_text, "F-F_Research_Data_Factors.csv")
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(_FF3_ROUTE).mock(return_value=httpx.Response(200, content=zip_bytes))
        series = FrenchDataFetcher(cache_dir=tmp_path).fetch_rf_monthly()

    assert list(series.index) == [pd.Timestamp("2024-01-31"), pd.Timestamp("2024-03-31")]

def test_momentum_top_decile_is_the_value_weighted_winners_column(tmp_path: Path) -> None:
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get("/pages/faculty/ken.french/ftp/10_Portfolios_Prior_12_2_CSV.zip").mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(_MOMENTUM_DECILES_FRAGMENT))
        )
        series = FrenchDataFetcher(cache_dir=tmp_path).fetch_momentum_top_decile_monthly()

    assert series.tolist() == pytest.approx([0.04, 0.09])


def test_low_vol_decile_is_the_calmest_tenth_not_the_calmest_fifth(tmp_path: Path) -> None:
    fragment = """
  Value Weighted Returns -- Monthly
,Lo 20,Hi 20,Lo 10,Hi 10
202401,   1.00,  -5.00,   2.00,  -6.00

  Equal Weighted Returns -- Monthly
,Lo 20,Hi 20,Lo 10,Hi 10
202401,   3.00,  -7.00,   4.00,  -8.00
"""
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get("/pages/faculty/ken.french/ftp/Portfolios_Formed_on_VAR_CSV.zip").mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(fragment))
        )
        series = FrenchDataFetcher(cache_dir=tmp_path).fetch_low_vol_decile_monthly()

    assert series.tolist() == pytest.approx([0.02])


@pytest.mark.parametrize(
    ("archive", "header", "fetch"),
    [
        pytest.param(
            "Portfolios_Formed_on_OP_CSV.zip",
            "  Average Value Weight Returns -- Monthly\n,Lo 30,Hi 30,Hi 20,Lo 10,Hi 10",
            FrenchDataFetcher.fetch_profitability_top_decile_monthly,
            id="most profitable",
        ),
        pytest.param(
            "Portfolios_Formed_on_BE-ME_CSV.zip",
            "  Value Weight Returns -- Monthly\n,<= 0,Hi 30,Hi 20,Lo 10,Hi 10",
            FrenchDataFetcher.fetch_value_top_decile_monthly,
            id="cheapest on book value",
        ),
    ],
)
def test_accounting_deciles_are_the_value_weighted_top_tenth(
    tmp_path: Path, archive: str, header: str, fetch: Callable[[FrenchDataFetcher], pd.Series]
) -> None:
    fragment = f"""
{header}
196307,   1.00,   2.00,   3.00,   4.00,   5.00
196308, -99.99,   2.00,   3.00,   4.00,  -6.00

  Equal Weight Returns -- Monthly
{header.splitlines()[1]}
196307,   7.00,   7.00,   7.00,   7.00,   7.00
"""
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(f"/pages/faculty/ken.french/ftp/{archive}").mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(fragment))
        )
        series = fetch(FrenchDataFetcher(cache_dir=tmp_path))

    assert series.tolist() == pytest.approx([0.05, -0.06])


def test_regional_portfolios_are_the_biggest_stocks_of_that_region(tmp_path: Path) -> None:
    # Real headers of the 2026-10 vintage, middle columns left out.
    momentum = """
  Average Value Weighted Returns -- Monthly
,SMALL HiPRIOR,ME4 PRIOR5,BIG LoPRIOR,BIG HiPRIOR
199011,   1.00,   2.00,   3.00,   4.00
"""
    profitability = """
  Average Value Weighted Returns -- Monthly
,SMALL HiOP,ME4 OP5,BIG LoOP,BIG HiOP
199011,   5.00,   6.00,   7.00,   8.00
"""
    factors = "\n,Mkt-RF,SMB,HML,RF\n199011,   1.00,   0.00,   0.00,   0.57\n"
    us_factors = "\n,Mkt-RF,SMB,HML,RF\n199011,   6.00,   0.00,   0.00,   0.57\n"
    archives = {
        "Japan_25_Portfolios_ME_Prior_12_2_CSV.zip": momentum,
        "Japan_25_Portfolios_ME_OP_CSV.zip": profitability,
        "Japan_3_Factors_CSV.zip": factors,
        "F-F_Research_Data_Factors_CSV.zip": us_factors,
    }
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        for archive, text in archives.items():
            mock.get(f"/pages/faculty/ken.french/ftp/{archive}").mock(
                return_value=httpx.Response(200, content=_make_zip_bytes(text))
            )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        big_winners = fetcher.fetch_regional_momentum_monthly(Region.JAPAN)
        big_profitable = fetcher.fetch_regional_profitability_monthly(Region.JAPAN)
        market = fetcher.fetch_regional_market_monthly(Region.JAPAN)

    assert big_winners.tolist() == pytest.approx([0.04])
    assert big_profitable.tolist() == pytest.approx([0.08])
    assert market.tolist() == pytest.approx([0.0157])


def test_market_return_includes_the_risk_free_rate(tmp_path: Path) -> None:
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(_FF3_ROUTE).mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(_FF3_FRAGMENT))
        )
        series = FrenchDataFetcher(cache_dir=tmp_path).fetch_market_monthly()

    assert series.tolist() == pytest.approx([0.0121, 0.0549, 0.0327])


def test_daily_market_excess_return_is_dated_by_day_and_cached_apart(tmp_path: Path) -> None:
    # Real fragment of F-F_Research_Data_Factors_daily.csv (2026-10 vintage).
    fragment = """This file was created by using the 202610 CRSP database.
The Tbill return is the simple daily rate that, over the number of trading days
compounds to 1-month TBill rate.

,Mkt-RF,SMB,HML,RF
19260701,    0.09,   -0.23,   -0.28,    0.01
19260702,    0.45,   -0.34,   -0.03,    0.01
19260706,    0.17,    0.29,   -0.38,    0.01

Copyright 2026 Eugene F. Fama and Kenneth R. French
"""
    daily_route = "/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"
    with respx.mock(base_url="https://mba.tuck.dartmouth.edu") as mock:
        mock.get(daily_route).mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(fragment))
        )
        mock.get(_FF3_ROUTE).mock(
            return_value=httpx.Response(200, content=_make_zip_bytes(_FF3_FRAGMENT))
        )
        fetcher = FrenchDataFetcher(cache_dir=tmp_path)
        daily = fetcher.fetch_market_excess_daily()
        monthly = fetcher.fetch_market_monthly()

    assert daily.to_dict() == pytest.approx(
        {
            pd.Timestamp("1926-07-01"): 0.0009,
            pd.Timestamp("1926-07-02"): 0.0045,
            pd.Timestamp("1926-07-06"): 0.0017,
        }
    )
    assert monthly.index[0] == pd.Timestamp("2024-01-31")
