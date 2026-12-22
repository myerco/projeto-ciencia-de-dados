"""Testes da orquestração do pipeline e da serialização de registros."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from datalab.etl import pipeline as pipeline_module
from datalab.etl.pipeline import dataframe_to_records, run_pipeline


def test_dataframe_to_records_returns_json_safe_native_types(raw_dataframe: pd.DataFrame) -> None:
    from datalab.etl.transform import transform_students

    transformed = transform_students(raw_dataframe)
    records = dataframe_to_records(transformed)

    assert len(records) == 5
    # Se houver tipos do NumPy, json.dumps falha com TypeError.
    serialized = json.dumps(records, ensure_ascii=False)
    assert "Ciência de Dados" in serialized
    first = records[0]
    assert isinstance(first["approved"], bool)
    assert isinstance(first["final_score"], float)
    assert isinstance(first["student_code"], str)


def test_dataframe_to_records_handles_empty_dataframe() -> None:
    assert dataframe_to_records(pd.DataFrame({"a": []})) == []


def test_run_pipeline_executes_all_steps(
    tmp_path: Path, raw_dataframe: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "entrada.csv"
    raw_dataframe.to_csv(csv_path, index=False)

    captured: dict[str, Any] = {}

    def fake_load(records: list[dict[str, Any]], settings: Any = None) -> int:
        captured["records"] = records
        captured["settings"] = settings
        return len(records)

    def fake_summarize(settings: Any = None) -> dict[str, int | float]:
        captured["summary_settings"] = settings
        return {
            "total_rows": 5,
            "approved_rows": 2,
            "avg_final_score": 74.6,
            "avg_attendance_rate": 0.758,
        }

    monkeypatch.setattr(pipeline_module, "load_students", fake_load)
    monkeypatch.setattr(pipeline_module, "summarize_students", fake_summarize)

    result = run_pipeline(csv_path=csv_path, settings="configuracao-simulada")  # type: ignore[arg-type]

    assert result.input_path == str(csv_path)
    assert result.extracted_rows == 5
    assert result.transformed_rows == 5
    assert result.loaded_rows == 5
    assert result.summary["total_rows"] == 5
    assert captured["settings"] == "configuracao-simulada"
    assert captured["summary_settings"] == "configuracao-simulada"
    records = captured["records"]
    assert len(records) == 5
    assert set(records[0]) == {
        "student_code",
        "course",
        "semester",
        "study_hours",
        "attendance_rate",
        "previous_score",
        "final_score",
        "score_change",
        "approved",
        "performance_level",
    }
    json.dumps(records)  # registros prontos para XCom/JSON
