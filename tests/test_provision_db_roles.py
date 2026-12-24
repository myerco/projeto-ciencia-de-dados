"""Testes unitários do provisionamento de papéis do PostgreSQL dos alunos."""

from __future__ import annotations

from typing import Any

import pytest

from scripts.provision_db_roles import (
    ProvisioningError,
    RoleProvisioning,
    provision_roles,
)

VALID_ENV = {
    "DATALAB_DB_HOST": "localhost",
    "DATALAB_DB_PORT": "5433",
    "DATALAB_DB_NAME": "datalab",
    "DATALAB_DB_USER": "datalab",
    "DATALAB_DB_PASSWORD": "senha-servico-ficticia",
    "DATALAB_ADMIN_DB_USER": "datalab_admin",
    "DATALAB_ADMIN_DB_PASSWORD": "senha-admin-ficticia",
    "DATALAB_STUDENT_DB_USER": "datalab_student",
    "DATALAB_STUDENT_DB_PASSWORD": "senha-aluno-ficticia",
}


def test_from_env_reads_roles_and_hides_passwords() -> None:
    config = RoleProvisioning.from_env(VALID_ENV)

    assert config.host == "localhost"
    assert config.port == 5433
    assert config.dbname == "datalab"
    assert config.owner_user == "datalab"
    assert config.admin_user == "datalab_admin"
    assert config.student_user == "datalab_student"
    assert config.connection_kwargs()["user"] == "datalab"
    assert config.connection_kwargs()["password"] == "senha-servico-ficticia"
    assert "senha-servico-ficticia" not in repr(config)
    assert "senha-admin-ficticia" not in repr(config)
    assert "senha-aluno-ficticia" not in repr(config)


def test_from_env_reports_missing_variables() -> None:
    with pytest.raises(ProvisioningError) as exc_info:
        RoleProvisioning.from_env({"DATALAB_DB_HOST": "localhost"})

    message = str(exc_info.value)
    assert "DATALAB_DB_PASSWORD" in message
    assert "DATALAB_ADMIN_DB_PASSWORD" in message
    assert "DATALAB_STUDENT_DB_PASSWORD" in message


@pytest.mark.parametrize("port", ["abc", "0", "70000"])
def test_from_env_rejects_invalid_port(port: str) -> None:
    with pytest.raises(ProvisioningError, match="DATALAB_DB_PORT"):
        RoleProvisioning.from_env(dict(VALID_ENV, DATALAB_DB_PORT=port))


@pytest.mark.parametrize(
    "overrides",
    [
        {"DATALAB_ADMIN_DB_USER": "datalab"},
        {"DATALAB_STUDENT_DB_USER": "datalab"},
        {"DATALAB_STUDENT_DB_USER": "datalab_admin"},
    ],
)
def test_from_env_rejects_conflicting_role_names(overrides: dict[str, str]) -> None:
    with pytest.raises(ProvisioningError, match="distintos"):
        RoleProvisioning.from_env(dict(VALID_ENV, **overrides))


class _FakeCursor:
    def __init__(self, log: list[Any], *, existing_role: bool = False) -> None:
        self.log = log
        self.existing_role = existing_role

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def execute(self, query: Any, params: Any = None) -> None:
        text = query.as_string(None) if hasattr(query, "as_string") else str(query)
        self.log.append(("execute", text, params))

    def fetchone(self) -> tuple[int] | None:
        return (1,) if self.existing_role else None


class _FakeConnection:
    def __init__(self, log: list[Any], *, existing_role: bool = False) -> None:
        self.log = log
        self.existing_role = existing_role

    def __enter__(self) -> _FakeConnection:
        self.log.append(("enter",))
        return self

    def __exit__(self, *exc_info: object) -> bool:
        self.log.append(("exit",))
        return False

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.log, existing_role=self.existing_role)


def _run_with_fake_connection(*, existing_role: bool = False) -> tuple[list[Any], dict[str, Any]]:
    log: list[Any] = []
    received: dict[str, Any] = {}

    def fake_connect(**kwargs: Any) -> _FakeConnection:
        received.update(kwargs)
        return _FakeConnection(log, existing_role=existing_role)

    provision_roles(RoleProvisioning.from_env(VALID_ENV), connect_fn=fake_connect)
    return log, received


def test_provision_roles_creates_roles_schemas_and_grants() -> None:
    log, received = _run_with_fake_connection()

    assert received["user"] == "datalab"
    assert received["password"] == "senha-servico-ficticia"
    assert received["dbname"] == "datalab"
    assert log[0] == ("enter",)
    assert log[-1] == ("exit",)

    statements = [item[1] for item in log if item[0] == "execute"]
    joined = "\n".join(statements)

    assert "CREATE ROLE \"datalab_admin\" WITH LOGIN PASSWORD 'senha-admin-ficticia'" in joined
    assert "CREATE ROLE \"datalab_student\" WITH LOGIN PASSWORD 'senha-aluno-ficticia'" in joined
    assert 'ALTER ROLE "datalab_admin" WITH LOGIN CREATEDB' in joined
    assert 'ALTER ROLE "datalab_student" WITH LOGIN NOCREATEDB' in joined
    assert 'CREATE SCHEMA IF NOT EXISTS sandbox AUTHORIZATION "datalab_student"' in joined
    assert 'GRANT SELECT ON ALL TABLES IN SCHEMA academic TO "datalab_student"' in joined
    assert 'REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA academic FROM "datalab_student"' in joined
    assert 'GRANT USAGE, CREATE ON SCHEMA sandbox TO "datalab_student"' in joined
    assert 'ALTER ROLE "datalab_student" IN DATABASE "datalab" SET search_path' in joined
    # O aluno nunca recebe privilégios de escrita em academic.
    student_write = [
        statement
        for statement in statements
        if 'ON ALL TABLES IN SCHEMA academic TO "datalab_student"' in statement
        and "GRANT SELECT ON" not in statement
    ]
    assert student_write == []


def test_provision_roles_updates_existing_roles_instead_of_creating() -> None:
    log, _ = _run_with_fake_connection(existing_role=True)
    statements = [item[1] for item in log if item[0] == "execute"]

    assert not any(statement.startswith("CREATE ROLE") for statement in statements)
    assert any(
        statement.startswith('ALTER ROLE "datalab_admin" WITH LOGIN PASSWORD')
        for statement in statements
    )
