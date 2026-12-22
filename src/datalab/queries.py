"""Consultas SQL parametrizadas reutilizadas por notebooks e exemplos."""

from __future__ import annotations

from typing import Any

import psycopg

from datalab.config import DatabaseSettings
from datalab.db import connect
from datalab.errors import DataLoadError

COURSE_SUMMARY_SQL = """
SELECT
    course,
    COUNT(*) AS students,
    COUNT(*) FILTER (WHERE approved) AS approved_students,
    ROUND(100.0 * COUNT(*) FILTER (WHERE approved) / COUNT(*), 1)::float8 AS approval_rate_pct,
    ROUND(AVG(final_score), 2)::float8 AS avg_final_score,
    ROUND(AVG(attendance_rate), 4)::float8 AS avg_attendance_rate
FROM academic.student_performance
WHERE semester = %s
GROUP BY course
ORDER BY course
"""


def course_summary(
    semester: str,
    settings: DatabaseSettings | None = None,
) -> list[dict[str, Any]]:
    """Indicadores por curso em um semestre, usando consulta parametrizada.

    Args:
        semester: Semestre letivo, por exemplo ``"2026.2"``.
        settings: Configuração opcional de conexão.

    Returns:
        Lista de dicionários, um por curso.

    Raises:
        ValueError: Se o semestre estiver vazio.
        DataLoadError: Se a consulta falhar no banco.
    """
    if not semester or not semester.strip():
        raise ValueError("O semestre deve ser informado (exemplo: '2026.2').")

    resolved = settings or DatabaseSettings.from_env()
    try:
        with connect(resolved) as connection:
            with connection.cursor() as cursor:
                # O valor do semestre vai como parâmetro (%s), nunca concatenado.
                cursor.execute(COURSE_SUMMARY_SQL, (semester.strip(),))
                columns = [description.name for description in cursor.description or []]
                rows = cursor.fetchall()
    except psycopg.Error as exc:
        raise DataLoadError(f"Falha ao consultar indicadores por curso: {exc}") from exc

    return [dict(zip(columns, row, strict=True)) for row in rows]
