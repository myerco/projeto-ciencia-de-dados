"""Testes da etapa de transformação."""

from __future__ import annotations

import pandas as pd
import pytest

from datalab.errors import DataValidationError
from datalab.etl.transform import OUTPUT_COLUMNS, transform_students


def test_transform_builds_expected_output_columns(raw_dataframe: pd.DataFrame) -> None:
    result = transform_students(raw_dataframe)

    assert list(result.columns) == list(OUTPUT_COLUMNS)
    assert len(result) == 5
    assert result["approved"].dtype == bool
    assert not result.isna().any().any()


def test_transform_applies_business_rules(raw_dataframe: pd.DataFrame) -> None:
    result = transform_students(raw_dataframe).set_index("student_code")

    # Aprovado: nota >= 60 e frequência >= 0.75; nota >= 80 => alto desempenho.
    assert result.loc["EST-0001", "approved"] == True  # noqa: E712
    assert result.loc["EST-0001", "performance_level"] == "high"
    assert result.loc["EST-0001", "score_change"] == pytest.approx(15.0)

    # Reprovado por nota.
    assert result.loc["EST-0002", "approved"] == False  # noqa: E712
    assert result.loc["EST-0002", "performance_level"] == "low"

    # Nota alta, mas frequência insuficiente (0.60 < 0.75).
    assert result.loc["EST-0003", "approved"] == False  # noqa: E712
    assert result.loc["EST-0003", "performance_level"] == "high"

    # Limites exatos: nota 60 e frequência 0.75 => aprovado; desempenho médio.
    assert result.loc["EST-0004", "approved"] == True  # noqa: E712
    assert result.loc["EST-0004", "performance_level"] == "medium"
    assert result.loc["EST-0004", "score_change"] == pytest.approx(0.0)

    # Limite de frequência logo abaixo de 0.75 => reprovado.
    assert result.loc["EST-0005", "approved"] == False  # noqa: E712
    assert result.loc["EST-0005", "performance_level"] == "high"


def test_transform_strips_text_and_converts_numeric_strings(
    raw_dataframe: pd.DataFrame,
) -> None:
    data = raw_dataframe.astype({"study_hours": "string", "final_score": "string"})
    data.loc[0, "student_code"] = "  EST-0001  "
    data.loc[0, "course"] = "  Ciência de Dados  "

    result = transform_students(data).set_index("student_code")

    assert "EST-0001" in result.index
    assert result.loc["EST-0001", "course"] == "Ciência de Dados"
    assert result.loc["EST-0001", "final_score"] == pytest.approx(85.0)


def test_transform_removes_duplicate_keys_keeping_last(raw_dataframe: pd.DataFrame) -> None:
    duplicate = raw_dataframe.iloc[[0]].copy()
    duplicate["final_score"] = 40.0
    data = pd.concat([raw_dataframe, duplicate], ignore_index=True)

    result = transform_students(data)

    assert len(result) == 5
    row = result.loc[result["student_code"] == "EST-0001"].iloc[0]
    assert row["final_score"] == pytest.approx(40.0)
    assert bool(row["approved"]) is False


def test_transform_accepts_same_student_in_different_semesters(raw_dataframe: pd.DataFrame) -> None:
    second_semester = raw_dataframe.iloc[[0]].copy()
    second_semester["semester"] = "2026.2"
    data = pd.concat([raw_dataframe, second_semester], ignore_index=True)

    result = transform_students(data)

    assert len(result) == 6
    assert result.duplicated(subset=["student_code", "semester"]).sum() == 0


@pytest.mark.parametrize(
    ("column", "invalid_value"),
    [
        ("study_hours", -0.1),
        ("study_hours", 60.1),
        ("attendance_rate", -0.01),
        ("attendance_rate", 1.01),
        ("previous_score", 100.1),
        ("final_score", -1.0),
    ],
)
def test_transform_rejects_values_out_of_range(
    raw_dataframe: pd.DataFrame, column: str, invalid_value: float
) -> None:
    data = raw_dataframe.copy()
    data.loc[0, column] = invalid_value

    with pytest.raises(DataValidationError, match=column):
        transform_students(data)


def test_transform_rejects_non_numeric_values(raw_dataframe: pd.DataFrame) -> None:
    data = raw_dataframe.astype({"final_score": object})
    data.loc[0, "final_score"] = "oitenta"

    with pytest.raises(DataValidationError, match="não são numéricos"):
        transform_students(data)


def test_transform_rejects_empty_numeric_values(raw_dataframe: pd.DataFrame) -> None:
    data = raw_dataframe.astype({"attendance_rate": object})
    data.loc[0, "attendance_rate"] = None

    with pytest.raises(DataValidationError, match="vazios ou inválidos"):
        transform_students(data)


@pytest.mark.parametrize("column", ["student_code", "course", "semester"])
def test_transform_rejects_blank_text(raw_dataframe: pd.DataFrame, column: str) -> None:
    data = raw_dataframe.astype({column: object})
    data.loc[0, column] = "   "

    with pytest.raises(DataValidationError, match=column):
        transform_students(data)


def test_transform_rejects_missing_columns(raw_dataframe: pd.DataFrame) -> None:
    with pytest.raises(DataValidationError, match="attendance_rate"):
        transform_students(raw_dataframe.drop(columns=["attendance_rate"]))


def test_transform_rejects_empty_dataframe(raw_dataframe: pd.DataFrame) -> None:
    with pytest.raises(DataValidationError, match="Não há registros"):
        transform_students(raw_dataframe.iloc[0:0])


def test_transform_rejects_non_dataframe_input() -> None:
    with pytest.raises(DataValidationError, match="DataFrame"):
        transform_students([{"student_code": "EST-0001"}])  # type: ignore[arg-type]
