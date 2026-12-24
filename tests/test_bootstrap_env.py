"""Testes do script de bootstrap do arquivo .env."""

from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path

import pytest

from scripts.bootstrap_env import (
    ENV_FILE,
    ENV_TEMPLATE,
    PGADMIN_CONFIG_DIR,
    SECRET_KEYS,
    bootstrap,
    build_pgadmin_servers,
    build_pgpass,
    generate_secrets,
    parse_env,
    render_env,
    upgrade,
    write_pgadmin_config,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _parse_env(content: str) -> dict[str, str]:
    return parse_env(content)


def _prepare_target(tmp_path: Path) -> Path:
    shutil.copy(PROJECT_ROOT / ENV_TEMPLATE, tmp_path / ENV_TEMPLATE)
    return tmp_path


def _pgadmin_dir(target: Path) -> Path:
    return target / PGADMIN_CONFIG_DIR


def test_bootstrap_creates_env_with_random_secrets(tmp_path: Path) -> None:
    target = _prepare_target(tmp_path)

    env_path = bootstrap(target)

    assert env_path == target / ENV_FILE
    content = env_path.read_text(encoding="utf-8")
    values = _parse_env(content)

    # Comentários e configurações não secretas são preservados.
    assert "# DataLab — modelo de configuração de ambiente" in content
    assert values["AIRFLOW_UID"] == "50000"
    assert values["DATALAB_DB_HOST"] == "localhost"
    assert values["DATALAB_DB_PORT"] == "5433"

    # Todos os segredos foram substituídos por valores não vazios e únicos.
    secrets = [values[key] for key in SECRET_KEYS]
    assert all(secrets)
    assert len(set(secrets)) == len(secrets)
    assert all("troque" not in value for value in secrets)

    # A chave Fernet precisa ter exatamente 32 bytes em base64 URL-safe.
    fernet_key = base64.urlsafe_b64decode(values["AIRFLOW_FERNET_KEY"])
    assert len(fernet_key) == 32

    # Diretórios de trabalho são criados.
    for relative_dir in ("logs", "config/airflow", "plugins", "data/processed"):
        assert (target / relative_dir).is_dir()

    # Configuração local do pgAdmin: servidores sem senha + pgpass com as duas credenciais.
    pgadmin_dir = _pgadmin_dir(target)
    servers_text = (pgadmin_dir / "servers.json").read_text(encoding="utf-8")
    servers = json.loads(servers_text)["Servers"]
    assert [servers["1"]["Name"], servers["2"]["Name"]] == ["DataLab — Admin", "DataLab — Aluno"]
    assert servers["1"]["Username"] == "datalab_admin"
    assert servers["2"]["Username"] == "datalab_student"
    assert servers["1"]["Host"] == "students-db"
    assert servers["1"]["MaintenanceDB"] == "datalab"
    assert values["DATALAB_ADMIN_DB_PASSWORD"] not in servers_text
    assert values["DATALAB_STUDENT_DB_PASSWORD"] not in servers_text

    pgpass_lines = (pgadmin_dir / "pgpass").read_text(encoding="utf-8").splitlines()
    assert pgpass_lines == [
        f"students-db:5432:datalab:datalab_admin:{values['DATALAB_ADMIN_DB_PASSWORD']}",
        f"students-db:5432:datalab:datalab_student:{values['DATALAB_STUDENT_DB_PASSWORD']}",
    ]


def test_bootstrap_does_not_overwrite_existing_env_without_force(tmp_path: Path) -> None:
    target = _prepare_target(tmp_path)
    env_path = bootstrap(target)
    first_content = env_path.read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        bootstrap(target)

    assert env_path.read_text(encoding="utf-8") == first_content

    bootstrap(target, force=True)
    second_content = env_path.read_text(encoding="utf-8")
    second_values = _parse_env(second_content)
    first_values = _parse_env(first_content)
    assert second_values["AIRFLOW_DB_PASSWORD"] != first_values["AIRFLOW_DB_PASSWORD"]
    assert second_values["PGADMIN_DEFAULT_PASSWORD"] != first_values["PGADMIN_DEFAULT_PASSWORD"]
    assert second_values["PGADMIN_STUDENT_PASSWORD"] != first_values["PGADMIN_STUDENT_PASSWORD"]

    new_pgpass = (_pgadmin_dir(target) / "pgpass").read_text(encoding="utf-8")
    assert second_values["DATALAB_ADMIN_DB_PASSWORD"] in new_pgpass
    assert first_values["DATALAB_ADMIN_DB_PASSWORD"] not in new_pgpass


def test_bootstrap_requires_template(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        bootstrap(tmp_path)


def test_generate_secrets_returns_fresh_values() -> None:
    first = generate_secrets()
    second = generate_secrets()

    assert set(first) == set(SECRET_KEYS)
    assert all(first[key] != second[key] for key in SECRET_KEYS)


def test_render_env_only_replaces_requested_keys() -> None:
    template = "# comentário\nA=1\nB=2\n"

    rendered = render_env(template, {"B": "novo"})

    assert rendered == "# comentário\nA=1\nB=novo\n"


def test_build_pgadmin_servers_has_no_password_fields() -> None:
    payload = build_pgadmin_servers("adm", "aluno", "datalab")
    servers = payload["Servers"]

    assert set(servers) == {"1", "2"}
    assert servers["1"]["Username"] == "adm"
    assert servers["2"]["Username"] == "aluno"
    for server in servers.values():
        assert "Password" not in server
        assert server["Group"] == "DataLab"
        assert server["Port"] == 5432
        assert server["SSLMode"] == "prefer"


def test_build_pgpass_escapes_special_characters() -> None:
    content = build_pgpass("adm", "a:b\\c", "aluno", "senha", "datalab")

    assert content.splitlines() == [
        "students-db:5432:datalab:adm:a\\:b\\\\c",
        "students-db:5432:datalab:aluno:senha",
    ]


def test_write_pgadmin_config_requires_all_values(tmp_path: Path) -> None:
    values = {
        "DATALAB_DB_NAME": "datalab",
        "DATALAB_ADMIN_DB_USER": "datalab_admin",
        "DATALAB_ADMIN_DB_PASSWORD": "a",
        "DATALAB_STUDENT_DB_USER": "datalab_student",
    }

    with pytest.raises(ValueError, match="DATALAB_STUDENT_DB_PASSWORD"):
        write_pgadmin_config(tmp_path, values)


def test_upgrade_adds_missing_variables_and_preserves_existing_secrets(tmp_path: Path) -> None:
    target = _prepare_target(tmp_path)
    template = (PROJECT_ROOT / ENV_TEMPLATE).read_text(encoding="utf-8")
    new_keys = (
        "DATALAB_ADMIN_DB_",
        "DATALAB_STUDENT_DB_",
        "PGADMIN_",
        "PORTAL_PORT=",
    )
    old_lines = [line for line in template.splitlines() if not line.startswith(new_keys)]
    old_env = "\n".join(old_lines) + "\n"
    old_env = old_env.replace(
        "DATALAB_DB_PASSWORD=troque-esta-senha-do-banco-dos-alunos",
        "DATALAB_DB_PASSWORD=senha-antiga-preservada",
    )
    env_path = target / ENV_FILE
    env_path.write_text(old_env, encoding="utf-8")

    upgrade(target)

    values = parse_env(env_path.read_text(encoding="utf-8"))
    assert values["DATALAB_DB_PASSWORD"] == "senha-antiga-preservada"
    assert values["AIRFLOW_DB_PASSWORD"] == "troque-esta-senha-do-banco-do-airflow"
    assert values["PORTAL_PORT"] == "8000"
    assert values["DATALAB_ADMIN_DB_USER"] == "datalab_admin"
    assert values["DATALAB_STUDENT_DB_USER"] == "datalab_student"
    for key in (
        "DATALAB_ADMIN_DB_PASSWORD",
        "DATALAB_STUDENT_DB_PASSWORD",
        "PGADMIN_DEFAULT_PASSWORD",
        "PGADMIN_STUDENT_PASSWORD",
    ):
        assert values[key] and "troque" not in values[key]
    assert (_pgadmin_dir(target) / "servers.json").is_file()
    assert (_pgadmin_dir(target) / "pgpass").is_file()
    assert values["DATALAB_ADMIN_DB_PASSWORD"] in (_pgadmin_dir(target) / "pgpass").read_text(
        encoding="utf-8"
    )
    assert "# --- Variáveis adicionadas por bootstrap_env.py --update ---" in env_path.read_text(
        encoding="utf-8"
    )


def test_upgrade_without_existing_env_behaves_like_bootstrap(tmp_path: Path) -> None:
    target = _prepare_target(tmp_path)

    env_path = upgrade(target)

    assert env_path == target / ENV_FILE
    assert (_pgadmin_dir(target) / "pgpass").is_file()
