"""Gera o arquivo .env local do DataLab com segredos aleatórios.

Uso:
    python scripts/bootstrap_env.py
    python scripts/bootstrap_env.py --force

O script lê o modelo ``.env.example``, substitui os marcadores de segredos por
valores aleatórios, grava ``.env`` na raiz do projeto e gera os arquivos de
configuração local do pgAdmin (``config/pgadmin/servers.json`` e ``pgpass``).
O arquivo gerado nunca deve ser versionado no Git.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_TEMPLATE = ".env.example"
ENV_FILE = ".env"
PGADMIN_CONFIG_DIR = Path("config") / "pgadmin"
PGADMIN_DB_HOST = "students-db"
PGADMIN_DB_PORT = 5432

# Chaves cujos valores precisam ser únicos e imprevisíveis em cada ambiente.
SECRET_KEYS = (
    "AIRFLOW_DB_PASSWORD",
    "AIRFLOW_ADMIN_PASSWORD",
    "AIRFLOW_FERNET_KEY",
    "AIRFLOW_JWT_SECRET",
    "DATALAB_DB_PASSWORD",
    "DATALAB_ADMIN_DB_PASSWORD",
    "DATALAB_STUDENT_DB_PASSWORD",
    "PGADMIN_DEFAULT_PASSWORD",
    "PGADMIN_STUDENT_PASSWORD",
    "JUPYTER_TOKEN",
)


def generate_secrets() -> dict[str, str]:
    """Cria valores aleatórios adequados para cada tipo de segredo."""
    values = {key: secrets.token_urlsafe(24) for key in SECRET_KEYS}
    # Uma chave Fernet é uma sequência de 32 bytes codificada em base64 URL-safe.
    values["AIRFLOW_FERNET_KEY"] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    return values


def render_env(template: str, values: Mapping[str, str]) -> str:
    """Substitui no modelo apenas as chaves presentes em ``values``.

    Comentários, linhas em branco e demais configurações são preservados.
    """
    rendered_lines: list[str] = []
    for line in template.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            rendered_lines.append(line)
            continue
        key, _ = line.split("=", 1)
        if key in values:
            rendered_lines.append(f"{key}={values[key]}")
        else:
            rendered_lines.append(line)
    return "\n".join(rendered_lines) + "\n"


def parse_env(content: str) -> dict[str, str]:
    """Converte o conteúdo de um arquivo .env simples em um dicionário."""
    values: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value
    return values


def _required(values: Mapping[str, str], key: str) -> str:
    value = str(values.get(key, "")).strip()
    if not value:
        raise ValueError(f"Variável obrigatória ausente para configurar o pgAdmin: {key}")
    return value


def build_pgadmin_servers(
    admin_user: str,
    student_user: str,
    dbname: str,
    *,
    host: str = PGADMIN_DB_HOST,
    port: int = PGADMIN_DB_PORT,
) -> dict[str, Any]:
    """Monta o JSON de servidores do pgAdmin, sem senhas.

    As senhas ficam no arquivo ``pgpass`` gerado separadamente (ignorado pelo Git).
    """

    def server(name: str, username: str) -> dict[str, Any]:
        return {
            "Name": name,
            "Group": "DataLab",
            "Host": host,
            "Port": port,
            "MaintenanceDB": dbname,
            "Username": username,
            "SSLMode": "prefer",
            "ConnectionParameters": {"sslmode": "prefer", "connect_timeout": 10},
        }

    return {
        "Servers": {
            "1": server("DataLab — Admin", admin_user),
            "2": server("DataLab — Aluno", student_user),
        }
    }


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


def build_pgpass(
    admin_user: str,
    admin_password: str,
    student_user: str,
    student_password: str,
    dbname: str,
    *,
    host: str = PGADMIN_DB_HOST,
    port: int = PGADMIN_DB_PORT,
) -> str:
    """Gera o conteúdo do pgpass para as conexões administrativa e de aluno."""
    lines = [
        f"{host}:{port}:{dbname}:{admin_user}:{_pgpass_escape(admin_password)}",
        f"{host}:{port}:{dbname}:{student_user}:{_pgpass_escape(student_password)}",
    ]
    return "\n".join(lines) + "\n"


def write_pgadmin_config(target: Path, values: Mapping[str, str]) -> tuple[Path, Path]:
    """Grava ``servers.json`` e ``pgpass`` locais do pgAdmin a partir dos valores do .env."""
    dbname = _required(values, "DATALAB_DB_NAME")
    admin_user = _required(values, "DATALAB_ADMIN_DB_USER")
    admin_password = _required(values, "DATALAB_ADMIN_DB_PASSWORD")
    student_user = _required(values, "DATALAB_STUDENT_DB_USER")
    student_password = _required(values, "DATALAB_STUDENT_DB_PASSWORD")

    config_dir = Path(target) / PGADMIN_CONFIG_DIR
    config_dir.mkdir(parents=True, exist_ok=True)

    servers_path = config_dir / "servers.json"
    servers_path.write_text(
        json.dumps(
            build_pgadmin_servers(admin_user, student_user, dbname),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    pgpass_path = config_dir / "pgpass"
    pgpass_path.write_text(
        build_pgpass(
            admin_user,
            admin_password,
            student_user,
            student_password,
            dbname,
        ),
        encoding="utf-8",
        newline="\n",
    )
    if os.name == "posix":
        pgpass_path.chmod(0o600)

    return servers_path, pgpass_path


def bootstrap(target_dir: Path = PROJECT_ROOT, *, force: bool = False) -> Path:
    """Cria ``.env``, diretórios de trabalho e configuração local do pgAdmin."""
    target = Path(target_dir)
    template_path = target / ENV_TEMPLATE
    env_path = target / ENV_FILE

    if not template_path.is_file():
        raise FileNotFoundError(f"Modelo de configuração não encontrado: {template_path}")
    if env_path.exists() and not force:
        raise FileExistsError(
            f"O arquivo {env_path} já existe. Use --force somente se quiser gerar novas credenciais."
        )

    template = template_path.read_text(encoding="utf-8")
    rendered = render_env(template, generate_secrets())
    env_path.write_text(rendered, encoding="utf-8", newline="\n")

    # Restringe a leitura do arquivo de segredos em sistemas POSIX.
    if os.name == "posix":
        env_path.chmod(0o600)

    values = parse_env(rendered)
    write_pgadmin_config(target, values)
    _ensure_work_dirs(target)

    return env_path


def _ensure_work_dirs(target: Path) -> None:
    for relative_dir in ("logs", "config/airflow", "plugins", "data/processed"):
        (target / relative_dir).mkdir(parents=True, exist_ok=True)


def upgrade(target_dir: Path = PROJECT_ROOT) -> Path:
    """Adiciona variáveis ausentes a um ``.env`` existente sem trocar os segredos atuais.

    Útil ao atualizar o projeto: preserva senhas já usadas pelos volumes e gera
    apenas as novas credenciais (por exemplo, papéis e pgAdmin) e a configuração
    local do pgAdmin. Se o ``.env`` ainda não existir, comporta-se como ``bootstrap``.
    """
    target = Path(target_dir)
    env_path = target / ENV_FILE
    template_path = target / ENV_TEMPLATE

    if not env_path.exists():
        return bootstrap(target)
    if not template_path.is_file():
        raise FileNotFoundError(f"Modelo de configuração não encontrado: {template_path}")

    template = template_path.read_text(encoding="utf-8")
    template_values = parse_env(template)
    current_content = env_path.read_text(encoding="utf-8")
    current_values = parse_env(current_content)
    generated = generate_secrets()

    missing: dict[str, str] = {}
    for key, template_value in template_values.items():
        if not current_values.get(key, "").strip():
            missing[key] = generated.get(key, template_value)

    if missing:
        addition = "\n# --- Variáveis adicionadas por bootstrap_env.py --update ---\n"
        addition += "\n".join(f"{key}={value}" for key, value in missing.items()) + "\n"
        if not current_content.endswith("\n"):
            current_content += "\n"
        env_path.write_text(current_content + addition, encoding="utf-8", newline="\n")
        current_values = parse_env(current_content + addition)

    if os.name == "posix":
        env_path.chmod(0o600)

    write_pgadmin_config(target, current_values)
    _ensure_work_dirs(target)
    return env_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera o arquivo .env local do DataLab.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--force",
        action="store_true",
        help="Sobrescreve um .env existente, gerando novas credenciais (exige recriar volumes).",
    )
    group.add_argument(
        "--update",
        action="store_true",
        help="Adiciona apenas variáveis ausentes ao .env existente, preservando os segredos atuais.",
    )
    args = parser.parse_args(argv)

    try:
        if args.update:
            env_path = upgrade()
        else:
            env_path = bootstrap(force=args.force)
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1

    if args.update:
        print(f"Configuração atualizada (variáveis ausentes adicionadas): {env_path}")
    else:
        print(f"Arquivo de configuração criado: {env_path}")
        print(
            "Senhas, chaves e tokens foram gerados automaticamente e estão somente no arquivo .env."
        )
    print("Configuração local do pgAdmin criada em: config/pgadmin/")
    print("Próximo passo: docker compose up -d --build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
