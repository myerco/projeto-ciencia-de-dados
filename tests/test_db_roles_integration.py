"""Testes de integração dos papéis administrativo e aluno no PostgreSQL.

Requer ``DATALAB_RUN_INTEGRATION=1`` e as variáveis dos três usuários:
``DATALAB_DB_*`` (serviço/ETL), ``DATALAB_ADMIN_DB_*`` e ``DATALAB_STUDENT_DB_*``.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql

from datalab.config import DatabaseSettings
from datalab.db import connect

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("DATALAB_RUN_INTEGRATION") != "1",
        reason="Defina DATALAB_RUN_INTEGRATION=1 e um PostgreSQL real para rodar a integração.",
    ),
]

REQUIRED_ROLE_ENV = (
    "DATALAB_ADMIN_DB_USER",
    "DATALAB_ADMIN_DB_PASSWORD",
    "DATALAB_STUDENT_DB_USER",
    "DATALAB_STUDENT_DB_PASSWORD",
)


def _settings(prefix: str) -> DatabaseSettings:
    return DatabaseSettings(
        host=os.environ["DATALAB_DB_HOST"],
        port=int(os.environ["DATALAB_DB_PORT"]),
        dbname=os.environ["DATALAB_DB_NAME"],
        user=os.environ[f"{prefix}_USER"],
        password=os.environ[f"{prefix}_PASSWORD"],
    )


def _missing_role_env() -> list[str]:
    return [name for name in REQUIRED_ROLE_ENV if not os.environ.get(name)]


@pytest.fixture
def owner_settings() -> DatabaseSettings:
    return DatabaseSettings.from_env()


@pytest.fixture
def admin_settings() -> DatabaseSettings:
    if _missing_role_env():
        pytest.skip("Variáveis dos papéis administrativo/aluno não definidas.")
    return _settings("DATALAB_ADMIN_DB")


@pytest.fixture
def student_settings() -> DatabaseSettings:
    if _missing_role_env():
        pytest.skip("Variáveis dos papéis administrativo/aluno não definidas.")
    return _settings("DATALAB_STUDENT_DB")


@pytest.fixture
def academic_probe(owner_settings: DatabaseSettings) -> Iterator[None]:
    """Cria uma tabela temporária em academic como conta de serviço (dono)."""
    with connect(owner_settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE IF EXISTS academic.tst_role_probe")
            cursor.execute(
                "CREATE TABLE academic.tst_role_probe (id INTEGER PRIMARY KEY, note TEXT)"
            )
            cursor.execute(
                "INSERT INTO academic.tst_role_probe (id, note) VALUES (%s, %s)", (1, "ok")
            )
    try:
        yield
    finally:
        with connect(owner_settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE IF EXISTS academic.tst_role_probe")


def test_student_reads_tables_created_by_owner_in_academic(
    student_settings: DatabaseSettings, academic_probe: None
) -> None:
    with connect(student_settings) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id, note FROM academic.tst_role_probe")
            rows = cursor.fetchall()

    assert rows == [(1, "ok")]


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO academic.tst_role_probe (id, note) VALUES (99, 'proibido')",
        "UPDATE academic.tst_role_probe SET note = 'proibido'",
        "DELETE FROM academic.tst_role_probe",
        "TRUNCATE academic.tst_role_probe",
        "CREATE TABLE academic.tst_forbidden_student (id INTEGER)",
        "CREATE SCHEMA tst_forbidden_student",
        "DROP TABLE academic.tst_role_probe",
    ],
)
def test_student_cannot_write_or_create_in_academic(
    student_settings: DatabaseSettings, academic_probe: None, statement: str
) -> None:
    connection = connect(student_settings)
    try:
        with connection.cursor() as cursor:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cursor.execute(statement)
    finally:
        connection.rollback()
        connection.close()


def test_student_can_create_and_use_tables_in_sandbox(
    student_settings: DatabaseSettings,
) -> None:
    table = f"tst_sandbox_{uuid.uuid4().hex[:8]}"
    identifier = sql.Identifier(table)
    qualified = sql.SQL("sandbox.{}").format(identifier)

    try:
        with connect(student_settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SHOW search_path")
                path_row = cursor.fetchone()
                assert path_row is not None
                assert path_row[0].split(",")[0].strip() == "sandbox"

                # CREATE TABLE sem schema deve cair em sandbox (primeiro item do search_path).
                cursor.execute(
                    sql.SQL("CREATE TABLE {} (id INTEGER PRIMARY KEY, note TEXT)").format(
                        identifier
                    )
                )
                cursor.execute(
                    "SELECT schemaname FROM pg_tables WHERE tablename = %s",
                    (table,),
                )
                assert cursor.fetchone() == ("sandbox",)

                cursor.execute(
                    sql.SQL("INSERT INTO {} (id, note) VALUES (%s, %s)").format(qualified),
                    (1, "inicial"),
                )
                cursor.execute(
                    sql.SQL("UPDATE {} SET note = %s WHERE id = %s").format(qualified),
                    ("atualizado", 1),
                )
                cursor.execute(sql.SQL("SELECT id, note FROM {}").format(qualified))
                assert cursor.fetchall() == [(1, "atualizado")]
    finally:
        with connect(student_settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(qualified))


def test_student_cannot_create_database(student_settings: DatabaseSettings) -> None:
    database_name = f"tst_student_db_{uuid.uuid4().hex[:8]}"
    connection = connect(student_settings)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
    finally:
        connection.close()


def test_role_attributes_are_least_privilege(
    admin_settings: DatabaseSettings, student_settings: DatabaseSettings
) -> None:
    for settings, expected_createdb in ((admin_settings, True), (student_settings, False)):
        with connect(settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole "
                    "FROM pg_roles WHERE rolname = current_user"
                )
                row = cursor.fetchone()
        assert row == (False, expected_createdb, False)


def test_admin_can_read_and_write_academic(
    admin_settings: DatabaseSettings, academic_probe: None
) -> None:
    connection = connect(admin_settings)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO academic.tst_role_probe (id, note) VALUES (%s, %s)",
                (77, "admin"),
            )
            cursor.execute(
                "UPDATE academic.tst_role_probe SET note = %s WHERE id = %s",
                ("admin-atualizado", 77),
            )
            cursor.execute("SELECT note FROM academic.tst_role_probe WHERE id = %s", (77,))
            assert cursor.fetchone() == ("admin-atualizado",)
            cursor.execute("DELETE FROM academic.tst_role_probe WHERE id = %s", (77,))
            cursor.execute("SELECT COUNT(*) FROM academic.tst_role_probe WHERE id = %s", (77,))
            assert cursor.fetchone() == (0,)
    finally:
        connection.rollback()
        connection.close()


def test_admin_can_create_and_drop_database(admin_settings: DatabaseSettings) -> None:
    database_name = f"tst_admin_db_{uuid.uuid4().hex[:8]}"
    identifier = sql.Identifier(database_name)
    connection = connect(admin_settings)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database_name,))
            assert cursor.fetchone() == (1,)
            cursor.execute(sql.SQL("DROP DATABASE {}").format(identifier))
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database_name,))
            assert cursor.fetchone() is None
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (database_name,),
            )
            cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(identifier))
        connection.close()
