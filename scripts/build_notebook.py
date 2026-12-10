"""Собирает analysis/final_project.ipynb из ячеек scripts/reproduce_analysis.py и выполняет его.

Запуск из корня репозитория:
    python scripts/build_notebook.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "scripts" / "reproduce_analysis.py"
TARGET = ROOT / "analysis" / "final_project.ipynb"


def parse_cells(source_text: str) -> list[tuple[str, str]]:
    cells: list[tuple[str, str]] = []
    current_type = "code"
    buffer: list[str] = []
    for line in source_text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("# %%"):
            if buffer and "".join(buffer).strip():
                cells.append((current_type, "".join(buffer).strip("\n")))
            current_type = "markdown" if "[markdown]" in stripped else "code"
            buffer = []
        else:
            buffer.append(line)
    if buffer and "".join(buffer).strip():
        cells.append((current_type, "".join(buffer).strip("\n")))

    cleaned: list[tuple[str, str]] = []
    for cell_type, body in cells:
        if cell_type == "markdown":
            lines = [line[2:] if line.startswith("# ") else line.lstrip("#") for line in body.splitlines()]
            cleaned.append(("markdown", "\n".join(lines)))
        else:
            # Убираем общий docstring модуля из первой кодовой ячейки
            if body.startswith('"""'):
                end = body.find('"""', 3)
                if end != -1:
                    body = body[end + 3 :].lstrip("\n")
            cleaned.append(("code", body))
    return cleaned


def main() -> None:
    cells = parse_cells(SOURCE.read_text(encoding="utf-8"))
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python (sci-studio)", "language": "python", "name": "sci-studio"}
    nb.metadata["language_info"] = {"name": "python", "version": sys.version.split()[0]}
    for cell_type, body in cells:
        if cell_type == "markdown":
            nb.cells.append(nbf.v4.new_markdown_cell(body))
        else:
            nb.cells.append(nbf.v4.new_code_cell(body))

    client = NotebookClient(nb, timeout=600, kernel_name="sci-studio", resources={"metadata": {"path": str(ROOT)}})
    client.execute()
    nbf.write(nb, TARGET)
    print(f"Ноутбук сохранён и выполнен: {TARGET.relative_to(ROOT)} ({len(nb.cells)} ячеек)")


if __name__ == "__main__":
    os.environ.setdefault("MPLBACKEND", "Agg")
    main()
