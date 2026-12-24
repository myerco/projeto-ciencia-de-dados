"""Testes estáticos da integração do pgAdmin e dos papéis no Docker Compose."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_PATH = PROJECT_ROOT / "compose.yaml"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"
GITIGNORE_PATH = PROJECT_ROOT / ".gitignore"


def _service_block(compose: str, name: str) -> str:
    pattern = rf"^  {re.escape(name)}:\n(.*?)(?=^  \S|\Z)"
    match = re.search(pattern, compose, flags=re.MULTILINE | re.DOTALL)
    assert match is not None, f"Serviço '{name}' não encontrado no compose.yaml"
    return match.group(1)


def test_compose_has_pgadmin_with_pinned_image_loopback_and_volume() -> None:
    compose = COMPOSE_PATH.read_text(encoding="utf-8")
    block = _service_block(compose, "pgadmin")

    assert "image: dpage/pgadmin4:9.20" in block
    assert '"127.0.0.1:${PGADMIN_PORT:-5050}:80"' in block
    assert "pgadmin-data:/var/lib/pgadmin" in block
    assert "PGADMIN_DISABLE_POSTFIX" in block
    assert "PGADMIN_CONFIG_SERVER_MODE" in block
    assert "PGADMIN_CONFIG_ENHANCED_COOKIE_PROTECTION" in block
    assert "PGADMIN_REPLACE_SERVERS_ON_STARTUP" in block
    assert "PGPASS_FILE: /pgadmin4/pgpass" in block
    assert "./config/pgadmin/servers.json:/pgadmin4/servers.json:ro" in block
    assert "./config/pgadmin/pgpass:/pgadmin4/pgpass:ro" in block
    assert "0.0.0.0" not in block
    assert "pgadmin-data:" in compose


def test_compose_has_one_shot_role_and_pgadmin_user_provisioning() -> None:
    compose = COMPOSE_PATH.read_text(encoding="utf-8")

    roles = _service_block(compose, "students-db-roles")
    assert "provision_db_roles.py" in roles
    assert 'restart: "no"' in roles
    assert "students-db:" in roles
    assert "service_healthy" in roles
    for variable in (
        "DATALAB_ADMIN_DB_USER",
        "DATALAB_ADMIN_DB_PASSWORD",
        "DATALAB_STUDENT_DB_USER",
        "DATALAB_STUDENT_DB_PASSWORD",
    ):
        assert variable in roles

    users = _service_block(compose, "pgadmin-users")
    assert "provision_pgadmin_user.py" in users
    assert 'restart: "no"' in users
    assert "pgadmin:" in users
    assert "service_healthy" in users
    assert "PGADMIN_DEFAULT_EMAIL" in users
    assert "PGADMIN_DEFAULT_PASSWORD" in users
    assert "PGADMIN_STUDENT_EMAIL" in users
    assert "PGADMIN_STUDENT_PASSWORD" in users
    assert "DATALAB_ADMIN_DB_USER" in users
    assert "DATALAB_STUDENT_DB_USER" in users
    assert "pgadmin-data:/var/lib/pgadmin" in users


def test_jupyter_connects_as_student_and_waits_for_roles() -> None:
    compose = COMPOSE_PATH.read_text(encoding="utf-8")
    jupyter = _service_block(compose, "jupyter")

    assert "DATALAB_DB_USER: ${DATALAB_STUDENT_DB_USER:-datalab_student}" in jupyter
    assert (
        "DATALAB_DB_PASSWORD: ${DATALAB_STUDENT_DB_PASSWORD:?Defina DATALAB_STUDENT_DB_PASSWORD no .env}"
        in jupyter
    )
    assert "students-db-roles:" in jupyter
    assert "service_completed_successfully" in jupyter
    assert "DATALAB_DB_USER: ${DATALAB_DB_USER}" not in jupyter


def test_env_example_documents_new_roles_and_pgadmin() -> None:
    env_example = ENV_EXAMPLE_PATH.read_text(encoding="utf-8")

    for key in (
        "DATALAB_ADMIN_DB_USER=datalab_admin",
        "DATALAB_STUDENT_DB_USER=datalab_student",
        "PGADMIN_PORT=5050",
        "PGADMIN_DEFAULT_EMAIL=professor@datalab.edu.br",
        "PGADMIN_STUDENT_EMAIL=aluno@datalab.edu.br",
    ):
        assert key in env_example
    for secret in (
        "DATALAB_ADMIN_DB_PASSWORD",
        "DATALAB_STUDENT_DB_PASSWORD",
        "PGADMIN_DEFAULT_PASSWORD",
        "PGADMIN_STUDENT_PASSWORD",
    ):
        assert f"{secret}=troque-" in env_example


def test_gitignore_ignores_generated_pgadmin_config() -> None:
    gitignore = GITIGNORE_PATH.read_text(encoding="utf-8")

    assert "config/pgadmin/" in gitignore
    assert ".env" in gitignore
