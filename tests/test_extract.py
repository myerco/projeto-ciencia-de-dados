"""Testes da etapa de extração."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from datalab.errors import DataExtractionError
from datalab.etl.extract import REQUIRED_RAW_COLUMNS, extract_students


def test_extract_reads_valid_csv(tmp_path: Path, raw_dataframe: pd.DataFrame) -> None:
    csv_path = tmp_path / "entrada.csv"
    raw_dataframe.to_csv(csv_path, index=False)

    result = extract_students(csv_path)

    assert list(result.columns) == list(REQUIRED_RAW_COLUMNS)
    assert len(result) == len(raw_dataframe)
    assert result.loc[0, "student_code"] == "EST-0001"
    assert result.loc[0, "course"] == "Ciência de Dados"
    assert result.loc[0, "final_score"] == pytest.approx(85.0)


def test_extract_ignores_extra_columns_and_keeps_expected_order(
    tmp_path: Path, raw_dataframe: pd.DataFrame
) -> None:
    csv_path = tmp_path / "entrada.csv"
    data = raw_dataframe.copy()
    data["observacao"] = "coluna extra"
    data.to_csv(csv_path, index=False)

    result = extract_students(csv_path)

    assert list(result.columns) == list(REQUIRED_RAW_COLUMNS)


def test_extract_fails_when_file_is_missing(tmp_path: Path) -> None:
    with pytest.raises(DataExtractionError, match="não encontrado"):
        extract_students(tmp_path / "nao_existe.csv")


def test_extract_fails_when_required_column_is_missing(
    tmp_path: Path, raw_dataframe: pd.DataFrame
) -> None:
    csv_path = tmp_path / "entrada.csv"
    raw_dataframe.drop(columns=["final_score"]).to_csv(csv_path, index=False)

    with pytest.raises(DataExtractionError, match="final_score"):
        extract_students(csv_path)


def test_extract_fails_for_csv_with_only_header(tmp_path: Path) -> None:
    csv_path = tmp_path / "vazio.csv"
    csv_path.write_text(",".join(REQUIRED_RAW_COLUMNS) + "\n", encoding="utf-8")

    with pytest.raises(DataExtractionError, match="sem registros"):
        extract_students(csv_path)


def test_extract_fails_for_empty_file(tmp_path: Path) -> None:
    csv_path = tmp_path / "zero_bytes.csv"
    csv_path.write_bytes(b"")

    with pytest.raises(DataExtractionError, match="Falha ao ler"):
        extract_students(csv_path)
