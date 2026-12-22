"""Gera o arquivo .env local do DataLab com segredos aleatórios.

Uso:
    python scripts/bootstrap_env.py
    python scripts/bootstrap_env.py --force

O script lê o modelo ``.env.example``, substitui os marcadores de segredos por
valores aleatórios e grava ``.env`` na raiz do projeto. O arquivo gerado nunca
deve ser versionado no Git.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import sys
from collections.abc import Mapping
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_TEMPLATE = ".env.example"
ENV_FILE = ".env"

# Chaves cujos valores precisam ser únicos e imprevisíveis em cada ambiente.
SECRET_KEYS = (
    "AIRFLOW_DB_PASSWORD",
    "AIRFLOW_ADMIN_PASSWORD",
    "AIRFLOW_FERNET_KEY",
    "AIRFLOW_JWT_SECRET",
    "DATALAB_DB_PASSWORD",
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


def bootstrap(target_dir: Path = PROJECT_ROOT, *, force: bool = False) -> Path:
    """Cria ``.env`` e diretórios de trabalho a partir de ``.env.example``."""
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

    for relative_dir in ("logs", "config/airflow", "plugins", "data/processed"):
        (target / relative_dir).mkdir(parents=True, exist_ok=True)

    return env_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera o arquivo .env local do DataLab.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Sobrescreve um .env existente, gerando novas credenciais.",
    )
    args = parser.parse_args(argv)

    try:
        env_path = bootstrap(force=args.force)
    except (FileExistsError, FileNotFoundError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1

    print(f"Arquivo de configuração criado: {env_path}")
    print("Senhas, chaves e token foram gerados automaticamente e estão somente no arquivo .env.")
    print("Próximo passo: docker compose up -d --build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
