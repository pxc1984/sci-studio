#!/usr/bin/env python3
"""Собирает заметки докладчика из pptx в PDF.

Заметки берутся из notesSlides, поэтому исходник презентации остаётся один —
pptx. LibreOffice сначала переводит HTML в ODT, затем ODT в PDF: прямой
экспорт HTML в PDF в LO 6.4 даёт пустые страницы.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SLIDE_RE = re.compile(r"ppt/slides/slide(\d+)\.xml$")
NOTES_RE = re.compile(r'Target="([^"]*notesSlide\d+\.xml)"')


def slide_number(name: str) -> int:
    match = SLIDE_RE.fullmatch(name)
    if not match:
        raise ValueError(f"не слайд: {name}")
    return int(match.group(1))


def slide_names(archive: zipfile.ZipFile) -> list[str]:
    """Имена слайдов в порядке номеров, а не в порядке файлов в архиве."""
    return sorted((n for n in archive.namelist() if SLIDE_RE.fullmatch(n)), key=slide_number)


def notes_for(archive: zipfile.ZipFile, slide: str) -> str:
    rels = slide.replace("slides/", "slides/_rels/") + ".rels"
    if rels not in archive.namelist():
        return ""
    match = NOTES_RE.search(archive.read(rels).decode("utf-8"))
    if not match:
        return ""
    target = match.group(1).replace("../", "").lstrip("/")
    if not target.startswith("ppt/"):
        target = "ppt/" + target
    if target not in archive.namelist():
        return ""
    xml = archive.read(target).decode("utf-8")
    parts = [html.unescape(t).strip() for t in re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)]
    return " ".join(p for p in parts if p)


def build_html(notes: list[str]) -> str:
    sections = []
    for number, text in enumerate(notes, start=1):
        body = html.escape(text) if text else "Заметки не заполнены."
        sections.append(f"<h2>Слайд {number}</h2>\n<p>{body}</p>")
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Заметки докладчика</title>
<style>
@page {{ size: A4; margin: 20mm 22mm; }}
body {{ font-family: "DejaVu Serif", serif; font-size: 11.5pt; line-height: 1.45; color: #222831; }}
h1 {{ font-size: 16pt; color: #2f5d7c; margin: 0 0 4mm 0; }}
h2 {{ font-size: 12.5pt; color: #2f5d7c; margin: 7mm 0 2mm 0; }}
p {{ margin: 0 0 3mm 0; }}
</style></head><body>
<h1>Заметки докладчика</h1>
{"".join(sections)}
</body></html>
"""


def convert(html_path: Path, pdf_path: Path) -> None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        sys.exit("нужен LibreOffice (soffice) с модулем Impress")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        profile = (tmp_path / "profile").as_uri()
        base = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore"]
        subprocess.run(base + ["--convert-to", "odt", "--outdir", str(tmp_path), str(html_path)],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run(base + ["--convert-to", "pdf", "--outdir", str(tmp_path),
                               str(tmp_path / (html_path.stem + ".odt"))],
                       check=True, stdout=subprocess.DEVNULL)
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tmp_path / (html_path.stem + ".pdf"), pdf_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--slides", type=int, default=0,
                        help="сколько первых слайдов взять; 0 — все")
    args = parser.parse_args()

    with zipfile.ZipFile(args.pptx) as archive:
        names = slide_names(archive)
        if args.slides:
            names = names[: args.slides]
        notes = [notes_for(archive, name) for name in names]

    if not any(notes):
        sys.exit(f"в {args.pptx} нет заметок докладчика")

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "notes.html"
        html_path.write_text(build_html(notes), encoding="utf-8")
        convert(html_path, args.pdf)
    print(f"{args.pdf}: {len(notes)} слайдов")


if __name__ == "__main__":
    main()
