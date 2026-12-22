"""Orquestração do pipeline ETL e serialização de DataFrames para XCom/JSON."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from datalab.config import DatabaseSettings, get_raw_data_file
from datalab.etl.extract import extract_students
from datalab.etl.load import load_students, summarize_students
from datalab.etl.transform import transform_students

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineResult:
    """Resumo de uma execução completa do pipeline."""

    input_path: str
    extracted_rows: int
    transformed_rows: int
    loaded_rows: int
    summary: dict[str, int | float]


def dataframe_to_records(data: pd.DataFrame) -> list[dict[str, Any]]:
    """Converte um DataFrame em registros JSON-safe (tipos nativos do Python).

    A conversão via JSON evita enviar tipos do NumPy (``int64``, ``bool_`` etc.)
    para o XCom do Airflow ou para o driver PostgreSQL.
    """
    if data.empty:
        return []
    records: list[dict[str, Any]] = json.loads(data.to_json(orient="records", force_ascii=False))
    return records


def run_pipeline(
    csv_path: Path | None = None,
    settings: DatabaseSettings | None = None,
) -> PipelineResult:
    """Executa Extração → Transformação → Carga → Resumo.

    Args:
        csv_path: CSV de entrada. Quando omitido, usa ``data/raw/student_performance.csv``.
        settings: Configuração opcional do banco dos alunos.

    Returns:
        ``PipelineResult`` com as contagens de cada etapa e o resumo do banco.
    """
    input_path = Path(csv_path) if csv_path is not None else get_raw_data_file()
    logger.info("Iniciando pipeline ETL com entrada %s", input_path)

    raw_data = extract_students(input_path)
    transformed = transform_students(raw_data)
    records = dataframe_to_records(transformed)
    loaded_rows = load_students(records, settings=settings)
    summary = summarize_students(settings=settings)

    result = PipelineResult(
        input_path=str(input_path),
        extracted_rows=len(raw_data),
        transformed_rows=len(transformed),
        loaded_rows=loaded_rows,
        summary=summary,
    )
    logger.info(
        "Pipeline concluído: %d extraídos, %d transformados, %d carregados; total no banco: %d.",
        result.extracted_rows,
        result.transformed_rows,
        result.loaded_rows,
        summary["total_rows"],
    )
    return result
