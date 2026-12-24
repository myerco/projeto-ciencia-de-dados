"""Cria o usuário aluno no pgAdmin e sua conexão de leitura/sandbox.

Este script roda em um serviço one-shot usando a mesma imagem do pgAdmin, após
o servidor pgAdmin estar saudável. Ele:

1. cria/atualiza o usuário não administrativo do pgAdmin via ``setup.py load-users``;
2. registra apenas a conexão "DataLab — Aluno" para esse usuário;
3. copia para o diretório de armazenamento do aluno um ``.pgpass`` contendo
   somente a credencial de ``datalab_student``.

O usuário administrativo do pgAdmin é criado pelo próprio container principal
via ``PGADMIN_DEFAULT_EMAIL`` / ``PGADMIN_DEFAULT_PASSWORD``.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_SETUP_SCRIPT = "/pgadmin4/setup.py"
DEFAULT_STORAGE_DIR = "/var/lib/pgadmin/storage"
DEFAULT_PGPASS_SOURCE = "/opt/datalab/pgadmin/pgpass"
DEFAULT_DB_HOST = "students-db"
DEFAULT_DB_PORT = 5432


class ProvisioningError(ValueError):
    """Configuração inválida para provisionar o usuário aluno do pgAdmin."""


def _required(env: Mapping[str, str], name: str) -> str:
    value = str(env.get(name, "")).strip()
    if not value:
        raise ProvisioningError(f"Variável de ambiente obrigatória não definida: {name}")
    return value


def build_users_payload(email: str, password: str) -> dict[str, Any]:
    """Formato aceito por ``setup.py load-users`` (usuários existentes são ignorados)."""
    if len(password) < 6:
        raise ProvisioningError(
            "A senha do usuário aluno do pgAdmin deve ter ao menos 6 caracteres."
        )
    return {
        "users": [
            {
                "username": email,
                "email": email,
                "password": password,
                "role": "User",
                "active": True,
                "auth_source": "internal",
            }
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


def provision_student_user(
    env: Mapping[str, str] | None = None,
    *,
    setup_script: str = DEFAULT_SETUP_SCRIPT,
    storage_dir: str = DEFAULT_STORAGE_DIR,
    pgpass_source: str = DEFAULT_PGPASS_SOURCE,
    runner: Callable[[list[str]], None] | None = None,
) -> Path:
    """Provisiona o usuário aluno do pgAdmin e retorna o caminho do seu ``.pgpass``."""
    values = os.environ if env is None else env
    email = _required(values, "PGADMIN_STUDENT_EMAIL")
    password = _required(values, "PGADMIN_STUDENT_PASSWORD")
    student_user = _required(values, "DATALAB_STUDENT_DB_USER")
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
            json.dumps(build_users_payload(email, password), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        run_setup(["load-users", str(users_file)])

        servers_file = temp / "servers.json"
        servers_file.write_text(
            json.dumps(
                build_student_servers_payload(student_user, dbname, host=host, port=port),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        run_setup(["load-servers", str(servers_file), "--user", email, "--replace"])

    source_path = Path(pgpass_source)
    try:
        source_content = source_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ProvisioningError(
            f"Não foi possível ler o pgpass de origem {source_path}: {exc}"
        ) from exc

    filtered_pgpass = filter_pgpass(source_content, student_user)
    if not filtered_pgpass:
        raise ProvisioningError(
            f"Nenhuma credencial de '{student_user}' encontrada em {source_path}."
        )

    storage_user_dir = Path(storage_dir) / email.replace("@", "_")
    storage_user_dir.mkdir(parents=True, exist_ok=True)
    target = storage_user_dir / ".pgpass"
    target.write_text(filtered_pgpass, encoding="utf-8", newline="\n")
    if os.name == "posix":
        target.chmod(0o600)

    logger.info("Usuário aluno do pgAdmin pronto: %s (conexão somente Aluno).", email)
    return target


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    try:
        provision_student_user()
    except (ProvisioningError, subprocess.CalledProcessError, OSError) as exc:
        logger.error("Falha ao provisionar o usuário aluno do pgAdmin: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
