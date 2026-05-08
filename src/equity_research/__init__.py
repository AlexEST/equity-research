"""Equity factor research platform.

Top-level package. Submodules are introduced per build step:
* ``data`` — ingestion, storage, validation, point-in-time access (Step 2+)
* ``universe`` — historical index membership (later)
* ``backtester`` — vectorized cross-sectional backtester (later)
* ``strategies`` — factor strategy implementations (later)
* ``validation`` — walk-forward, purged k-fold, Deflated Sharpe (later)
* ``reporting`` — performance reports (later)
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("equity-research")
except PackageNotFoundError:  # pragma: no cover — only when running from source w/o install
    __version__ = "0.0.0"

__all__ = ["__version__"]
