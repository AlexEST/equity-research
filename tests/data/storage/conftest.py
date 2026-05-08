"""Storage-tests-only fixtures.

The shared DB scaffolding (``_admin_engine``, ``db_engine``, ``db_session``)
lives one level up in :mod:`tests.data.conftest` so ingestion tests can
reuse it. Anything specific to the storage package belongs here.
"""
