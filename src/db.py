"""Oracle thin-mode connection pool for the read-only BI account."""

from contextlib import contextmanager
from typing import Iterator

import oracledb
import streamlit as st

from config import Settings, get_settings


class OracleConnectionError(RuntimeError):
    """Raised when an Oracle connection cannot be established or acquired."""


class OracleQueryError(RuntimeError):
    """Raised when a read-only BI query fails."""


def _validate_credentials(settings: Settings) -> None:
    required = {
        "ORACLE_USER": settings.oracle_user,
        "ORACLE_PASSWORD": settings.oracle_password,
        "ORACLE_DSN": settings.oracle_dsn,
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise OracleConnectionError(
            "Oracle data source requires these .env settings: "
            + ", ".join(missing)
        )


@st.cache_resource(show_spinner=False)
def _create_pool(
    user: str,
    password: str,
    dsn: str,
    tcp_connect_timeout_seconds: float,
) -> oracledb.ConnectionPool:
    """Create and reuse the Oracle connection pool."""

    if not oracledb.is_thin_mode():
        raise OracleConnectionError(
            "The BI dashboard requires python-oracledb thin mode."
        )
    try:
        return oracledb.create_pool(
            user=user,
            password=password,
            dsn=dsn,
            min=1,
            max=5,
            increment=1,
            getmode=oracledb.POOL_GETMODE_WAIT,
            wait_timeout=10_000,
            timeout=300,
            tcp_connect_timeout=tcp_connect_timeout_seconds,
        )
    except oracledb.Error as exc:
        raise OracleConnectionError(
            "Unable to connect to Oracle within "
            f"{tcp_connect_timeout_seconds:g} second(s). Check the VPN/network, "
            "ORACLE_DSN, and read-only ORACLE_USER credentials in .env."
        ) from exc


@contextmanager
def get_connection(
    settings: Settings | None = None,
) -> Iterator[oracledb.Connection]:
    """Acquire a pooled connection and enforce the configured query timeout."""

    settings = settings or get_settings()
    _validate_credentials(settings)
    try:
        pool = _create_pool(
            settings.oracle_user or "",
            settings.oracle_password or "",
            settings.oracle_dsn or "",
            settings.oracle_tcp_connect_timeout_seconds,
        )
    except OracleConnectionError:
        raise
    except oracledb.Error as exc:
        raise OracleConnectionError(
            "Unable to acquire an Oracle connection. Check database availability "
            "and connection-pool capacity."
        ) from exc

    try:
        connection = pool.acquire()
    except oracledb.Error as exc:
        raise OracleConnectionError(
            "Unable to acquire an Oracle connection. Check database availability "
            "and connection-pool capacity."
        ) from exc

    try:
        connection.call_timeout = settings.oracle_query_timeout_ms
        yield connection
    finally:
        connection.close()
