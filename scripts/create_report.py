#!/usr/bin/env python3
"""Build the report exports from the authoritative LaTeX source."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "report" / "rapport_coloriage_graphes.tex"
REFERENCE_DOCX = ROOT / "report" / "rapport_reference.docx"
DELIVERABLES = ROOT / "deliverables"
DOCX = DELIVERABLES / "rapport_coloriage_graphes.docx"
PDF = DELIVERABLES / "rapport_coloriage_graphes.pdf"


def find_tool(env_name: str, command: str) -> str | None:
    """Resolve a tool from an explicit path or PATH."""
    configured = os.environ.get(env_name)
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        resolved = shutil.which(configured)
        if resolved:
            return resolved
        return None
    return shutil.which(command)


def build() -> None:
    pandoc = find_tool("PANDOC_BIN", "pandoc")
    tectonic = find_tool("TECTONIC_BIN", "tectonic")
    missing = [name for name, path in (("Pandoc", pandoc), ("Tectonic", tectonic)) if path is None]
    if missing:
        raise RuntimeError(
            "Outils manquants : " + ", ".join(missing) + ". Consultez la section « Refaire les livrables » du README."
        )

    if not SOURCE.is_file():
        raise FileNotFoundError(f"Source LaTeX introuvable : {SOURCE}")
    DELIVERABLES.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="rapport-build-", dir=DELIVERABLES) as temporary:
        work = Path(temporary)
        docx_temp = work / DOCX.name
        pdf_dir = work / "latex"
        pdf_dir.mkdir()

        resource_path = os.pathsep.join((str(ROOT), str(SOURCE.parent)))
        pandoc_command = [
            pandoc,
            str(SOURCE),
            "--from=latex",
            "--to=docx",
            f"--resource-path={resource_path}",
        ]
        # Use a stable styles-only template; never reuse the image-heavy export.
        if REFERENCE_DOCX.is_file():
            pandoc_command.append(f"--reference-doc={REFERENCE_DOCX}")
        pandoc_command.extend((f"--output={docx_temp}",))
        subprocess.run(pandoc_command, cwd=ROOT, check=True)

        subprocess.run(
            [tectonic, "--outdir", str(pdf_dir), str(SOURCE)],
            cwd=ROOT,
            check=True,
        )
        pdf_temp = pdf_dir / PDF.name
        if not pdf_temp.is_file():
            raise RuntimeError(f"Tectonic n'a pas produit le PDF attendu : {pdf_temp}")

        # Publish only after both conversions completed successfully.
        os.replace(docx_temp, DOCX)
        os.replace(pdf_temp, PDF)

    print(f"DOCX : {DOCX}")
    print(f"PDF  : {PDF}")


if __name__ == "__main__":
    try:
        build()
    except (FileNotFoundError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Erreur : {error}", file=sys.stderr)
        sys.exit(1)
