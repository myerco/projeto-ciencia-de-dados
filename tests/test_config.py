"""Testes da configuração obtida de variáveis de ambiente."""

from __future__ import annotations

from pathlib import Path

import pytest

from datalab.config import DatabaseSettings, get_data_dir, get_raw_data_file
from datalab.errors import ConfigurationError

VALID_ENV = {
    "DATALAB_DB_HOST": "localhost",
    "DATALAB_DB_PORT": "5433",
    "DATALAB_DB_NAME": "datalab",
    "DATALAB_DB_USER": "datalab",
    "DATALAB_DB_PASSWORD": "senha-ficticia-de-teste",
}


def test_from_env_reads_all_fields() -> None:
    settings = DatabaseSettings.from_env(VALID_ENV)

    assert settings.host == "localhost"
    assert settings.port == 5433
    assert settings.dbname == "datalab"
    assert settings.user == "datalab"
    assert settings.password == "senha-ficticia-de-teste"
    assert settings.connection_kwargs() == {
        "host": "localhost",
        "port": 5433,
        "dbname": "datalab",
        "user": "datalab",
        "password": "senha-ficticia-de-teste",
        "connect_timeout": 5,
        "application_name": "datalab",
    }


def test_from_env_strips_surrounding_spaces_from_identifiers() -> None:
    env = dict(VALID_ENV, DATALAB_DB_HOST="  students-db ", DATALAB_DB_PORT=" 5432 ")
    settings = DatabaseSettings.from_env(env)

    assert settings.host == "students-db"
    assert settings.port == 5432


def test_from_env_reports_all_missing_variables() -> None:
    with pytest.raises(ConfigurationError) as exc_info:
        DatabaseSettings.from_env({})

    message = str(exc_info.value)
    for name in VALID_ENV:
        assert name in message


@pytest.mark.parametrize("port", ["abc", "0", "70000", "5432.5"])
def test_from_env_rejects_invalid_port(port: str) -> None:
    env = dict(VALID_ENV, DATALAB_DB_PORT=port)

    with pytest.raises(ConfigurationError):
        DatabaseSettings.from_env(env)


def test_repr_does_not_expose_password() -> None:
    settings = DatabaseSettings.from_env(VALID_ENV)

    assert "senha-ficticia-de-teste" not in repr(settings)
    assert "senha-ficticia-de-teste" not in str(settings)


def test_get_data_dir_uses_environment_or_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATALAB_DATA_DIR", raising=False)
    assert get_data_dir() == Path(__file__).resolve().parents[1] / "data"

    assert get_data_dir({"DATALAB_DATA_DIR": "/dados"}) == Path("/dados")
    assert get_raw_data_file({"DATALAB_DATA_DIR": "/dados"}) == Path(
        "/dados/raw/student_performance.csv"
    )
