"""Testes unitários das consultas parametrizadas."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import psycopg
import pytest

from datalab import queries as queries_module
from datalab.config import DatabaseSettings
from datalab.errors import DataLoadError
from datalab.queries import COURSE_SUMMARY_SQL, course_summary

SETTINGS = DatabaseSettings(
    host="localhost",
    port=5433,
    dbname="datalab",
    user="datalab",
    password="senha-ficticia",
)


class FakeCursor:
    def __init__(self, log: list[tuple[Any, ...]], fail: bool = False) -> None:
        self.log = log
        self.fail = fail
        self.description = [
            SimpleNamespace(name="course"),
            SimpleNamespace(name="students"),
            SimpleNamespace(name="approval_rate_pct"),
        ]

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def execute(self, sql: str, params: Any = None) -> None:
        self.log.append(("execute", sql, params))
        if self.fail:
            raise psycopg.OperationalError("falha simulada")

    def fetchall(self) -> list[tuple[Any, ...]]:
        return [("Ciência de Dados", 40, 70.0)]


class FakeConnection:
    def __init__(self, log: list[tuple[Any, ...]], fail: bool = False) -> None:
        self.log = log
        self.fail = fail

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.log, self.fail)


def test_course_summary_uses_parameterized_query(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[tuple[Any, ...]] = []
    monkeypatch.setattr(queries_module, "connect", lambda settings=None: FakeConnection(log))

    result = course_summary("  2026.2  ", settings=SETTINGS)

    assert result == [{"course": "Ciência de Dados", "students": 40, "approval_rate_pct": 70.0}]
    assert log == [("execute", COURSE_SUMMARY_SQL, ("2026.2",))]
    assert "WHERE semester = %s" in COURSE_SUMMARY_SQL
    assert "2026.2" not in COURSE_SUMMARY_SQL


def test_course_summary_rejects_blank_semester() -> None:
    with pytest.raises(ValueError, match="semestre"):
        course_summary("   ")


def test_course_summary_wraps_database_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        queries_module, "connect", lambda settings=None: FakeConnection(log, fail=True)
    )

    with pytest.raises(DataLoadError, match="Falha ao consultar indicadores"):
        course_summary("2026.2", settings=SETTINGS)
