"""Testes unitários da etapa de carga (sem banco real, com dublês de teste)."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest

from datalab.config import DatabaseSettings
from datalab.errors import DataLoadError
from datalab.etl import load as load_module
from datalab.etl.load import (
    CREATE_SCHEMA_SQL,
    CREATE_TABLE_SQL,
    UPSERT_SQL,
    load_students,
    summarize_students,
)

SETTINGS = DatabaseSettings(
    host="localhost",
    port=5433,
    dbname="datalab",
    user="datalab",
    password="senha-ficticia",
)


def _record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "student_code": "EST-0001",
        "semester": "2026.1",
        "course": "Ciência de Dados",
        "study_hours": 10.0,
        "attendance_rate": 0.8,
        "previous_score": 70.0,
        "final_score": 85.0,
        "score_change": 15.0,
        "approved": True,
        "performance_level": "high",
    }
    record.update(overrides)
    return record


class FakeCursor:
    def __init__(self, log: list[tuple[Any, ...]], summary: tuple[Any, ...] | None = None) -> None:
        self.log = log
        self.summary = summary
        self.description = None

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def execute(self, sql: str, params: Any = None) -> None:
        self.log.append(("execute", sql, params))

    def executemany(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        self.log.append(("executemany", sql, rows))

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.summary


class FakeConnection:
    def __init__(self, log: list[tuple[Any, ...]], summary: tuple[Any, ...] | None = None) -> None:
        self.log = log
        self.summary = summary

    def __enter__(self) -> FakeConnection:
        self.log.append(("enter",))
        return self

    def __exit__(self, *exc_info: object) -> bool:
        self.log.append(("exit",))
        return False

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.log, self.summary)


def _patch_connect(
    monkeypatch: pytest.MonkeyPatch,
    log: list[tuple[Any, ...]],
    summary: tuple[Any, ...] | None = None,
) -> list[DatabaseSettings | None]:
    received: list[DatabaseSettings | None] = []

    def fake_connect(settings: DatabaseSettings | None = None) -> FakeConnection:
        received.append(settings)
        return FakeConnection(log, summary)

    monkeypatch.setattr(load_module, "connect", fake_connect)
    return received


def test_load_creates_structure_and_uses_parameterized_upsert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log: list[tuple[Any, ...]] = []
    received = _patch_connect(monkeypatch, log)
    records = [_record(), _record(student_code="EST-0002", approved=False)]

    loaded = load_students(records, settings=SETTINGS)

    assert loaded == 2
    assert received == [SETTINGS]
    assert log[0] == ("enter",)
    assert log[1] == ("execute", CREATE_SCHEMA_SQL, None)
    assert log[2] == ("execute", CREATE_TABLE_SQL, None)
    assert log[3][0] == "executemany"
    assert log[3][1] is UPSERT_SQL
    assert log[3][2][0] == (
        "EST-0001",
        "2026.1",
        "Ciência de Dados",
        10.0,
        0.8,
        70.0,
        85.0,
        15.0,
        True,
        "high",
    )
    assert log[-1] == ("exit",)


def test_upsert_sql_is_idempotent_and_parameterized() -> None:
    assert "ON CONFLICT (student_code, semester) DO UPDATE" in UPSERT_SQL
    assert UPSERT_SQL.count("%s") == 10
    assert "EST-0001" not in UPSERT_SQL
    assert "CREATE TABLE IF NOT EXISTS" in CREATE_TABLE_SQL
    assert "PRIMARY KEY (student_code, semester)" in CREATE_TABLE_SQL
    assert "CHECK" in CREATE_TABLE_SQL


def test_load_rejects_empty_records_without_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[tuple[Any, ...]] = []
    received = _patch_connect(monkeypatch, log)

    with pytest.raises(DataLoadError, match="Nenhum registro"):
        load_students([], settings=SETTINGS)

    assert received == []
    assert log == []


def test_load_rejects_incomplete_record_without_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[tuple[Any, ...]] = []
    received = _patch_connect(monkeypatch, log)
    incomplete = _record()
    del incomplete["performance_level"]

    with pytest.raises(DataLoadError, match="performance_level"):
        load_students([incomplete], settings=SETTINGS)

    assert received == []


def test_load_wraps_database_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_connect(settings: DatabaseSettings | None = None) -> Any:
        raise psycopg.OperationalError("conexão simulada indisponível")

    monkeypatch.setattr(load_module, "connect", failing_connect)

    with pytest.raises(DataLoadError, match="Falha ao carregar dados"):
        load_students([_record()], settings=SETTINGS)


def test_summarize_students_converts_database_types(monkeypatch: pytest.MonkeyPatch) -> None:
    from decimal import Decimal

    log: list[tuple[Any, ...]] = []
    _patch_connect(monkeypatch, log, summary=(120, 80, Decimal("72.50"), Decimal("0.8125")))

    summary = summarize_students(settings=SETTINGS)

    assert summary == {
        "total_rows": 120,
        "approved_rows": 80,
        "avg_final_score": 72.5,
        "avg_attendance_rate": 0.8125,
    }


def test_summarize_students_requires_result(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[tuple[Any, ...]] = []
    _patch_connect(monkeypatch, log, summary=None)

    with pytest.raises(DataLoadError, match="não retornou resultados"):
        summarize_students(settings=SETTINGS)
