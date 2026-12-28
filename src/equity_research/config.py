"""Application configuration.

Loaded from environment variables and the ``.env`` file (in that priority order,
with env vars winning). Add fields here as later build steps need them; keep the
defaults usable in dev so the test suite runs without a populated ``.env``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["json", "console"]
Environment = Literal["dev", "test", "prod"]


class Settings(BaseSettings):
    """Project-wide settings.

    Field naming follows the ``UPPER_SNAKE_CASE`` env-var convention; pydantic
    matches them case-insensitively. Unknown env vars are ignored so the same
    ``.env`` can serve future build steps without breaking earlier ones.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Environment = "dev"
    log_level: LogLevel = "INFO"
    log_format: LogFormat = "json"

    # PostgreSQL DSN. Default targets the local docker-compose stack so the
    # smoke suite has a sane fallback; production / CI override via env.
    database_url: str = (
        "postgresql+psycopg://equity:equity_dev_password@localhost:5432/equity_research"
    )

    # ----- SEC EDGAR -----
    # SEC requires every request to identify the caller (org + email) in the
    # User-Agent. The fair-access cap is 10 requests/second per IP; we set the
    # client default below that to leave headroom and absorb retries.
    # https://www.sec.gov/os/accessing-edgar-data
    edgar_user_agent: str = "Equity Research Platform contact@example.com"
    edgar_base_url: str = "https://data.sec.gov"
    edgar_rate_limit_per_second: float = 8.0
    # Where on-disk JSON dumps of EDGAR responses live. Cached so reprocessing
    # the catalog/parser doesn't re-hit SEC. Resolved relative to the working
    # directory; the default sits under the gitignored `/data/` tree.
    edgar_cache_dir: Path = Path("data/raw/edgar")

    # ----- EODHD -----
    # All World Extended plan: ~1000 calls/min, 100k calls/day.
    # API key passed as ?api_token=... query parameter.
    eodhd_api_key: str = ""
    eodhd_base_url: str = "https://eodhd.com/api"
    # Conservative cap below the documented 1000/min to leave headroom.
    eodhd_rate_limit_per_second: float = 12.0
    # On-disk cache of raw EODHD JSON. Same rationale as edgar_cache_dir.
    eodhd_cache_dir: Path = Path("data/raw/eodhd")
    # Parquet output root for time-series at rest. Layout is
    # ``{dir}/prices_daily/exchange={E}/year={Y}/prices.parquet``.
    parquet_dir: Path = Path("data/parquet")

    # ----- FRED -----
    # Risk-free rate provider for backtester excess returns
    # (3-month T-bill, FRED series DGS3MO). Tests use the FlatRateProvider
    # so an empty key here does not break the suite.
    fred_api_key: str = ""
    fred_cache_dir: Path = Path("data/raw/fred")

    # ----- Ken French data library -----
    # UMD (momentum check) and RF (monthly risk-free rate used by the
    # validation scripts). Public, no key; cached so reruns stay offline.
    french_cache_dir: Path = Path("data/raw/french")

    # ----- Gold and trend following -----
    # World Bank and SPDR Gold Shares; AQR's time-series momentum factor.
    # Public, no key. Not all of the files may be passed on.
    gold_cache_dir: Path = Path("data/raw/gold")
    aqr_cache_dir: Path = Path("data/raw/aqr")

    # ----- Real funds in euros and dollars -----
    # Prices saved by hand from the broker, one CSV per fund; the overnight
    # euro rate from the European Central Bank. No key.
    funds_dir: Path = Path("data/raw/funds")
    ecb_cache_dir: Path = Path("data/raw/ecb")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a process-wide cached :class:`Settings` instance.

    Cached so config-driven setup (e.g. logging) is idempotent within a run.
    Call :meth:`get_settings.cache_clear` in tests that mutate the environment.
    """
    return Settings()
