"""Overnight interest and the dollar rate from the European Central Bank."""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from equity_research.data.factors.ecb import (
    fetch_dollars_per_euro_monthly,
    fetch_euro_cash_monthly,
)

# Real rows of both series, most of the columns left out.
_EONIA = """KEY,FREQ,TIME_PERIOD,OBS_VALUE,TITLE_COMPL
EON.D.EONIA_TO.RATE,D,2019-08-30,-0.364,"Eonia, volume"
EON.D.EONIA_TO.RATE,D,2019-09-30,-0.459,"Eonia, volume"
EON.D.EONIA_TO.RATE,D,2019-10-01,-0.464,"Eonia, volume"
"""
_ESTR = """KEY,FREQ,TIME_PERIOD,OBS_VALUE,TITLE_COMPL
EST.B.EU000A2X2A25.WT,B,2019-10-01,-0.549,"Rate, volume-weighted"
EST.B.EU000A2X2A25.WT,B,2019-11-01,-0.551,"Rate, volume-weighted"
"""
# Real rows; 1 May has no rate.
_DOLLAR = """KEY,FREQ,TIME_PERIOD,OBS_VALUE,TITLE_COMPL
EXR.D.USD.EUR.SP00.A,D,2000-03-30,0.9555,"ECB reference rate, US dollar/Euro"
EXR.D.USD.EUR.SP00.A,D,2000-03-31,0.9553,"ECB reference rate, US dollar/Euro"
EXR.D.USD.EUR.SP00.A,D,2000-04-27,0.9163,"ECB reference rate, US dollar/Euro"
EXR.D.USD.EUR.SP00.A,D,2000-04-28,0.9085,"ECB reference rate, US dollar/Euro"
EXR.D.USD.EUR.SP00.A,D,2000-05-01,,"ECB reference rate, US dollar/Euro"
EXR.D.USD.EUR.SP00.A,D,2000-05-02,0.9116,"ECB reference rate, US dollar/Euro"
"""


def test_each_day_earns_the_last_quote_and_the_new_rate_replaces_the_old(tmp_path: Path) -> None:
    with respx.mock(base_url="https://data-api.ecb.europa.eu/service/data") as mock:
        old = mock.get("/EON/D.EONIA_TO.RATE").mock(httpx.Response(200, text=_EONIA))
        new = mock.get("/EST/B.EU000A2X2A25.WT").mock(httpx.Response(200, text=_ESTR))
        first = fetch_euro_cash_monthly(tmp_path)
        second = fetch_euro_cash_monthly(tmp_path)

    assert (old.call_count, new.call_count) == (1, 1)
    pd.testing.assert_series_equal(first, second)
    # November has only begun, and money is lent for 360-day years.
    september = (1 - 0.00364 / 360) ** 29 * (1 - 0.00459 / 360) - 1
    october = (1 - 0.00549 / 360) ** 31 - 1
    assert first.truncate(before="2019-09-01").to_dict() == pytest.approx(
        {pd.Timestamp("2019-09-30"): september, pd.Timestamp("2019-10-31"): october}, rel=1e-9
    )


def test_the_last_dollar_rate_of_each_finished_month_counts(tmp_path: Path) -> None:
    with respx.mock(base_url="https://data-api.ecb.europa.eu/service/data") as mock:
        route = mock.get("/EXR/D.USD.EUR.SP00.A").mock(httpx.Response(200, text=_DOLLAR))
        first = fetch_dollars_per_euro_monthly(tmp_path)
        second = fetch_dollars_per_euro_monthly(tmp_path)

    assert route.call_count == 1
    pd.testing.assert_series_equal(first, second)
    assert first.to_dict() == {
        pd.Timestamp("2000-03-31"): 0.9553,
        pd.Timestamp("2000-04-30"): 0.9085,
    }
