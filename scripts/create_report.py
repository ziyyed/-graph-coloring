#!/usr/bin/env python3
"""Build the report exports from the authoritative LaTeX source."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "report" / "rapport_coloriage_graphes.tex"
REFERENCE_DOCX = ROOT / "report" / "rapport_reference.docx"
DELIVERABLES = ROOT / "deliverables"
DOCX = DELIVERABLES / "rapport_coloriage_graphes.docx"
PDF = DELIVERABLES / "rapport_coloriage_graphes.pdf"

LONGTABLE_SPEC = re.compile(r"\\begin\{longtable\}\[\].*?(?=\\hline)", re.DOTALL)

TABLE_WIDTHS = {
    1: (0.15, 0.28, 0.28, 0.29),
    2: (0.20, 0.40, 0.40),
    3: (0.18, 0.28, 0.26, 0.28),
    4: (0.28, 0.72),
    5: (0.18, 0.39, 0.18, 0.25),
    6: (0.27, 0.22, 0.51),
    7: (0.20, 0.24, 0.56),
    8: (0.20, 0.24, 0.56),
    9: (0.24, 0.20, 0.28, 0.28),
    10: (0.24, 0.20, 0.28, 0.28),
    11: (0.27, 0.19, 0.31, 0.23),
}

TABLE_ALIGNMENTS = {
    1: ("left", "center", "center", "center"),
    2: ("left", "left", "center"),
    3: ("left", "left", "center", "center"),
    4: ("left", "left"),
    5: ("left", "left", "center", "left"),
    6: ("left", "left", "left"),
    7: ("left", "left", "right"),
    8: ("left", "left", "right"),
    9: ("left", "center", "right", "right"),
    10: ("left", "center", "right", "right"),
    11: ("left", "left", "left", "left"),
}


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


def pandoc_friendly_tex(source: str) -> str:
    """Simplify generated longtable column specs for Pandoc's LaTeX reader.

    The arithmetic p-column widths written by Pandoc's LaTeX writer are valid
    TeX, but its LaTeX reader can mistake their numeric tokens for table data.
    The PDF still uses the untouched source; the DOCX widths are set explicitly
    after conversion.
    """

    def replace_spec(match: re.Match[str]) -> str:
        columns = len(re.findall(r"(?m)^\s*>\{", match.group(0)))
        if columns == 0:
            raise ValueError("Spécification longtable sans colonne reconnue")
        return r"\begin{longtable}{" + "l" * columns + "}"

    converted, count = LONGTABLE_SPEC.subn(replace_spec, source)
    if count != 11:
        raise ValueError(f"11 tableaux longtable attendus, {count} détectés")
    converted = re.sub(r"\\hline\s*", "", converted)
    converted, toc_count = re.subn(
        r"\\renewcommand\{\\contentsname\}\{Sommaire\}\s*\\tableofcontents",
        "\\textbf{Sommaire}\n\n[[TOC]]",
        converted,
    )
    if toc_count != 1:
        raise ValueError(f"Un sommaire LaTeX attendu, {toc_count} détecté")
    return converted


def insert_word_toc(path: Path) -> None:
    """Replace the DOCX TOC marker with an updateable Word TOC field."""
    document = Document(path)
    document.core_properties.author = "Zied Chouk, Chayma Hakouna et Wirak Jemli"
    placeholders = [p for p in document.paragraphs if p.text.strip() == "[[TOC]]"]
    if len(placeholders) != 1:
        raise ValueError(f"Un marqueur [[TOC]] attendu, {len(placeholders)} détecté")

    target = placeholders[0]
    target.text = ""
    target.style = document.styles["Normal"]
    target.paragraph_format.space_after = Pt(6)
    title = target.add_run("Sommaire")
    title.bold = True
    title.font.size = Pt(16)
    title.font.color.rgb = RGBColor(38, 54, 72)

    field_element = OxmlElement("w:p")
    target._p.addnext(field_element)
    field_paragraph = Paragraph(field_element, target._parent)
    field_paragraph.paragraph_format.space_after = Pt(8)

    def add_field_char(kind: str, *, dirty: bool = False) -> None:
        run = OxmlElement("w:r")
        field_char = OxmlElement("w:fldChar")
        field_char.set(qn("w:fldCharType"), kind)
        if dirty:
            field_char.set(qn("w:dirty"), "true")
        run.append(field_char)
        field_paragraph._p.append(run)

    add_field_char("begin", dirty=True)
    instruction_run = OxmlElement("w:r")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = ' TOC \\o "1-2" \\h \\z \\u '
    instruction_run.append(instruction)
    field_paragraph._p.append(instruction_run)
    add_field_char("separate")
    cached_run = OxmlElement("w:r")
    cached_text = OxmlElement("w:t")
    cached_text.text = "Ouvrez le document pour actualiser les pages du sommaire."
    cached_run.append(cached_text)
    field_paragraph._p.append(cached_run)
    add_field_char("end")

    settings = document.settings.element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")
    document.save(path)


def table_rows_from_latex(source: str, table_number: int) -> list[list[str]]:
    """Read plain-text body rows from a source longtable."""

    blocks = re.findall(
        r"\\begin\{longtable\}.*?\\end\{longtable\}", source, re.DOTALL
    )
    try:
        block = blocks[table_number - 1]
    except IndexError as error:
        raise ValueError(f"Tableau LaTeX {table_number} introuvable") from error
    if r"\endlastfoot" not in block:
        raise ValueError(f"Pied de tableau manquant pour le tableau {table_number}")
    body = block.split(r"\endlastfoot", 1)[1]
    rows: list[list[str]] = []
    for raw_row in re.split(r"\\\\", body):
        raw_row = raw_row.split(r"\end{longtable}", 1)[0].strip()
        raw_row = re.sub(r"\\hline", "", raw_row).strip()
        if not raw_row:
            continue
        cells = re.split(r"(?<!\\)&", raw_row)
        cleaned = [" ".join(cell.split()) for cell in cells]
        if cleaned and all(cleaned):
            rows.append(cleaned)
    return rows


def set_cell_fill(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), fill)
    shading.set(qn("w:val"), "clear")


def set_cell_margins(cell, top: int = 90, start: int = 110, bottom: int = 90, end: int = 110) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.find(qn("w:tcMar"))
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        element = margins.find(qn(f"w:{side}"))
        if element is None:
            element = OxmlElement(f"w:{side}")
            margins.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = borders.find(qn(f"w:{edge}"))
        if border is None:
            border = OxmlElement(f"w:{edge}")
            borders.append(border)
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), "263648")


def set_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    tr_pr.append(repeat)


def set_row_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def format_docx_tables(path: Path, source: str) -> None:
    document = Document(path)
    if len(document.tables) != len(TABLE_WIDTHS):
        raise ValueError(
            f"11 tableaux DOCX attendus, {len(document.tables)} générés"
        )

    # Pandoc's LaTeX reader drops leading digits in cells for the generated
    # arithmetic p-column specs. Restore these four plain-data tables from the
    # authoritative .tex source after parsing it with simplified specs.
    for number in range(7, 11):
        rows = table_rows_from_latex(source, number)
        table = document.tables[number - 1]
        if len(table.rows) != len(rows) + 1:
            raise ValueError(
                f"Tableau {number}: {len(rows)} lignes source, "
                f"{len(table.rows) - 1} lignes DOCX"
            )
        for row_index, values in enumerate(rows, start=1):
            if len(values) != len(table.rows[row_index].cells):
                raise ValueError(f"Nombre de colonnes incohérent au tableau {number}")
            for cell, value in zip(table.rows[row_index].cells, values):
                cell.text = value

    requirements = table_rows_from_latex(source, 6)
    table6 = document.tables[5]
    if len(requirements) != len(table6.rows) - 1:
        raise ValueError("Les dix exigences OpenMP ne correspondent pas au DOCX")
    for row_index, values in enumerate(requirements, start=1):
        table6.rows[row_index].cells[0].text = values[0]

    available_width = min(
        section.page_width - section.left_margin - section.right_margin
        for section in document.sections
    )
    width_twips = int(available_width / 635)
    for number, table in enumerate(document.tables, start=1):
        ratios = TABLE_WIDTHS[number]
        if len(ratios) != len(table.columns):
            raise ValueError(f"Proportions de colonnes incohérentes au tableau {number}")
        table.autofit = False
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl_pr = table._tbl.tblPr
        tbl_width = tbl_pr.find(qn("w:tblW"))
        if tbl_width is None:
            tbl_width = OxmlElement("w:tblW")
            tbl_pr.append(tbl_width)
        tbl_width.set(qn("w:w"), str(width_twips))
        tbl_width.set(qn("w:type"), "dxa")

        for col_index, (column, ratio) in enumerate(zip(table.columns, ratios)):
            col_width = int(available_width * ratio)
            column.width = Inches(col_width / 914400)
            for row_index, cell in enumerate(column.cells):
                cell.width = Inches(col_width / 914400)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                set_cell_margins(cell)
                alignments = TABLE_ALIGNMENTS[number]
                alignment = alignments[col_index]
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.space_before = Pt(0)
                    paragraph.paragraph_format.space_after = Pt(0)
                    paragraph.paragraph_format.line_spacing = 1.0
                    paragraph.alignment = {
                        "left": WD_ALIGN_PARAGRAPH.LEFT,
                        "center": WD_ALIGN_PARAGRAPH.CENTER,
                        "right": WD_ALIGN_PARAGRAPH.RIGHT,
                    }[alignment]
                    for run in paragraph.runs:
                        run.font.size = Pt(9.5)
                        if row_index == 0:
                            run.bold = True
                            run.font.color.rgb = RGBColor(255, 255, 255)

        set_table_borders(table)
        set_repeat_header(table.rows[0])
        for row_index, row in enumerate(table.rows[1:], start=1):
            for cell in row.cells:
                set_cell_fill(cell, "F2F6FA" if row_index % 2 else "FFFFFF")
            if number != 4:
                set_row_cant_split(row)
        for cell in table.rows[0].cells:
            set_cell_fill(cell, "1F4E78")

    for paragraph in document.paragraphs:
        if re.match(r"^Tableau\s+\d+\s*:", paragraph.text.strip()):
            paragraph.paragraph_format.keep_with_next = True
            # The smaller LaTeX table 10 can share its PDF page with table 9.
            # In the wider, padded DOCX style, start it on a fresh page so the
            # complete table and its header remain together.
            if re.match(r"^Tableau\s+10\s*:", paragraph.text.strip()):
                paragraph.paragraph_format.page_break_before = True

    document.save(path)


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
        docx_source = work / "rapport_docx_source.tex"
        latex_source = SOURCE.read_text(encoding="utf-8-sig")
        docx_source.write_text(pandoc_friendly_tex(latex_source), encoding="utf-8")
        pdf_dir = work / "latex"
        pdf_dir.mkdir()

        resource_path = os.pathsep.join((str(ROOT), str(SOURCE.parent)))
        pandoc_command = [
            pandoc,
            str(docx_source),
            "--from=latex",
            "--to=docx",
            f"--resource-path={resource_path}",
        ]
        # Use a stable styles-only template; never reuse the image-heavy export.
        if REFERENCE_DOCX.is_file():
            pandoc_command.append(f"--reference-doc={REFERENCE_DOCX}")
        pandoc_command.extend((f"--output={docx_temp}",))
        subprocess.run(pandoc_command, cwd=ROOT, check=True)
        insert_word_toc(docx_temp)
        format_docx_tables(docx_temp, latex_source)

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
