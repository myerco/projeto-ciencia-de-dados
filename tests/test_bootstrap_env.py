"""Testes do script de bootstrap do arquivo .env."""

from __future__ import annotations

import base64
import shutil
from pathlib import Path

import pytest

from scripts.bootstrap_env import (
    ENV_FILE,
    ENV_TEMPLATE,
    SECRET_KEYS,
    bootstrap,
    generate_secrets,
    render_env,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _parse_env(content: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


def _prepare_target(tmp_path: Path) -> Path:
    shutil.copy(PROJECT_ROOT / ENV_TEMPLATE, tmp_path / ENV_TEMPLATE)
    return tmp_path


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


def test_bootstrap_does_not_overwrite_existing_env_without_force(tmp_path: Path) -> None:
    target = _prepare_target(tmp_path)
    env_path = bootstrap(target)
    first_content = env_path.read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        bootstrap(target)

    assert env_path.read_text(encoding="utf-8") == first_content

    bootstrap(target, force=True)
    second_values = _parse_env(env_path.read_text(encoding="utf-8"))
    first_values = _parse_env(first_content)
    assert second_values["AIRFLOW_DB_PASSWORD"] != first_values["AIRFLOW_DB_PASSWORD"]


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
