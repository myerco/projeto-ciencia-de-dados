"""Pipeline ETL didático do DataLab (Extração, Transformação e Carga)."""

from datalab.etl.extract import extract_students
from datalab.etl.load import load_students, summarize_students
from datalab.etl.pipeline import PipelineResult, dataframe_to_records, run_pipeline
from datalab.etl.transform import transform_students

__all__ = [
    "PipelineResult",
    "dataframe_to_records",
    "extract_students",
    "load_students",
    "run_pipeline",
    "summarize_students",
    "transform_students",
]
