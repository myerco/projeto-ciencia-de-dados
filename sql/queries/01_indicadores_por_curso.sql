-- =============================================================================
-- Indicadores por curso em um semestre letivo.
-- =============================================================================
-- Exemplo de uso no psql (a variável é interpolada com aspas seguras pelo psql):
--
--   \set semester '2026.2'
--   \i sql/queries/01_indicadores_por_curso.sql
--
-- No código Python, a mesma consulta está em src/datalab/queries.py e usa
-- parâmetro (%s) via psycopg — nunca concatene valores na string SQL.
-- =============================================================================

SELECT
    course,
    COUNT(*) AS students,
    COUNT(*) FILTER (WHERE approved) AS approved_students,
    ROUND(100.0 * COUNT(*) FILTER (WHERE approved) / COUNT(*), 1) AS approval_rate_pct,
    ROUND(AVG(final_score), 2) AS avg_final_score,
    ROUND(AVG(attendance_rate), 4) AS avg_attendance_rate
FROM academic.student_performance
WHERE semester = :'semester'
GROUP BY course
ORDER BY course;
