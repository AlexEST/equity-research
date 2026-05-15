"""Debug script: introspect why UniverseDataReaderPrefetched returns
empty candidates / passes nothing through the hard filter.

Usage:
    uv run python -m scripts.debug_universe
"""

from __future__ import annotations

from datetime import date

from equity_research.config import get_settings
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.session import session_scope
from equity_research.universe.data_access import UniverseDataReaderPrefetched
from equity_research.universe.rules import UniverseConfig


def main() -> None:
    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    with session_scope() as session:
        reader = UniverseDataReaderPrefetched(session, storage)

        print(f"close_panel shape:  {reader._close_panel.shape}")
        print(f"dv_panel shape:     {reader._dv_panel.shape}")
        print(f"first_bar_map size: {len(reader._first_bar_map)}")
        idx_min = reader._close_panel.index.min()
        idx_max = reader._close_panel.index.max()
        print(f"close_panel index range: {idx_min} -> {idx_max}")

        as_of = date(2015, 6, 30)
        print(f"\n--- list_candidates({as_of}) ---")
        candidates = reader.list_candidates(as_of)
        print(f"total candidates: {len(candidates)}")

        # Sample first 5 with values
        for c in candidates[:5]:
            print(
                f"  sid={c.security_id}  type={c.asset_type}  "
                f"first_bar={c.listing_first_bar}  close={c.close_t_minus_1}  "
                f"adv60={c.adv_60d}  shares={c.shares_outstanding}"
            )

        # Aggregate stats: how many have non-None close, adv, etc?
        n_total = len(candidates)
        n_close = sum(1 for c in candidates if c.close_t_minus_1 is not None)
        n_adv = sum(1 for c in candidates if c.adv_60d is not None)
        n_first_bar = sum(1 for c in candidates if c.listing_first_bar is not None)
        n_shares = sum(1 for c in candidates if c.shares_outstanding is not None)
        print(
            f"\nfield coverage out of {n_total}:\n"
            f"  close non-None: {n_close}\n"
            f"  adv60 non-None: {n_adv}\n"
            f"  first_bar non-None: {n_first_bar}\n"
            f"  shares non-None: {n_shares}"
        )

        # Apply config rule manually to see what's failing
        cfg = UniverseConfig(
            min_price=5.0,
            min_market_cap=0.0,
            min_adv_60d=5_000_000.0,
            min_listing_days=252,
        )
        n_pass_type = sum(1 for c in candidates if c.asset_type not in cfg.exclude_security_types)
        n_pass_listing = sum(
            1
            for c in candidates
            if c.listing_first_bar is not None
            and (as_of - c.listing_first_bar).days >= max(cfg.min_listing_days, 60)
        )
        n_pass_price = sum(
            1
            for c in candidates
            if c.close_t_minus_1 is not None and c.close_t_minus_1 >= cfg.min_price
        )
        n_pass_adv = sum(
            1 for c in candidates if c.adv_60d is not None and c.adv_60d >= cfg.min_adv_60d
        )
        print(
            f"\nfilter pass rates:\n"
            f"  asset_type ok: {n_pass_type}\n"
            f"  listing_age ok: {n_pass_listing}\n"
            f"  price>=$5 ok: {n_pass_price}\n"
            f"  adv>=$5M ok: {n_pass_adv}"
        )


if __name__ == "__main__":
    main()
