"""Provisiona papéis, schema sandbox e permissões do PostgreSQL dos alunos.

Execute com as variáveis de ambiente do Compose ou do arquivo ``.env``. O script
é idempotente: pode ser executado novamente a cada inicialização para atualizar
senhas, atributos e grants sem recriar o volume.

Papéis:
    - ``DATALAB_DB_USER`` (conta de serviço): dono do banco/schema ``academic``;
    - ``DATALAB_ADMIN_DB_USER`` (professor): ``CREATEDB`` e leitura/escrita;
    - ``DATALAB_STUDENT_DB_USER`` (aluno): lê ``academic`` e escreve em ``sandbox``.

Uso:
    python scripts/provision_db_roles.py
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import psycopg
from psycopg import sql

logger = logging.getLogger(__name__)

REQUIRED_ENV_VARS = (
    "DATALAB_DB_HOST",
    "DATALAB_DB_PORT",
    "DATALAB_DB_NAME",
    "DATALAB_DB_USER",
    "DATALAB_DB_PASSWORD",
    "DATALAB_ADMIN_DB_USER",
    "DATALAB_ADMIN_DB_PASSWORD",
    "DATALAB_STUDENT_DB_USER",
    "DATALAB_STUDENT_DB_PASSWORD",
)


class ProvisioningError(ValueError):
    """Configuração inválida para o provisionamento de papéis."""


@dataclass(frozen=True)
class RoleProvisioning:
    """Parâmetros de conexão e credenciais dos três papéis do banco dos alunos."""

    host: str
    port: int
    dbname: str
    owner_user: str
    owner_password: str = field(repr=False)
    admin_user: str
    admin_password: str = field(repr=False)
    student_user: str
    student_password: str = field(repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RoleProvisioning:
        values = os.environ if env is None else env
        missing = [name for name in REQUIRED_ENV_VARS if not str(values.get(name, "")).strip()]
        if missing:
            raise ProvisioningError(
                "Variáveis de ambiente obrigatórias não definidas: " + ", ".join(missing)
            )

        raw_port = str(values["DATALAB_DB_PORT"]).strip()
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ProvisioningError("DATALAB_DB_PORT deve ser um número inteiro.") from exc
        if not 1 <= port <= 65535:
            raise ProvisioningError("DATALAB_DB_PORT deve estar entre 1 e 65535.")

        owner_user = str(values["DATALAB_DB_USER"]).strip()
        admin_user = str(values["DATALAB_ADMIN_DB_USER"]).strip()
        student_user = str(values["DATALAB_STUDENT_DB_USER"]).strip()
        if len({owner_user, admin_user, student_user}) != 3:
            raise ProvisioningError(
                "Os papéis de serviço, administrador e aluno devem ter nomes distintos."
            )

        return cls(
            host=str(values["DATALAB_DB_HOST"]).strip(),
            port=port,
            dbname=str(values["DATALAB_DB_NAME"]).strip(),
            owner_user=owner_user,
            owner_password=str(values["DATALAB_DB_PASSWORD"]),
            admin_user=admin_user,
            admin_password=str(values["DATALAB_ADMIN_DB_PASSWORD"]),
            student_user=student_user,
            student_password=str(values["DATALAB_STUDENT_DB_PASSWORD"]),
        )

    def connection_kwargs(self) -> dict[str, object]:
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.dbname,
            "user": self.owner_user,
            "password": self.owner_password,
            "connect_timeout": 10,
            "application_name": "datalab-provisioning",
        }


def _ensure_role(
    cursor: psycopg.Cursor[Any],
    role: str,
    password: str,
    *,
    createdb: bool,
) -> None:
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
    exists = cursor.fetchone() is not None
    identifier = sql.Identifier(role)
    password_literal = sql.Literal(password)

    if exists:
        cursor.execute(
            sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(identifier, password_literal)
        )
    else:
        cursor.execute(
            sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD {}").format(identifier, password_literal)
        )

    attributes = (
        "LOGIN CREATEDB NOCREATEROLE NOSUPERUSER NOREPLICATION NOBYPASSRLS"
        if createdb
        else "LOGIN NOCREATEDB NOCREATEROLE NOSUPERUSER NOREPLICATION NOBYPASSRLS"
    )
    cursor.execute(sql.SQL("ALTER ROLE {} WITH " + attributes).format(identifier))


def provision_roles(
    config: RoleProvisioning,
    connect_fn: Callable[..., Any] = psycopg.connect,
) -> None:
    """Cria/atualiza os papéis, o schema ``sandbox`` e os grants de forma idempotente."""
    owner = sql.Identifier(config.owner_user)
    admin = sql.Identifier(config.admin_user)
    student = sql.Identifier(config.student_user)
    database = sql.Identifier(config.dbname)

    with connect_fn(**config.connection_kwargs()) as connection:
        with connection.cursor() as cursor:
            _ensure_role(cursor, config.admin_user, config.admin_password, createdb=True)
            _ensure_role(cursor, config.student_user, config.student_password, createdb=False)

            # Banco e schemas
            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(database, admin, student)
            )
            cursor.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS academic AUTHORIZATION {}").format(owner)
            )
            cursor.execute(sql.SQL("ALTER SCHEMA academic OWNER TO {}").format(owner))
            cursor.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS sandbox AUTHORIZATION {}").format(student)
            )
            cursor.execute(sql.SQL("ALTER SCHEMA sandbox OWNER TO {}").format(student))

            # academic: aluno somente leitura; admin leitura/escrita
            cursor.execute("REVOKE ALL ON SCHEMA academic FROM PUBLIC")
            cursor.execute(sql.SQL("REVOKE ALL ON SCHEMA academic FROM {}").format(student))
            cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA academic TO {}").format(student))
            cursor.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA academic TO {}").format(admin))

            cursor.execute("REVOKE ALL ON ALL TABLES IN SCHEMA academic FROM PUBLIC")
            cursor.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA academic FROM {}").format(
                    student
                )
            )
            cursor.execute(
                sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA academic TO {}").format(student)
            )
            cursor.execute(
                sql.SQL(
                    "GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER "
                    "ON ALL TABLES IN SCHEMA academic TO {}"
                ).format(admin)
            )
            cursor.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA academic FROM {}").format(
                    student
                )
            )
            cursor.execute(
                sql.SQL(
                    "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA academic TO {}"
                ).format(admin)
            )

            # Tabelas futuras criadas pela conta de serviço em academic
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA academic "
                    "GRANT SELECT ON TABLES TO {}"
                ).format(owner, student)
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA academic "
                    "GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER "
                    "ON TABLES TO {}"
                ).format(owner, admin)
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA academic "
                    "GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}"
                ).format(owner, admin)
            )

            # sandbox: aluno escreve; admin pode acompanhar (leitura)
            cursor.execute("REVOKE ALL ON SCHEMA sandbox FROM PUBLIC")
            cursor.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA sandbox TO {}").format(student))
            cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA sandbox TO {}").format(admin))
            cursor.execute(
                sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA sandbox TO {}").format(admin)
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA sandbox "
                    "GRANT SELECT ON TABLES TO {}"
                ).format(student, admin)
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA sandbox "
                    "GRANT USAGE, SELECT ON SEQUENCES TO {}"
                ).format(student, admin)
            )

            # search_path padrão por papel neste banco
            cursor.execute(
                sql.SQL(
                    "ALTER ROLE {} IN DATABASE {} SET search_path = sandbox, academic, public"
                ).format(student, database)
            )
            cursor.execute(
                sql.SQL(
                    "ALTER ROLE {} IN DATABASE {} SET search_path = academic, sandbox, public"
                ).format(admin, database)
            )

    logger.info(
        "Provisionamento concluído: papéis '%s' (admin) e '%s' (aluno); schema sandbox pronto.",
        config.admin_user,
        config.student_user,
    )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    try:
        config = RoleProvisioning.from_env()
        provision_roles(config)
    except (ProvisioningError, psycopg.Error) as exc:
        logger.error("Falha no provisionamento de papéis: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
