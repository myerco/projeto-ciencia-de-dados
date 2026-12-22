"""Gera a base fictícia de desempenho acadêmico usada nos exemplos do DataLab.

Os registros são totalmente sintéticos: não contêm nomes, matrículas reais nem
qualquer dado pessoal. A semente fixa garante que a mesma base seja reproduzida
a cada execução.

Uso:
    python scripts/generate_sample_data.py
    python scripts/generate_sample_data.py --students 90 --seed 7
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "raw" / "student_performance.csv"

COURSES = ("Ciência de Dados", "Engenharia de Dados", "Sistemas de Informação")
SEMESTERS = ("2026.1", "2026.2")
COLUMNS = (
    "student_code",
    "course",
    "semester",
    "study_hours",
    "attendance_rate",
    "previous_score",
    "final_score",
)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def generate_rows(students: int = 60, seed: int = 42) -> list[dict[str, object]]:
    """Gera registros fictícios de dois semestres para ``students`` estudantes.

    Cada estudante recebe um código anonimizado (``EST-0001`` etc.) e uma
    "habilidade latente" que influencia horas de estudo, frequência e notas.
    Há ruído aleatório para que os dados não sejam perfeitamente separáveis,
    tornando o exercício de classificação mais realista.
    """
    if students < 6:
        raise ValueError("Informe pelo menos 6 estudantes para gerar os dados fictícios.")

    rng = random.Random(seed)
    rows: list[dict[str, object]] = []

    for number in range(1, students + 1):
        student_code = f"EST-{number:04d}"
        course = COURSES[(number - 1) % len(COURSES)]
        ability = rng.gauss(0.0, 1.0)

        for semester in SEMESTERS:
            study_hours = _clamp(rng.gauss(9.0 + 2.5 * ability, 2.5), 1.0, 20.0)
            attendance_rate = _clamp(rng.gauss(0.82 + 0.07 * ability, 0.08), 0.35, 1.0)
            previous_score = _clamp(rng.gauss(62.0 + 10.0 * ability, 8.0), 20.0, 98.0)
            final_score = _clamp(
                0.35 * previous_score
                + 2.2 * study_hours
                + 25.0 * attendance_rate
                + rng.gauss(0.0, 5.0),
                15.0,
                100.0,
            )
            rows.append(
                {
                    "student_code": student_code,
                    "course": course,
                    "semester": semester,
                    "study_hours": round(study_hours, 1),
                    "attendance_rate": round(attendance_rate, 3),
                    "previous_score": round(previous_score, 1),
                    "final_score": round(final_score, 1),
                }
            )

    return rows


def write_csv(rows: list[dict[str, object]], output_path: Path) -> Path:
    """Grava as linhas em CSV UTF-8 com cabeçalho em inglês."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera dados acadêmicos fictícios para o DataLab.")
    parser.add_argument(
        "--students", type=int, default=60, help="Quantidade de estudantes (padrão: 60)."
    )
    parser.add_argument("--seed", type=int, default=42, help="Semente aleatória (padrão: 42).")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Arquivo CSV de saída.")
    args = parser.parse_args(argv)

    rows = generate_rows(students=args.students, seed=args.seed)
    output = write_csv(rows, args.output)
    print(f"Base fictícia gerada: {output} ({len(rows)} registros)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
