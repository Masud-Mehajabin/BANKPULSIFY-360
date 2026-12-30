"""Tests for pooled Oracle connection configuration."""

import pytest
from config import Settings
from src import db


class FakeConnection:
    def __init__(self) -> None:
        self.call_timeout = 0
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakePool:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def acquire(self) -> FakeConnection:
        return self.connection


def test_pooled_connection_applies_timeout_and_returns_to_pool(monkeypatch) -> None:
    connection = FakeConnection()
    pool = FakePool(connection)
    monkeypatch.setattr(db, "_create_pool", lambda *args: pool)
    settings = Settings(
        oracle_user="readonly",
        oracle_password="secret",
        oracle_dsn="db.example:1521/service",
        oracle_tcp_connect_timeout_seconds=7.5,
        oracle_query_timeout_ms=12_345,
    )

    with db.get_connection(settings) as acquired:
        assert acquired is connection
        assert acquired.call_timeout == 12_345
        assert not acquired.closed

    assert connection.closed


def test_pool_uses_configured_tcp_connect_timeout(monkeypatch) -> None:
    captured = {}

    def create_pool(**kwargs):
        captured.update(kwargs)
        return FakePool(FakeConnection())

    monkeypatch.setattr(db.oracledb, "create_pool", create_pool)
    monkeypatch.setattr(db.oracledb, "is_thin_mode", lambda: True)

    pool = db._create_pool.__wrapped__(
        "readonly",
        "secret",
        "db.example/service",
        4.0,
    )

    assert isinstance(pool, FakePool)
    assert captured["tcp_connect_timeout"] == 4.0


def test_connection_error_identifies_missing_environment_settings(monkeypatch) -> None:
    monkeypatch.delenv("ORACLE_USER", raising=False)

    with pytest.raises(db.OracleConnectionError, match="ORACLE_USER"):
        with db.get_connection(Settings(_env_file=None)):
            raise AssertionError("Missing settings must fail before acquiring.")
