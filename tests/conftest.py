"""Configurações compartilhadas dos testes."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def raw_dataframe() -> pd.DataFrame:
    """DataFrame bruto fictício com casos de aprovação, reprovação e limites."""
    return pd.DataFrame(
        [
            {
                "student_code": "EST-0001",
                "course": "Ciência de Dados",
                "semester": "2026.1",
                "study_hours": 10.0,
                "attendance_rate": 0.80,
                "previous_score": 70.0,
                "final_score": 85.0,
            },
            {
                "student_code": "EST-0002",
                "course": "Engenharia de Dados",
                "semester": "2026.1",
                "study_hours": 5.0,
                "attendance_rate": 0.90,
                "previous_score": 55.0,
                "final_score": 58.0,
            },
            {
                "student_code": "EST-0003",
                "course": "Sistemas de Informação",
                "semester": "2026.1",
                "study_hours": 8.0,
                "attendance_rate": 0.60,
                "previous_score": 75.0,
                "final_score": 90.0,
            },
            {
                "student_code": "EST-0004",
                "course": "Ciência de Dados",
                "semester": "2026.1",
                "study_hours": 6.0,
                "attendance_rate": 0.75,
                "previous_score": 60.0,
                "final_score": 60.0,
            },
            {
                "student_code": "EST-0005",
                "course": "Ciência de Dados",
                "semester": "2026.1",
                "study_hours": 7.0,
                "attendance_rate": 0.74,
                "previous_score": 60.0,
                "final_score": 80.0,
            },
        ]
    )
