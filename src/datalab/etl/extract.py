"""Extração: lê os dados brutos fictícios de um arquivo CSV."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from datalab.errors import DataExtractionError

logger = logging.getLogger(__name__)

REQUIRED_RAW_COLUMNS = (
    "student_code",
    "course",
    "semester",
    "study_hours",
    "attendance_rate",
    "previous_score",
    "final_score",
)

STRING_COLUMNS = ("student_code", "course", "semester")


def extract_students(csv_path: Path) -> pd.DataFrame:
    """Lê o CSV de desempenho acadêmico fictício e valida sua estrutura básica.

    A função não altera os dados: apenas garante que o arquivo existe, que é
    legível e que contém as colunas obrigatórias. Limpeza e regras de negócio
    ficam na etapa de transformação.

    Args:
        csv_path: Caminho do arquivo CSV de entrada.

    Returns:
        DataFrame com as colunas obrigatórias, na ordem esperada.

    Raises:
        DataExtractionError: Se o arquivo não existir, estiver vazio, não puder
            ser lido ou não possuir todas as colunas obrigatórias.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise DataExtractionError(f"Arquivo de entrada não encontrado: {path}")

    try:
        data = pd.read_csv(
            path,
            dtype={column: "string" for column in STRING_COLUMNS},
            encoding="utf-8",
        )
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise DataExtractionError(f"Falha ao ler o arquivo CSV {path}: {exc}") from exc

    missing_columns = [column for column in REQUIRED_RAW_COLUMNS if column not in data.columns]
    if missing_columns:
        raise DataExtractionError(
            f"Colunas obrigatórias ausentes em {path}: {', '.join(missing_columns)}"
        )
    if data.empty:
        raise DataExtractionError(f"Arquivo CSV sem registros de dados: {path}")

    logger.info("Extração concluída: %d registros lidos de %s", len(data), path)
    return data.loc[:, list(REQUIRED_RAW_COLUMNS)].copy()
