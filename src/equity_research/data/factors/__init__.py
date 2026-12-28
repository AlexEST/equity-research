"""External factor-data fetchers (Kenneth French data library, ...).

Each fetcher caches the parsed result on disk so the validation
pipeline does not re-download on every run.
"""

from equity_research.data.factors.french import FrenchDataFetcher, Region

__all__ = ["FrenchDataFetcher", "Region"]
