"""Sincroniza as contas do pgAdmin com o arquivo ``.env`` e as desbloqueia.

Este script roda em um serviço one-shot usando a mesma imagem do pgAdmin, após
o servidor pgAdmin estar saudável. Ele:

1. cria/atualiza as contas do professor (Administrator) e do aluno (User) via
   ``setup.py load-users`` e ``setup.py update-user``, aplicando as senhas atuais
   do ``.env``;
2. registra apenas a conexão "DataLab — Aluno" para o aluno;
3. grava ``.pgpass`` mínimos (cada um com apenas a sua credencial de banco) nos
   diretórios de armazenamento do professor e do aluno;
4. zera ``locked`` e ``login_attempts`` das duas contas no banco interno do
   pgAdmin, desbloqueando acessos após tentativas malsucedidas.

O serviço é idempotente e pode ser reexecutado com:
    docker compose up -d --force-recreate pgadmin-users
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_SETUP_SCRIPT = "/pgadmin4/setup.py"
DEFAULT_STORAGE_DIR = "/var/lib/pgadmin/storage"
DEFAULT_PGPASS_SOURCE = "/opt/datalab/pgadmin/pgpass"
DEFAULT_DB_PATH = "/var/lib/pgadmin/pgadmin4.db"
DEFAULT_DB_HOST = "students-db"
DEFAULT_DB_PORT = 5432

REQUIRED_ENV_VARS = (
    "PGADMIN_DEFAULT_EMAIL",
    "PGADMIN_DEFAULT_PASSWORD",
    "PGADMIN_STUDENT_EMAIL",
    "PGADMIN_STUDENT_PASSWORD",
    "DATALAB_ADMIN_DB_USER",
    "DATALAB_STUDENT_DB_USER",
    "DATALAB_DB_NAME",
)


class ProvisioningError(ValueError):
    """Configuração inválida para provisionar as contas do pgAdmin."""


def _required(env: Mapping[str, str], name: str) -> str:
    value = str(env.get(name, "")).strip()
    if not value:
        raise ProvisioningError(f"Variável de ambiente obrigatória não definida: {name}")
    return value


def _user_entry(email: str, password: str, role: str) -> dict[str, Any]:
    if len(password) < 6:
        raise ProvisioningError("As senhas das contas do pgAdmin devem ter ao menos 6 caracteres.")
    return {
        "username": email,
        "email": email,
        "password": password,
        "role": role,
        "active": True,
        "auth_source": "internal",
    }


def build_users_payload(
    admin_email: str,
    admin_password: str,
    student_email: str,
    student_password: str,
) -> dict[str, Any]:
    """Formato aceito por ``setup.py load-users`` (usuários existentes são ignorados)."""
    return {
        "users": [
            _user_entry(admin_email, admin_password, "Administrator"),
            _user_entry(student_email, student_password, "User"),
        ]
    }


def build_student_servers_payload(
    student_user: str,
    dbname: str,
    *,
    host: str = DEFAULT_DB_HOST,
    port: int = DEFAULT_DB_PORT,
) -> dict[str, Any]:
    """Conexão única visível para o aluno no pgAdmin (nunca inclui o admin)."""
    return {
        "Servers": {
            "1": {
                "Name": "DataLab — Aluno",
                "Group": "DataLab",
                "Host": host,
                "Port": port,
                "MaintenanceDB": dbname,
                "Username": student_user,
                "SSLMode": "prefer",
                "ConnectionParameters": {"sslmode": "prefer", "connect_timeout": 10},
            }
        }
    }


def _parse_pgpass_line(line: str) -> list[str]:
    """Divide uma linha do pgpass respeitando escapes com barra invertida."""
    fields: list[str] = []
    current: list[str] = []
    escaped = False
    for character in line:
        if escaped:
            current.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == ":" and len(fields) < 4:
            fields.append("".join(current))
            current = []
        else:
            current.append(character)
    fields.append("".join(current))
    return fields


def filter_pgpass(content: str, username: str) -> str:
    """Mantém apenas as linhas do pgpass referentes ao usuário informado."""
    selected: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = _parse_pgpass_line(stripped)
        if len(fields) == 5 and fields[3] == username:
            selected.append(stripped)
    return "\n".join(selected) + ("\n" if selected else "")


def _default_setup_runner(setup_script: str, args: list[str]) -> None:
    script_path = Path(setup_script)
    subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(script_path.parent),
        check=True,
    )


def _write_user_pgpass(
    source_content: str,
    db_user: str,
    email: str,
    storage_root: Path,
) -> Path:
    filtered = filter_pgpass(source_content, db_user)
    if not filtered:
        raise ProvisioningError(
            f"Nenhuma credencial de '{db_user}' encontrada no pgpass de origem."
        )
    storage_user_dir = storage_root / email.replace("@", "_")
    storage_user_dir.mkdir(parents=True, exist_ok=True)
    target = storage_user_dir / ".pgpass"
    target.write_text(filtered, encoding="utf-8", newline="\n")
    if os.name == "posix":
        target.chmod(0o600)
    return target


def _unlock_accounts(db_path: Path, emails: tuple[str, str]) -> None:
    if not db_path.is_file():
        raise ProvisioningError(f"Banco interno do pgAdmin não encontrado: {db_path}")
    try:
        with closing(sqlite3.connect(str(db_path), timeout=20)) as connection:
            with closing(connection.cursor()) as cursor:
                placeholders = ", ".join("?" for _ in emails)
                found = {
                    row[0]
                    for row in cursor.execute(
                        f"SELECT email FROM user WHERE email IN ({placeholders})", emails
                    ).fetchall()
                }
                missing = [email for email in emails if email not in found]
                if missing:
                    raise ProvisioningError(
                        "Contas não encontradas no banco do pgAdmin: " + ", ".join(missing)
                    )
                cursor.execute(
                    f"UPDATE user SET locked = 0, login_attempts = 0 WHERE email IN ({placeholders})",
                    emails,
                )
            connection.commit()
    except sqlite3.Error as exc:
        raise ProvisioningError(f"Falha ao desbloquear contas no pgAdmin: {exc}") from exc


def provision_pgadmin_users(
    env: Mapping[str, str] | None = None,
    *,
    setup_script: str = DEFAULT_SETUP_SCRIPT,
    storage_dir: str = DEFAULT_STORAGE_DIR,
    pgpass_source: str = DEFAULT_PGPASS_SOURCE,
    db_path: str = DEFAULT_DB_PATH,
    runner: Callable[[list[str]], None] | None = None,
) -> dict[str, Path]:
    """Cria/atualiza contas, senhas, conexões, pgpass e desbloqueia o pgAdmin."""
    values = os.environ if env is None else env
    admin_email = _required(values, "PGADMIN_DEFAULT_EMAIL")
    admin_password = _required(values, "PGADMIN_DEFAULT_PASSWORD")
    student_email = _required(values, "PGADMIN_STUDENT_EMAIL")
    student_password = _required(values, "PGADMIN_STUDENT_PASSWORD")
    admin_db_user = _required(values, "DATALAB_ADMIN_DB_USER")
    student_db_user = _required(values, "DATALAB_STUDENT_DB_USER")
    dbname = _required(values, "DATALAB_DB_NAME")
    host = str(values.get("PGADMIN_DB_HOST", DEFAULT_DB_HOST)).strip() or DEFAULT_DB_HOST
    raw_port = str(values.get("PGADMIN_DB_PORT", DEFAULT_DB_PORT)).strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ProvisioningError("PGADMIN_DB_PORT deve ser um número inteiro.") from exc

    run_setup = runner or (lambda args: _default_setup_runner(setup_script, args))

    with tempfile.TemporaryDirectory(prefix="datalab-pgadmin-") as temporary_dir:
        temp = Path(temporary_dir)

        users_file = temp / "users.json"
        users_file.write_text(
            json.dumps(
                build_users_payload(admin_email, admin_password, student_email, student_password),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        run_setup(["load-users", str(users_file)])

        # load-users ignora usuários existentes; update-user aplica as senhas atuais e
        # encerra sessões antigas (o pgAdmin rotaciona o fs_uniquifier ao trocar a senha).
        run_setup(["update-user", admin_email, "--password", admin_password, "--active", "--admin"])
        run_setup(["update-user", student_email, "--password", student_password, "--active"])

        servers_file = temp / "servers.json"
        servers_file.write_text(
            json.dumps(
                build_student_servers_payload(student_db_user, dbname, host=host, port=port),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        run_setup(["load-servers", str(servers_file), "--user", student_email, "--replace"])

    source_path = Path(pgpass_source)
    try:
        source_content = source_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ProvisioningError(
            f"Não foi possível ler o pgpass de origem {source_path}: {exc}"
        ) from exc

    storage_root = Path(storage_dir)
    admin_pgpass = _write_user_pgpass(source_content, admin_db_user, admin_email, storage_root)
    student_pgpass = _write_user_pgpass(
        source_content, student_db_user, student_email, storage_root
    )

    _unlock_accounts(Path(db_path), (admin_email, student_email))

    logger.info(
        "Contas do pgAdmin sincronizadas e desbloqueadas: %s (professor) e %s (aluno).",
        admin_email,
        student_email,
    )
    return {"admin_pgpass": admin_pgpass, "student_pgpass": student_pgpass}


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    try:
        provision_pgadmin_users()
    except (ProvisioningError, subprocess.CalledProcessError, OSError) as exc:
        logger.error("Falha ao provisionar as contas do pgAdmin: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
