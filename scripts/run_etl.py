"""Executa o pipeline ETL completo a partir do host (fora dos containers).

Requer o banco dos alunos em execução (``docker compose up -d students-db``) e
as variáveis ``DATALAB_DB_*`` no ambiente ou no arquivo ``.env``.

Uso:
    python scripts/run_etl.py
    python scripts/run_etl.py --input data/raw/student_performance.csv
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - dependência opcional para execução no host
    load_dotenv = None

from datalab.errors import DataLabError  # noqa: E402
from datalab.etl.pipeline import run_pipeline  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Executa o pipeline ETL do DataLab no host.")
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="CSV de entrada (padrão: data/raw/student_performance.csv).",
    )
    args = parser.parse_args(argv)

    # Carrega o .env sem sobrescrever variáveis já definidas no ambiente.
    if load_dotenv is not None:
        load_dotenv(PROJECT_ROOT / ".env", override=False)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger = logging.getLogger("datalab.scripts.run_etl")

    try:
        result = run_pipeline(csv_path=args.input)
    except DataLabError as exc:
        logger.error("Pipeline interrompido: %s", exc)
        return 1

    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
