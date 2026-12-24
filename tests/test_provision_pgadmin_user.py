"""Testes unitários do provisionamento do usuário aluno no pgAdmin."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.provision_pgadmin_user import (
    ProvisioningError,
    build_student_servers_payload,
    build_users_payload,
    filter_pgpass,
    provision_student_user,
)

VALID_ENV = {
    "PGADMIN_STUDENT_EMAIL": "aluno@datalab.edu.br",
    "PGADMIN_STUDENT_PASSWORD": "senha-aluno-pgadmin-ficticia",
    "DATALAB_STUDENT_DB_USER": "datalab_student",
    "DATALAB_DB_NAME": "datalab",
}

PGPASS_CONTENT = (
    "students-db:5432:datalab:datalab_admin:senha-admin-ficticia\n"
    "students-db:5432:datalab:datalab_student:senha-aluno-ficticia\n"
)


def test_build_users_payload_creates_non_admin_active_user() -> None:
    payload = build_users_payload("aluno@datalab.edu.br", "senha-ficticia")

    assert payload == {
        "users": [
            {
                "username": "aluno@datalab.edu.br",
                "email": "aluno@datalab.edu.br",
                "password": "senha-ficticia",
                "role": "User",
                "active": True,
                "auth_source": "internal",
            }
        ]
    }


def test_build_users_payload_rejects_short_password() -> None:
    with pytest.raises(ProvisioningError, match="6 caracteres"):
        build_users_payload("aluno@datalab.edu.br", "12345")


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


def test_filter_pgpass_keeps_only_student_credentials() -> None:
    filtered = filter_pgpass(PGPASS_CONTENT, "datalab_student")

    assert filtered == "students-db:5432:datalab:datalab_student:senha-aluno-ficticia\n"
    assert "senha-admin-ficticia" not in filtered


def test_filter_pgpass_handles_escaped_colons_and_returns_empty_when_missing() -> None:
    content = "students-db:5432:datalab:datalab_student:senha\\:com\\:dois-pontos\n"

    assert filter_pgpass(content, "datalab_student") == content
    assert filter_pgpass(PGPASS_CONTENT, "inexistente") == ""


def test_provision_student_user_runs_setup_and_writes_minimal_pgpass(tmp_path: Path) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(PGPASS_CONTENT, encoding="utf-8")
    storage = tmp_path / "storage"
    calls: list[list[str]] = []
    captured: dict[str, object] = {}

    def runner(args: list[str]) -> None:
        calls.append(args)
        if args[0] == "load-users":
            captured["users"] = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        elif args[0] == "load-servers":
            captured["servers"] = json.loads(Path(args[1]).read_text(encoding="utf-8"))

    target = provision_student_user(
        VALID_ENV,
        storage_dir=str(storage),
        pgpass_source=str(pgpass),
        runner=runner,
    )

    assert calls[0][0] == "load-users"
    assert captured["users"] == build_users_payload(
        "aluno@datalab.edu.br", "senha-aluno-pgadmin-ficticia"
    )

    assert calls[1][0] == "load-servers"
    assert "--user" in calls[1]
    assert calls[1][calls[1].index("--user") + 1] == "aluno@datalab.edu.br"
    assert "--replace" in calls[1]
    assert captured["servers"] == build_student_servers_payload("datalab_student", "datalab")

    assert target == storage / "aluno_datalab.edu.br" / ".pgpass"
    assert target.read_text(encoding="utf-8") == (
        "students-db:5432:datalab:datalab_student:senha-aluno-ficticia\n"
    )
    assert "senha-admin-ficticia" not in target.read_text(encoding="utf-8")


def test_provision_student_user_requires_missing_variables(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="PGADMIN_STUDENT_EMAIL"):
        provision_student_user({}, storage_dir=str(tmp_path), runner=lambda args: None)


def test_provision_student_user_fails_if_student_credential_is_missing(tmp_path: Path) -> None:
    pgpass = tmp_path / "pgpass"
    pgpass.write_text(
        "students-db:5432:datalab:datalab_admin:senha-admin-ficticia\n",
        encoding="utf-8",
    )

    with pytest.raises(ProvisioningError, match="Nenhuma credencial"):
        provision_student_user(
            VALID_ENV,
            storage_dir=str(tmp_path / "storage"),
            pgpass_source=str(pgpass),
            runner=lambda args: None,
        )
