"""Configuração do DataLab obtida exclusivamente de variáveis de ambiente.

Nenhuma senha ou segredo é armazenado no código. O arquivo ``.env`` (gerado por
``scripts/bootstrap_env.py``) fornece os valores para o Docker Compose; dentro
dos containers, o próprio Compose injeta as variáveis necessárias.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from datalab.errors import ConfigurationError

# Raiz do repositório quando o código é executado a partir de ./src.
# Nos containers, DATALAB_DATA_DIR é definido explicitamente pelo Compose.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_RELATIVE_PATH = Path("raw") / "student_performance.csv"

REQUIRED_DB_ENV_VARS = (
    "DATALAB_DB_HOST",
    "DATALAB_DB_PORT",
    "DATALAB_DB_NAME",
    "DATALAB_DB_USER",
    "DATALAB_DB_PASSWORD",
)


@dataclass(frozen=True)
class DatabaseSettings:
    """Parâmetros de conexão com o PostgreSQL de dados dos alunos."""

    host: str
    port: int
    dbname: str
    user: str
    password: str = field(repr=False)
    connect_timeout: int = 5

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DatabaseSettings:
        """Lê as variáveis ``DATALAB_DB_*`` e valida os campos obrigatórios.

        Args:
            env: Mapa opcional de variáveis (útil em testes). Quando omitido,
                utiliza ``os.environ``.

        Raises:
            ConfigurationError: Se alguma variável obrigatória estiver ausente
                ou se a porta não for um inteiro válido.
        """
        values = os.environ if env is None else env
        missing = [name for name in REQUIRED_DB_ENV_VARS if not str(values.get(name, "")).strip()]
        if missing:
            raise ConfigurationError(
                "Variáveis de ambiente obrigatórias não definidas: " + ", ".join(missing)
            )

        raw_port = str(values["DATALAB_DB_PORT"]).strip()
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ConfigurationError("DATALAB_DB_PORT deve ser um número inteiro.") from exc
        if not 1 <= port <= 65535:
            raise ConfigurationError("DATALAB_DB_PORT deve estar entre 1 e 65535.")

        return cls(
            host=str(values["DATALAB_DB_HOST"]).strip(),
            port=port,
            dbname=str(values["DATALAB_DB_NAME"]).strip(),
            user=str(values["DATALAB_DB_USER"]).strip(),
            password=str(values["DATALAB_DB_PASSWORD"]),
        )

    def connection_kwargs(self) -> dict[str, object]:
        """Retorna os argumentos aceitos por ``psycopg.connect`` (sem DSN)."""
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.dbname,
            "user": self.user,
            "password": self.password,
            "connect_timeout": self.connect_timeout,
            "application_name": "datalab",
        }


def get_data_dir(env: Mapping[str, str] | None = None) -> Path:
    """Diretório base dos dados (``DATALAB_DATA_DIR`` ou ``<projeto>/data``)."""
    values = os.environ if env is None else env
    configured = str(values.get("DATALAB_DATA_DIR", "")).strip()
    if configured:
        return Path(configured).expanduser()
    return DEFAULT_DATA_DIR


def get_raw_data_file(env: Mapping[str, str] | None = None) -> Path:
    """Caminho do arquivo CSV fictício de entrada do pipeline ETL."""
    return get_data_dir(env) / RAW_DATA_RELATIVE_PATH
