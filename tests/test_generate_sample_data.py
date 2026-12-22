"""Testes do gerador de dados fictícios e da reprodutibilidade do CSV versionado."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.generate_sample_data import COLUMNS, DEFAULT_OUTPUT, generate_rows, write_csv

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_generate_rows_is_deterministic_and_unique_by_key() -> None:
    first = generate_rows(students=12, seed=7)
    second = generate_rows(students=12, seed=7)
    other = generate_rows(students=12, seed=8)

    assert first == second
    assert first != other
    assert len(first) == 24  # 12 estudantes x 2 semestres
    keys = {(row["student_code"], row["semester"]) for row in first}
    assert len(keys) == len(first)
    assert all(str(row["student_code"]).startswith("EST-") for row in first)


def test_generate_rows_respects_documented_ranges() -> None:
    rows = generate_rows(students=60, seed=42)

    for row in rows:
        assert 1.0 <= float(row["study_hours"]) <= 20.0
        assert 0.35 <= float(row["attendance_rate"]) <= 1.0
        assert 20.0 <= float(row["previous_score"]) <= 98.0
        assert 15.0 <= float(row["final_score"]) <= 100.0


def test_generate_rows_has_both_classes_for_classification() -> None:
    rows = generate_rows(students=60, seed=42)
    approved = [row["final_score"] >= 60 and row["attendance_rate"] >= 0.75 for row in rows]

    assert sum(approved) >= 20
    assert len(approved) - sum(approved) >= 20


def test_generate_rows_requires_minimum_students() -> None:
    with pytest.raises(ValueError, match="pelo menos 6"):
        generate_rows(students=5)


def test_committed_csv_matches_generator(tmp_path: Path) -> None:
    generated_path = write_csv(generate_rows(), tmp_path / "gerado.csv")

    assert DEFAULT_OUTPUT == PROJECT_ROOT / "data" / "raw" / "student_performance.csv"
    assert generated_path.read_text(encoding="utf-8") == DEFAULT_OUTPUT.read_text(encoding="utf-8")

    with DEFAULT_OUTPUT.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames == list(COLUMNS)
        rows = list(reader)
    assert len(rows) == 120
    assert all(row["student_code"].startswith("EST-") for row in rows)
