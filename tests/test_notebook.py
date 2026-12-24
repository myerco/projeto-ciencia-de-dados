"""Executa o notebook didático com nbclient para garantir que ele funciona."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = PROJECT_ROOT / "notebooks" / "01_ciencia_de_dados_com_dados_ficticios.ipynb"


@pytest.mark.notebook
def test_notebook_executes_without_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    nbformat = pytest.importorskip("nbformat")
    nbclient = pytest.importorskip("nbclient")

    assert NOTEBOOK_PATH.is_file(), f"Notebook não encontrado: {NOTEBOOK_PATH}"

    # O kernel do notebook roda em outro processo: garantimos o pacote e os dados.
    pythonpath = os.environ.get("PYTHONPATH", "")
    source_path = str(PROJECT_ROOT / "src")
    monkeypatch.setenv(
        "PYTHONPATH",
        source_path if not pythonpath else source_path + os.pathsep + pythonpath,
    )
    monkeypatch.setenv("DATALAB_DATA_DIR", str(PROJECT_ROOT / "data"))
    # Quando disponível, o notebook roda com o papel de aluno (somente leitura em academic).
    student_user = os.environ.get("DATALAB_STUDENT_DB_USER")
    student_password = os.environ.get("DATALAB_STUDENT_DB_PASSWORD")
    if student_user and student_password:
        monkeypatch.setenv("DATALAB_DB_USER", student_user)
        monkeypatch.setenv("DATALAB_DB_PASSWORD", student_password)

    notebook = nbformat.read(NOTEBOOK_PATH, as_version=4)
    client = nbclient.NotebookClient(
        notebook,
        timeout=300,
        kernel_name="python3",
        resources={"metadata": {"path": str(NOTEBOOK_PATH.parent)}},
    )
    client.execute()

    executed_code_cells = 0
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        executed_code_cells += 1
        for output in cell.get("outputs", []):
            assert output.output_type != "error", f"Erro no notebook: {output}"

    assert executed_code_cells >= 5
