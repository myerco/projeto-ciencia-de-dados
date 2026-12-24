"""Testes unitários da sincronização das contas do pgAdmin."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from scripts.provision_pgadmin_user import (
    ProvisioningError,
    build_student_servers_payload,
    build_users_payload,
    filter_pgpass,
    provision_pgadmin_users,
)

VALID_ENV = {
    "PGADMIN_DEFAULT_EMAIL": "professor@datalab.edu.br",
    "PGADMIN_DEFAULT_PASSWORD": "senha-professor-pgadmin-ficticia",
    "PGADMIN_STUDENT_EMAIL": "aluno@datalab.edu.br",
    "PGADMIN_STUDENT_PASSWORD": "senha-aluno-pgadmin-ficticia",
    "DATALAB_ADMIN_DB_USER": "datalab_admin",
    "DATALAB_STUDENT_DB_USER": "datalab_student",
    "DATALAB_DB_NAME": "datalab",
}

PGPASS_CONTENT = (
    "students-db:5432:datalab:datalab_admin:senha-admin-banco-ficticia\n"
    "students-db:5432:datalab:datalab_student:senha-aluno-banco-ficticia\n"
)


def _create_pgadmin_db(path: Path, emails: tuple[str, ...]) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            "CREATE TABLE user (id INTEGER PRIMARY KEY, email TEXT, locked INTEGER, login_attempts INTEGER)"
        )
        for index, email in enumerate(emails, start=1):
            connection.execute(
                "INSERT INTO user (id, email, locked, login_attempts) VALUES (?, ?, 1, ?)",
                (index, email, index + 1),
            )
        connection.commit()


def test_build_users_payload_creates_admin_and_student() -> None:
    payload = build_users_payload(
        "professor@datalab.edu.br",
        "senha-professor-ficticia",
        "aluno@datalab.edu.br",
        "senha-aluno-ficticia",
    )
    users = payload["users"]

    assert [user["role"] for user in users] == ["Administrator", "User"]
    assert [user["email"] for user in users] == [
        "professor@datalab.edu.br",
        "aluno@datalab.edu.br",
    ]
    assert all(user["active"] is True for user in users)
    assert all(user["auth_source"] == "internal" for user in users)


def test_build_users_payload_rejects_short_password() -> None:
    with pytest.raises(ProvisioningError, match="6 caracteres"):
        build_users_payload(
            "professor@datalab.edu.br",
            "senha-ficticia",
            "aluno@datalab.edu.br",
            "12345",
        )


def test_build_student_servers_payload_has_only_student_connection() -> None:
    payload = build_student_servers_payload("datalab_student", "datalab")
    servers = payload["Servers"]

    assert len(servers) == 1
    server = servers["1"]
    assert server["Name"] == "DataLab — Aluno"
    assert server["Username"] == "datalab_student"
    assert server["Host"] == "students-db"
    assert server["Port"] == 5432
    assert server["MaintenanceDB"] == "datalab"
    assert "datalab_admin" not in json.dumps(payload)


def test_filter_pgpass_keeps_only_requested_credentials() -> None:
    filtered = filter_pgpass(PGPASS_CONTENT, "datalab_student")

    assert filtered == "students-db:5432:datalab:datalab_student:senha-aluno-banco-ficticia\n"
    assert "senha-admin-banco-ficticia" not in filtered


def test_filter_pgpass_handles_escaped_colons_and_returns_empty_when_missing() -> None:
    content = "students-db:5432:datalab:datalab_student:senha\\:com\\:dois-pontos\n"

    assert filter_pgpass(content, "datalab_student") == content
    assert filter_pgpass(PGPASS_CONTENT, "inexistente") == ""


def test_provision_pgadmin_users_syncs_passwords_unlocks_and_writes_pgpass(tmp_path: Path) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(PGPASS_CONTENT, encoding="utf-8")
    storage = tmp_path / "storage"
    db_path = tmp_path / "pgadmin4.db"
    emails = ("professor@datalab.edu.br", "aluno@datalab.edu.br")
    _create_pgadmin_db(db_path, emails)

    calls: list[list[str]] = []
    captured: dict[str, object] = {}

    def runner(args: list[str]) -> None:
        calls.append(args)
        if args[0] == "load-users":
            captured["users"] = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        elif args[0] == "load-servers":
            captured["servers"] = json.loads(Path(args[1]).read_text(encoding="utf-8"))

    paths = provision_pgadmin_users(
        VALID_ENV,
        storage_dir=str(storage),
        pgpass_source=str(pgpass),
        db_path=str(db_path),
        runner=runner,
    )

    assert [call[0] for call in calls] == [
        "load-users",
        "update-user",
        "update-user",
        "load-servers",
    ]
    assert captured["users"] == build_users_payload(
        "professor@datalab.edu.br",
        "senha-professor-pgadmin-ficticia",
        "aluno@datalab.edu.br",
        "senha-aluno-pgadmin-ficticia",
    )

    assert calls[1] == [
        "update-user",
        "professor@datalab.edu.br",
        "--password",
        "senha-professor-pgadmin-ficticia",
        "--active",
        "--admin",
    ]
    assert calls[2] == [
        "update-user",
        "aluno@datalab.edu.br",
        "--password",
        "senha-aluno-pgadmin-ficticia",
        "--active",
    ]
    assert calls[3][0] == "load-servers"
    assert calls[3][calls[3].index("--user") + 1] == "aluno@datalab.edu.br"
    assert "--replace" in calls[3]
    assert captured["servers"] == build_student_servers_payload("datalab_student", "datalab")

    assert paths["admin_pgpass"] == storage / "professor_datalab.edu.br" / ".pgpass"
    assert paths["student_pgpass"] == storage / "aluno_datalab.edu.br" / ".pgpass"
    assert paths["admin_pgpass"].read_text(encoding="utf-8") == (
        "students-db:5432:datalab:datalab_admin:senha-admin-banco-ficticia\n"
    )
    assert paths["student_pgpass"].read_text(encoding="utf-8") == (
        "students-db:5432:datalab:datalab_student:senha-aluno-banco-ficticia\n"
    )

    with closing(sqlite3.connect(db_path)) as connection:
        rows = connection.execute(
            "SELECT email, locked, login_attempts FROM user ORDER BY id"
        ).fetchall()
    assert rows == [
        ("professor@datalab.edu.br", 0, 0),
        ("aluno@datalab.edu.br", 0, 0),
    ]


def test_provision_pgadmin_users_requires_env_variables(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="PGADMIN_DEFAULT_EMAIL"):
        provision_pgadmin_users({}, storage_dir=str(tmp_path), runner=lambda args: None)


def test_provision_pgadmin_users_fails_if_credential_is_missing_from_pgpass(
    tmp_path: Path,
) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(
        "students-db:5432:datalab:datalab_admin:senha-admin-banco-ficticia\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "pgadmin4.db"
    _create_pgadmin_db(db_path, ("professor@datalab.edu.br", "aluno@datalab.edu.br"))

    with pytest.raises(ProvisioningError, match="Nenhuma credencial"):
        provision_pgadmin_users(
            VALID_ENV,
            storage_dir=str(tmp_path / "storage"),
            pgpass_source=str(pgpass),
            db_path=str(db_path),
            runner=lambda args: None,
        )


def test_provision_pgadmin_users_requires_internal_database(tmp_path: Path) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(PGPASS_CONTENT, encoding="utf-8")

    with pytest.raises(ProvisioningError, match="Banco interno do pgAdmin"):
        provision_pgadmin_users(
            VALID_ENV,
            storage_dir=str(tmp_path / "storage"),
            pgpass_source=str(pgpass),
            db_path=str(tmp_path / "nao_existe.db"),
            runner=lambda args: None,
        )


def test_provision_pgadmin_users_requires_both_accounts_in_database(tmp_path: Path) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(PGPASS_CONTENT, encoding="utf-8")
    db_path = tmp_path / "pgadmin4.db"
    _create_pgadmin_db(db_path, ("professor@datalab.edu.br",))

    with pytest.raises(ProvisioningError, match="aluno@datalab.edu.br"):
        provision_pgadmin_users(
            VALID_ENV,
            storage_dir=str(tmp_path / "storage"),
            pgpass_source=str(pgpass),
            db_path=str(db_path),
            runner=lambda args: None,
        )
