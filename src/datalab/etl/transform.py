"""Transformação: limpa, valida e enriquece os dados acadêmicos fictícios."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from datalab.errors import DataValidationError

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = (
    "student_code",
    "course",
    "semester",
    "study_hours",
    "attendance_rate",
    "previous_score",
    "final_score",
)
KEY_COLUMNS = ("student_code", "semester")
NUMERIC_COLUMNS = ("study_hours", "attendance_rate", "previous_score", "final_score")

# Intervalos aceitos para cada indicador (valores fora deles indicam erro de origem).
VALID_RANGES: dict[str, tuple[float, float]] = {
    "study_hours": (0.0, 60.0),
    "attendance_rate": (0.0, 1.0),
    "previous_score": (0.0, 100.0),
    "final_score": (0.0, 100.0),
}
DECIMAL_PLACES = {
    "study_hours": 2,
    "attendance_rate": 4,
    "previous_score": 2,
    "final_score": 2,
    "score_change": 2,
}

# Regras de negócio didáticas para o conceito de aprovação.
PASSING_SCORE = 60.0
MIN_ATTENDANCE = 0.75
HIGH_PERFORMANCE_SCORE = 80.0

OUTPUT_COLUMNS = (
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
)


def _ensure_required_columns(data: pd.DataFrame) -> None:
    missing = [column for column in REQUIRED_COLUMNS if column not in data.columns]
    if missing:
        raise DataValidationError(
            f"Colunas obrigatórias ausentes para transformação: {', '.join(missing)}"
        )


def _to_numeric(data: pd.DataFrame, column: str) -> pd.Series:
    """Converte uma coluna para número, falhando de forma explícita se preciso."""
    try:
        converted = pd.to_numeric(data[column], errors="raise")
    except (ValueError, TypeError) as exc:
        raise DataValidationError(
            f"A coluna '{column}' contém valores que não são numéricos."
        ) from exc
    if converted.isna().any():
        # +2 considera o cabeçalho do CSV e o índice baseado em zero.
        rows = (np.flatnonzero(converted.isna().to_numpy()) + 2).tolist()[:5]
        raise DataValidationError(
            f"A coluna '{column}' contém valores vazios ou inválidos nas linhas {rows}."
        )
    return converted.astype("float64")


def transform_students(raw_data: pd.DataFrame) -> pd.DataFrame:
    """Aplica limpeza, validações e regras de negócio aos dados brutos.

    Etapas:
        1. valida a presença das colunas obrigatórias;
        2. remove espaços extras e rejeita textos vazios;
        3. converte indicadores para números e valida os intervalos;
        4. remove duplicidades pela chave ``(student_code, semester)``,
           mantendo o registro mais recente do arquivo;
        5. calcula ``score_change``, ``approved`` e ``performance_level``.

    A função é pura e determinística: a mesma entrada produz sempre a mesma
    saída, o que facilita os testes e a reprodutibilidade.

    Args:
        raw_data: DataFrame com os dados extraídos do CSV.

    Returns:
        DataFrame transformado, com as colunas de ``OUTPUT_COLUMNS``.

    Raises:
        DataValidationError: Se os dados violarem o esquema ou as regras.
    """
    if not isinstance(raw_data, pd.DataFrame):
        raise DataValidationError("A entrada da transformação deve ser um DataFrame do pandas.")
    if raw_data.empty:
        raise DataValidationError("Não há registros para transformar.")
    _ensure_required_columns(raw_data)

    data = raw_data.loc[:, list(REQUIRED_COLUMNS)].copy()

    for column in ("student_code", "course", "semester"):
        data[column] = data[column].astype("string").str.strip()
        if data[column].isna().any() or (data[column] == "").any():
            raise DataValidationError(f"A coluna '{column}' contém valores vazios.")

    for column in NUMERIC_COLUMNS:
        data[column] = _to_numeric(data, column)

    for column, (minimum, maximum) in VALID_RANGES.items():
        invalid = (data[column] < minimum) | (data[column] > maximum)
        if invalid.any():
            raise DataValidationError(
                f"A coluna '{column}' possui valores fora do intervalo [{minimum}, {maximum}]."
            )

    rows_before = len(data)
    data = data.drop_duplicates(subset=list(KEY_COLUMNS), keep="last").reset_index(drop=True)
    removed = rows_before - len(data)
    if removed:
        logger.warning(
            "Foram removidos %d registros duplicados pela chave (student_code, semester).",
            removed,
        )

    # Arredonda os indicadores antes de calcular os campos derivados.
    for column in NUMERIC_COLUMNS:
        data[column] = data[column].round(DECIMAL_PLACES[column])

    data["score_change"] = (data["final_score"] - data["previous_score"]).round(
        DECIMAL_PLACES["score_change"]
    )
    data["approved"] = (
        (data["final_score"] >= PASSING_SCORE) & (data["attendance_rate"] >= MIN_ATTENDANCE)
    ).astype(bool)
    data["performance_level"] = np.select(
        [
            data["final_score"] >= HIGH_PERFORMANCE_SCORE,
            data["final_score"] >= PASSING_SCORE,
        ],
        ["high", "medium"],
        default="low",
    )

    result = data.loc[:, list(OUTPUT_COLUMNS)].copy()
    logger.info("Transformação concluída: %d registros prontos para carga.", len(result))
    return result
