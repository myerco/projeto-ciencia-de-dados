"""Conexão com o PostgreSQL de dados dos alunos.

O banco de metadados do Airflow nunca é acessado por este módulo: são
containers, volumes e credenciais diferentes.
"""

from __future__ import annotations

import psycopg

from datalab.config import DatabaseSettings


def connect(settings: DatabaseSettings | None = None) -> psycopg.Connection:
    """Abre uma conexão com o banco dos alunos.

    A conexão é criada com parâmetros separados (host, porta, banco, usuário e
    senha), sem montar strings de conexão com dados sensíveis.
    """
    resolved = settings or DatabaseSettings.from_env()
    return psycopg.connect(**resolved.connection_kwargs())
