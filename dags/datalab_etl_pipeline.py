"""DAG didática do DataLab: pipeline ETL de desempenho acadêmico fictício.

A DAG demonstra a TaskFlow API do Airflow 3 com separação explícita entre
Extração, Transformação, Carga e Validação. As tarefas apenas orquestram as
funções do pacote ``datalab`` — a mesma lógica usada pelo script de linha de
comando e pelos testes.

Para executar manualmente na interface do Airflow, ative a DAG
``datalab_etl_pipeline`` e clique em "Trigger". O agendamento diário está
configurado com ``catchup=False`` e no máximo uma execução ativa por vez.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pendulum
from airflow.sdk import dag, task

from datalab.config import get_data_dir
from datalab.errors import DataLoadError
from datalab.etl.extract import extract_students
from datalab.etl.load import load_students, summarize_students
from datalab.etl.pipeline import dataframe_to_records
from datalab.etl.transform import transform_students

logger = logging.getLogger(__name__)

RAW_DATA_FILE = Path("raw") / "student_performance.csv"


@dag(
    dag_id="datalab_etl_pipeline",
    description="Pipeline ETL didático: CSV fictício -> transformação -> PostgreSQL dos alunos.",
    schedule="@daily",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={
        "owner": "datalab",
        "retries": 2,
        "retry_delay": pendulum.duration(minutes=1),
    },
    tags=["datalab", "etl", "didatico"],
    doc_md=__doc__,
)
def datalab_etl_pipeline() -> None:
    """Orquestra o pipeline ETL do DataLab usando a TaskFlow API."""

    @task
    def extract() -> list[dict[str, Any]]:
        """Lê o CSV bruto e devolve os registros para a próxima tarefa."""
        csv_path = get_data_dir() / RAW_DATA_FILE
        raw_data = extract_students(csv_path)
        return dataframe_to_records(raw_data)

    @task
    def transform(raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Valida, limpa e enriquece os dados com as regras de negócio."""
        raw_data = pd.DataFrame(raw_records)
        transformed = transform_students(raw_data)
        return dataframe_to_records(transformed)

    @task
    def load(records: list[dict[str, Any]]) -> int:
        """Grava os registros no PostgreSQL dos alunos com UPSERT idempotente."""
        return load_students(records)

    @task
    def validate(loaded_rows: int) -> dict[str, int | float]:
        """Confere se os dados carregados estão disponíveis para consulta."""
        summary = summarize_students()
        logger.info(
            "Validação concluída: %d registros carregados nesta execução; %d no total; "
            "%d aprovados; média final %.2f.",
            loaded_rows,
            summary["total_rows"],
            summary["approved_rows"],
            summary["avg_final_score"],
        )
        if summary["total_rows"] < loaded_rows:
            raise DataLoadError(
                "Validação falhou: o total de registros no banco é menor que o carregado."
            )
        return summary

    raw_records = extract()
    transformed_records = transform(raw_records)
    loaded_rows = load(transformed_records)
    validate(loaded_rows)


datalab_etl_pipeline()
