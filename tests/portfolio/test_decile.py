"""Tests for the decile-cut portfolio constructors.

Per spec:

1. test_long_only_decile_equal_weight (100 -> 10 selected, each 0.10)
2. test_long_only_decile_universe_variability (850 -> 85, 1100 -> 110)
3. test_long_short_decile_market_neutral (sum ~ 0, gross ~ 2)
4. test_long_short_decile_dollar_neutral (long sum 1, short sum -1)
5. test_handles_nan_signals
6. test_too_small_universe (< 50 -> empty)
7. test_handles_ties_in_signal (deterministic)
8. test_decile_size_consistency (count == N // 10)
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd
import pytest

from equity_research.portfolio.decile import (
    CapWeightedLongOnlyDecile,
    LongOnlyDecile,
    LongShortDecile,
)

AS_OF = date(2024, 6, 28)


def _signal(n: int, *, seed: int = 0) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(
        rng.standard_normal(n),
        index=pd.Index(range(1, n + 1), name="security_id"),
    )


# 1 -----------------------------------------------------------------------


def test_long_only_decile_equal_weight() -> None:
    weights = LongOnlyDecile().construct(_signal(100), as_of=AS_OF)
    assert len(weights) == 10
    np.testing.assert_allclose(weights.to_numpy(), 0.1)
    assert weights.sum() == pytest.approx(1.0)


# 2 -----------------------------------------------------------------------


@pytest.mark.parametrize(("n", "expected"), [(850, 85), (1100, 110), (501, 50)])
def test_long_only_decile_universe_variability(n: int, expected: int) -> None:
    weights = LongOnlyDecile().construct(_signal(n), as_of=AS_OF)
    assert len(weights) == expected
    assert weights.sum() == pytest.approx(1.0)
    np.testing.assert_allclose(weights.to_numpy(), 1.0 / expected)


# 3 -----------------------------------------------------------------------


def test_long_short_decile_market_neutral() -> None:
    weights = LongShortDecile().construct(_signal(100), as_of=AS_OF)
    assert weights.sum() == pytest.approx(0.0, abs=1e-12)
    assert weights.abs().sum() == pytest.approx(2.0)


# 4 -----------------------------------------------------------------------


def test_long_short_decile_dollar_neutral() -> None:
    weights = LongShortDecile().construct(_signal(200), as_of=AS_OF)
    long_leg = weights[weights > 0]
    short_leg = weights[weights < 0]
    assert long_leg.sum() == pytest.approx(1.0)
    assert short_leg.sum() == pytest.approx(-1.0)
    assert len(long_leg) == 20
    assert len(short_leg) == 20


# 5 -----------------------------------------------------------------------


def test_handles_nan_signals() -> None:
    sig = _signal(120)
    sig.iloc[::3] = np.nan  # ~40 NaNs
    weights = LongOnlyDecile().construct(sig, as_of=AS_OF)
    valid_count = int(sig.notna().sum())
    expected_decile = valid_count // 10
    assert len(weights) == expected_decile
    # Picks must come from the non-NaN subset.
    assert set(weights.index).issubset(set(sig.dropna().index))


# 6 -----------------------------------------------------------------------


def test_too_small_universe_returns_empty(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("WARNING"):
        weights = LongOnlyDecile().construct(_signal(40), as_of=AS_OF)
    assert weights.empty
    assert weights.dtype == "float64"
    # The warning carries the constructor name and the universe size
    # for triage.
    assert any("portfolio.empty" in rec.getMessage() for rec in caplog.records)


def test_too_small_universe_long_short_returns_empty() -> None:
    weights = LongShortDecile().construct(_signal(40), as_of=AS_OF)
    assert weights.empty


# 7 -----------------------------------------------------------------------


def test_handles_ties_in_signal_deterministically() -> None:
    """All-equal signals -> picks driven entirely by the security_id
    tie-break key, so two runs over the same input are identical."""
    sig = pd.Series(
        np.zeros(100),
        index=pd.Index(range(1, 101), name="security_id"),
    )
    first = LongOnlyDecile().construct(sig, as_of=AS_OF)
    second = LongOnlyDecile().construct(sig, as_of=AS_OF)
    pd.testing.assert_series_equal(first, second)
    # With all-zero signals, the top-decile by signal-then-id picks
    # the lowest-id 10 entries.
    assert list(first.index) == list(range(1, 11))


def test_long_short_ties_short_leg_picks_lowest_ids() -> None:
    sig = pd.Series(
        np.zeros(100),
        index=pd.Index(range(1, 101), name="security_id"),
    )
    weights = LongShortDecile().construct(sig, as_of=AS_OF)
    long_ids = sorted(weights[weights > 0].index.tolist())
    short_ids = sorted(weights[weights < 0].index.tolist())
    # All-zero signal: both ranks fall back to the security_id key.
    # Both legs end up with the lowest 10 ids — a degenerate result
    # that is still deterministic. Test the determinism, not the
    # particular leg layout.
    assert long_ids == list(range(1, 11))
    assert short_ids == list(range(1, 11))


# 8 -----------------------------------------------------------------------


@pytest.mark.parametrize("n", [50, 75, 100, 250, 999, 1500])
def test_decile_size_consistency(n: int) -> None:
    long_only = LongOnlyDecile().construct(_signal(n), as_of=AS_OF)
    long_short = LongShortDecile().construct(_signal(n), as_of=AS_OF)
    assert len(long_only) == n // 10
    long_count = int((long_short > 0).sum())
    short_count = int((long_short < 0).sum())
    assert long_count == n // 10
    assert short_count == n // 10


# bonus -------------------------------------------------------------------


def test_long_only_picks_highest_signal_values() -> None:
    """A monotone signal -> top-decile picks are the largest values."""
    n = 100
    sig = pd.Series(
        np.arange(n, dtype=float),  # 0, 1, ..., 99
        index=pd.Index(range(1, n + 1), name="security_id"),
    )
    weights = LongOnlyDecile().construct(sig, as_of=AS_OF)
    # The 10 largest values sit at security_ids 91..100.
    assert sorted(weights.index.tolist()) == list(range(91, 101))


def test_exposures_are_class_constants() -> None:
    assert LongOnlyDecile().gross_exposure == 1.0
    assert LongOnlyDecile().net_exposure == 1.0
    assert LongShortDecile().gross_exposure == 2.0
    assert LongShortDecile().net_exposure == 0.0


# holding buffer ------------------------------------------------------------


@pytest.mark.parametrize(
    ("held", "expected"),
    [
        pytest.param((), range(91, 101), id="nothing held: the top decile"),
        pytest.param((81, 90), [81, 90, *range(91, 101)], id="kept to the end of the range"),
        pytest.param((80,), range(91, 101), id="sold just below the range"),
        pytest.param((95,), range(91, 101), id="held and still in the top decile"),
        pytest.param((7_777,), range(91, 101), id="sold when it leaves the universe"),
    ],
)
def test_a_held_name_is_sold_only_below_the_hold_range(
    held: Sequence[int], expected: Sequence[int]
) -> None:
    """Of 100 names the top two deciles are 81..100."""
    weights = LongOnlyDecile(hold_deciles=2).construct(_rising_signal(), as_of=AS_OF, held=held)

    assert list(weights.index) == list(expected)
    np.testing.assert_allclose(weights.to_numpy(), 1.0 / len(expected))


def test_without_a_buffer_holdings_do_not_matter() -> None:
    weights = LongOnlyDecile().construct(_rising_signal(), as_of=AS_OF, held=range(1, 101))

    assert list(weights.index) == list(range(91, 101))


def test_cap_weights_cover_the_names_the_buffer_keeps() -> None:
    caps = {sid: 10.0 for sid in range(1, 101)} | {85: 100.0}

    weights = _cap_weighted(caps, hold_deciles=2).construct(
        _rising_signal(), as_of=AS_OF, held=[80, 85]
    )

    assert list(weights.index) == [85, *range(91, 101)]
    assert weights[85] == pytest.approx(100.0 / 200.0)


@pytest.mark.parametrize("hold_deciles", [0, 11])
def test_a_hold_range_must_lie_between_one_and_ten_deciles(hold_deciles: int) -> None:
    with pytest.raises(ValueError, match="hold_deciles"):
        LongOnlyDecile(hold_deciles=hold_deciles)


# cap weights ---------------------------------------------------------------


def _cap_weighted(
    caps: dict[int, float], *, share_an_issuer: Sequence[int] = (), hold_deciles: int = 1
) -> CapWeightedLongOnlyDecile:
    def market_caps(as_of: date, security_ids: Sequence[int]) -> dict[int, float]:
        assert as_of == AS_OF
        return {sid: caps[sid] for sid in security_ids if sid in caps}

    return CapWeightedLongOnlyDecile(
        market_caps=market_caps,
        issuer_by_id={
            sid: "shared" if sid in share_an_issuer else f"issuer {sid}" for sid in range(1, 101)
        },
        hold_deciles=hold_deciles,
    )


def _rising_signal() -> pd.Series:
    """Security 100 scores highest; the top decile of 100 is 91..100."""
    ids = range(1, 101)
    return pd.Series([float(sid) for sid in ids], index=pd.Index(ids, name="security_id"))


def test_cap_weights_are_proportional_to_market_cap_within_the_decile() -> None:
    caps = {sid: 10.0 for sid in range(1, 101)} | {100: 100.0, 1: 5_000.0}

    weights = _cap_weighted(caps).construct(_rising_signal(), as_of=AS_OF)

    assert list(weights.index) == list(range(91, 101))
    assert weights.sum() == pytest.approx(1.0)
    assert weights[100] == pytest.approx(100.0 / 190.0)
    assert weights[91] == pytest.approx(10.0 / 190.0)


@pytest.mark.parametrize(
    ("classes", "weight_of_100"),
    [
        pytest.param((99, 100), 50.0 / 180.0, id="both classes in the decile"),
        pytest.param((50, 100), 50.0 / 140.0, id="the other class in the universe only"),
    ],
)
def test_share_classes_split_their_issuers_cap(
    classes: tuple[int, int], weight_of_100: float
) -> None:
    """Every class carries the whole company's cap (GOOG and GOOGL)."""
    caps = {sid: 10.0 for sid in range(1, 101)} | dict.fromkeys(classes, 100.0)

    weights = _cap_weighted(caps, share_an_issuer=classes).construct(_rising_signal(), as_of=AS_OF)

    assert weights.sum() == pytest.approx(1.0)
    assert weights[100] == pytest.approx(weight_of_100)


def test_a_pick_without_a_market_cap_is_an_error() -> None:
    """The universe rule already asked for one, so the data disagree."""
    with pytest.raises(ValueError, match="no market cap"):
        _cap_weighted({100: 1.0}).construct(_rising_signal(), as_of=AS_OF)


def test_cap_weighted_too_small_universe_returns_empty() -> None:
    assert _cap_weighted({}).construct(_signal(40), as_of=AS_OF).empty
