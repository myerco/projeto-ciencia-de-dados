"""Testes de integração com um PostgreSQL real.

Executar somente com o banco dos alunos disponível e com
``DATALAB_RUN_INTEGRATION=1``. Os testes usam códigos de estudante fictícios
com o prefixo ``TST-`` e removem esses registros ao final.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest

from datalab.config import DatabaseSettings
from datalab.db import connect
from datalab.errors import DataLoadError
from datalab.etl.load import load_students, summarize_students
from datalab.etl.pipeline import run_pipeline
from datalab.queries import course_summary

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("DATALAB_RUN_INTEGRATION") != "1",
        reason="Defina DATALAB_RUN_INTEGRATION=1 e um PostgreSQL real para rodar a integração.",
    ),
]


@pytest.fixture
def settings() -> DatabaseSettings:
    return DatabaseSettings.from_env()


@pytest.fixture
def cleanup_test_rows(settings: DatabaseSettings) -> Iterator[None]:
    yield
    with connect(settings) as connection:
        with connection.cursor() as cursor:
            # A tabela pode não existir se um teste falhar antes da primeira carga.
            cursor.execute("SELECT to_regclass('academic.student_performance')")
            table_exists = cursor.fetchone()
            if table_exists is not None and table_exists[0] is not None:
                cursor.execute(
                    "DELETE FROM academic.student_performance WHERE student_code LIKE %s",
                    ("TST-%",),
                )


def _record(
    student_code: str,
    course: str,
    final_score: float,
    *,
    approved: bool = True,
    performance_level: str = "high",
    semester: str = "2099.1",
) -> dict[str, Any]:
    return {
        "student_code": student_code,
        "semester": semester,
        "course": course,
        "study_hours": 9.0,
        "attendance_rate": 0.9,
        "previous_score": 70.0,
        "final_score": final_score,
        "score_change": round(final_score - 70.0, 2),
        "approved": approved,
        "performance_level": performance_level,
    }


def test_load_is_idempotent_updates_rows_and_supports_queries(
    settings: DatabaseSettings, cleanup_test_rows: None
) -> None:
    records = [
        _record("TST-9001", "Curso Teste A", 82.0),
        _record(
            "TST-9002",
            "Curso Teste B",
            55.0,
            approved=False,
            performance_level="low",
        ),
    ]

    assert load_students(records, settings=settings) == 2
    first_summary = summarize_students(settings=settings)

    # Reexecutar a carga com os mesmos dados não pode duplicar registros.
    assert load_students(records, settings=settings) == 2
    second_summary = summarize_students(settings=settings)
    assert second_summary == first_summary

    # Atualizar um registro existente deve refletir no banco (UPSERT).
    updated = [
        _record("TST-9001", "Curso Teste A", 95.0),
        records[1],
    ]
    assert load_students(updated, settings=settings) == 2

    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM academic.student_performance "
                "WHERE student_code = %s AND semester = %s",
                ("TST-9001", "2099.1"),
            )
            count_row = cursor.fetchone()
            cursor.execute(
                "SELECT final_score, approved, performance_level "
                "FROM academic.student_performance "
                "WHERE student_code = %s AND semester = %s",
                ("TST-9001", "2099.1"),
            )
            updated_row = cursor.fetchone()

    assert count_row == (1,)
    assert updated_row is not None
    assert float(updated_row[0]) == pytest.approx(95.0)
    assert updated_row[1] is True
    assert updated_row[2] == "high"

    # Consulta parametrizada por semestre.
    summary = course_summary("2099.1", settings=settings)
    by_course = {row["course"]: row for row in summary}
    assert by_course["Curso Teste A"]["students"] == 1
    assert by_course["Curso Teste A"]["approval_rate_pct"] == pytest.approx(100.0)
    assert by_course["Curso Teste B"]["students"] == 1
    assert by_course["Curso Teste B"]["approval_rate_pct"] == pytest.approx(0.0)

    # O total geral continua consistente após as duas cargas e a atualização.
    final_summary = summarize_students(settings=settings)
    assert final_summary["total_rows"] == first_summary["total_rows"]


def test_load_rolls_back_transaction_when_database_rejects_data(
    settings: DatabaseSettings, cleanup_test_rows: None
) -> None:
    valid = _record("TST-ROLL1", "Curso Teste Rollback", 75.0, performance_level="medium")
    assert load_students([valid], settings=settings) == 1
    before = summarize_students(settings=settings)

    invalid = _record("TST-ROLL2", "Curso Teste Rollback", 80.0, performance_level="invalid")
    with pytest.raises(DataLoadError, match="Falha ao carregar dados"):
        load_students([invalid], settings=settings)

    after = summarize_students(settings=settings)
    assert after == before

    with connect(settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM academic.student_performance WHERE student_code = %s",
                ("TST-ROLL2",),
            )
            assert cursor.fetchone() == (0,)


def test_run_pipeline_with_sample_data_is_idempotent(settings: DatabaseSettings) -> None:
    first = run_pipeline(settings=settings)
    second = run_pipeline(settings=settings)

    assert first.extracted_rows == 120
    assert first.transformed_rows == 120
    assert first.loaded_rows == 120
    assert first.summary["total_rows"] == second.summary["total_rows"]
    assert first.summary["approved_rows"] > 0
    assert 0 < first.summary["avg_final_score"] <= 100

    rows = course_summary("2026.2", settings=settings)
    assert {row["course"] for row in rows} == {
        "Ciência de Dados",
        "Engenharia de Dados",
        "Sistemas de Informação",
    }
    assert sum(row["students"] for row in rows) == 60
