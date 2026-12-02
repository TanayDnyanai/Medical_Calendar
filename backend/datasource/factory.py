"""Data source factory for the standalone calendar.

Only Neon / Lakebase Postgres is supported. This keeps the service volatile
and stateless: all state lives in Postgres, nothing on the app server.
"""

from __future__ import annotations

from .. import config
from ..domain import DataSourceError
from .base import DataSource

_instance: DataSource | None = None


def build_data_source() -> DataSource:
    if config.NEON_DATABASE_URL:
        from .postgres import PostgresDataSource

        return PostgresDataSource()

    raise DataSourceError(
        "DATABASE_URL is not set. Add the Neon connection string to .env.",
        code="bad_config",
    )


def get_data_source() -> DataSource:
    global _instance
    if _instance is None:
        _instance = build_data_source()
    return _instance


def set_data_source(source: DataSource) -> None:
    """Used by tests."""
    global _instance
    _instance = source


def reset_data_source() -> None:
    global _instance
    _instance = None
