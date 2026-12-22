"""Carga: grava os dados transformados no PostgreSQL de forma idempotente."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

import psycopg

from datalab.config import DatabaseSettings
from datalab.db import connect
from datalab.errors import DataLoadError

logger = logging.getLogger(__name__)

SCHEMA_NAME = "academic"
TABLE_NAME = "student_performance"

TABLE_COLUMNS = (
    "student_code",
    "semester",
    "course",
    "study_hours",
    "attendance_rate",
    "previous_score",
    "final_score",
    "score_change",
    "approved",
    "performance_level",
)

CREATE_SCHEMA_SQL = "CREATE SCHEMA IF NOT EXISTS academic"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS academic.student_performance (
    student_code       VARCHAR(20)  NOT NULL,
    semester           VARCHAR(10)  NOT NULL,
    course             VARCHAR(100) NOT NULL,
    study_hours        NUMERIC(6, 2)  NOT NULL CHECK (study_hours >= 0),
    attendance_rate    NUMERIC(6, 4)  NOT NULL CHECK (attendance_rate BETWEEN 0 AND 1),
    previous_score     NUMERIC(5, 2)  NOT NULL CHECK (previous_score BETWEEN 0 AND 100),
    final_score        NUMERIC(5, 2)  NOT NULL CHECK (final_score BETWEEN 0 AND 100),
    score_change       NUMERIC(6, 2)  NOT NULL,
    approved           BOOLEAN      NOT NULL,
    performance_level  VARCHAR(10)  NOT NULL
        CHECK (performance_level IN ('low', 'medium', 'high')),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_code, semester)
)
"""

# UPSERT idempotente: reexecutar o pipeline atualiza os registros existentes
# em vez de duplicá-los. Todos os valores são enviados como parâmetros (%s).
UPSERT_SQL = """
INSERT INTO academic.student_performance (
    student_code,
    semester,
    course,
    study_hours,
    attendance_rate,
    previous_score,
    final_score,
    score_change,
    approved,
    performance_level
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (student_code, semester) DO UPDATE SET
    course = EXCLUDED.course,
    study_hours = EXCLUDED.study_hours,
    attendance_rate = EXCLUDED.attendance_rate,
    previous_score = EXCLUDED.previous_score,
    final_score = EXCLUDED.final_score,
    score_change = EXCLUDED.score_change,
    approved = EXCLUDED.approved,
    performance_level = EXCLUDED.performance_level,
    updated_at = CURRENT_TIMESTAMP
"""

SUMMARY_SQL = """
SELECT
    COUNT(*) AS total_rows,
    COUNT(*) FILTER (WHERE approved) AS approved_rows,
    COALESCE(ROUND(AVG(final_score), 2), 0) AS avg_final_score,
    COALESCE(ROUND(AVG(attendance_rate), 4), 0) AS avg_attendance_rate
FROM academic.student_performance
"""


def _prepare_rows(records: Sequence[Mapping[str, Any]]) -> list[tuple[Any, ...]]:
    """Valida as chaves esperadas e converte cada registro em uma tupla ordenada."""
    if not records:
        raise DataLoadError("Nenhum registro foi informado para carga.")

    rows: list[tuple[Any, ...]] = []
    for position, record in enumerate(records, start=1):
        missing = [column for column in TABLE_COLUMNS if column not in record]
        if missing:
            raise DataLoadError(
                f"Registro {position} sem colunas obrigatórias: {', '.join(missing)}"
            )
        rows.append(tuple(record[column] for column in TABLE_COLUMNS))
    return rows


def load_students(
    records: Sequence[Mapping[str, Any]],
    settings: DatabaseSettings | None = None,
) -> int:
    """Cria a estrutura necessária e faz UPSERT dos registros no PostgreSQL.

    A carga é transacional e idempotente: em caso de erro, a transação é
    revertida; em caso de reexecução, os registros são atualizados pela chave
    primária ``(student_code, semester)``.

    Args:
        records: Lista de dicionários já transformados.
        settings: Configuração opcional de conexão; por padrão lê o ambiente.

    Returns:
        Quantidade de registros enviados ao banco.

    Raises:
        DataLoadError: Se os registros estiverem incompletos ou se o banco
            rejeitar a operação.
    """
    rows = _prepare_rows(records)
    resolved = settings or DatabaseSettings.from_env()

    try:
        with connect(resolved) as connection:
            with connection.cursor() as cursor:
                cursor.execute(CREATE_SCHEMA_SQL)
                cursor.execute(CREATE_TABLE_SQL)
                cursor.executemany(UPSERT_SQL, rows)
    except psycopg.Error as exc:
        raise DataLoadError(f"Falha ao carregar dados no PostgreSQL: {exc}") from exc

    logger.info("Carga concluída: %d registros inseridos ou atualizados.", len(rows))
    return len(rows)


def summarize_students(settings: DatabaseSettings | None = None) -> dict[str, int | float]:
    """Retorna indicadores gerais da tabela carregada.

    Returns:
        Dicionário com ``total_rows``, ``approved_rows``, ``avg_final_score`` e
        ``avg_attendance_rate``.

    Raises:
        DataLoadError: Se a consulta falhar ou não retornar resultados.
    """
    resolved = settings or DatabaseSettings.from_env()
    try:
        with connect(resolved) as connection:
            with connection.cursor() as cursor:
                cursor.execute(SUMMARY_SQL)
                row = cursor.fetchone()
    except psycopg.Error as exc:
        raise DataLoadError(f"Falha ao consultar o resumo no PostgreSQL: {exc}") from exc

    if row is None:
        raise DataLoadError("A consulta de resumo não retornou resultados.")
    return {
        "total_rows": int(row[0]),
        "approved_rows": int(row[1]),
        "avg_final_score": float(row[2]),
        "avg_attendance_rate": float(row[3]),
    }
