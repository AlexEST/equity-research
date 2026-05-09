"""Per-tree conftest stub.

DB scaffolding (``db_engine`` / ``db_session``) was lifted to the
top-level ``tests/conftest.py`` so other test trees (``tests/universe/``
etc.) can request the same fixtures without producing two engines that
race on ``DROP DATABASE``. Keep this file in place; deleting it would
prompt pytest to re-collect everything under ``tests/data/`` against
the rootdir conftest, which is identical in effect — but having an
empty stub makes the layout obvious to readers.
"""
