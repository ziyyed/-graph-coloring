#!/usr/bin/env python3
"""Build the French project report from the reproducible measurements."""

from __future__ import annotations

import csv
import json
import os
import platform
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
OUT = ROOT / "deliverables" / "rapport_coloriage_graphes.docx"
PALETTE = {1: "#0B7A75", 2: "#D77A46", 3: "#5A9B75", 4: "#8B6AAE", 5: "#C14953", 6: "#4D7C8A"}
TABLE_NUMBER = 0


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "5")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "D9D9D9")


def style_table(table, header=True) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    set_table_borders(table)
    for row_index, row in enumerate(table.rows):
        if row_index == 0 and header:
            tr_pr = row._tr.get_or_add_trPr()
            repeat = OxmlElement("w:tblHeader")
            repeat.set(qn("w:val"), "true")
            tr_pr.append(repeat)
        for cell in row.cells:
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.paragraph_format.space_before = Pt(2)
                for run in paragraph.runs:
                    run.font.name = "Aptos"
                    run.font.size = Pt(8.5)
            if row_index == 0 and header:
                set_cell_shading(cell, "263648")
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.color.rgb = RGBColor(255, 255, 255)
                        run.bold = True
            elif row_index % 2 == 0:
                set_cell_shading(cell, "F2F6F8")


def add_table(doc: Document, headers: list[str], rows: list[list[str]], caption: str, widths=None):
    global TABLE_NUMBER
    TABLE_NUMBER += 1
    caption_paragraph = doc.add_paragraph()
    caption_paragraph.paragraph_format.keep_with_next = True
    caption_paragraph.paragraph_format.space_before = Pt(8)
    caption_paragraph.paragraph_format.space_after = Pt(3)
    caption_run = caption_paragraph.add_run(f"Tableau {TABLE_NUMBER} : {caption}")
    caption_run.bold = True
    caption_run.font.size = Pt(9)
    caption_run.font.color.rgb = RGBColor(38, 54, 72)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, value in zip(table.rows[0].cells, headers):
        cell.text = value
    for values in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, values):
            cell.text = str(value)
    if widths:
        for row in table.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = Cm(width)
    style_table(table)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_page_field(paragraph) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(9)
    p.paragraph_format.keep_together = True
    run = p.add_run(text)
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(80, 90, 100)


def add_color_legend(doc: Document, entries: list[tuple[int, str]]) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.keep_with_next = True
    for index, (color_number, label) in enumerate(entries):
        if index:
            paragraph.add_run("     ")
        swatch = paragraph.add_run("■ ")
        swatch.font.name = "Arial"
        swatch.font.size = Pt(10)
        swatch.font.color.rgb = RGBColor.from_string(PALETTE[color_number].lstrip("#"))
        run = paragraph.add_run(label)
        run.font.size = Pt(8.5)


def add_figure(doc: Document, path: Path, caption: str, width=6.1, legend=None) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Inches(width))
    if legend:
        add_color_legend(doc, legend)
    add_caption(doc, caption)


def add_code_block(doc: Document, text: str, size=8.5) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.keep_together = True
    paragraph.paragraph_format.space_after = Pt(7)
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(size)


def add_table_of_contents(doc: Document) -> None:
    doc.add_page_break()
    doc.add_heading("Table des matières", level=1)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = ' TOC \\o "1-3" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "Actualiser la table des matières dans Word si elle ne s'affiche pas."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instruction, separate, placeholder, end])
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    doc.settings.element.append(update_fields)
    doc.add_page_break()


def format_seconds(value: float) -> str:
    if value < 0.001:
        return f"{value * 1_000_000:.1f}".replace(".", ",") + " µs"
    if value < 1:
        return f"{value * 1000:.2f}".replace(".", ",") + " ms"
    return f"{value:.3f}".replace(".", ",") + " s"


def format_decimal(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def format_mean_and_stdev(row: dict) -> str:
    mean = float(row.get("mean_seconds", 0) or 0)
    stdev = float(row.get("stdev_seconds", 0) or 0)
    return f"{format_seconds(mean)} ± {format_seconds(stdev)}"


def rows_for_graph(summary: list[dict], graph: str) -> dict[tuple[str, int], dict]:
    return {(row["mode"], int(row["threads"])): row for row in summary if row["graph"] == graph}


def add_performance_table(doc: Document, summary: list[dict], family: str) -> None:
    subset = [row for row in summary if row["family"] == family]
    names = sorted({row["graph"] for row in subset}, key=lambda name: int("".join(ch for ch in name if ch.isdigit())))
    rows = []
    for name in names:
        by_key = rows_for_graph(subset, name)
        mode_seq = "greedy-seq" if family == "greedy" else "exact-seq"
        mode_omp = "greedy-omp" if family == "greedy" else "exact-omp"
        seq = by_key.get((mode_seq, 1), {})
        quality = str(seq.get("chromatic_number", ""))
        rows.append([name, str(seq.get("vertices", "")), "Séquentiel", format_mean_and_stdev(seq), "1,00", "1,00", quality])
        for p in (1, 2, 4, 8):
            row = by_key.get((mode_omp, p), {})
            if row:
                config = f"OpenMP, p={p}"
                time_text = format_mean_and_stdev(row)
                s_text = format_decimal(float(row["speedup_vs_sequential"]))
                e_text = format_decimal(float(row["efficiency"]))
            else:
                config, time_text, s_text, e_text = f"OpenMP, p={p}", "n. m.", "n. m.", "n. m."
            rows.append([name, str(seq.get("vertices", "")), config, time_text, s_text, e_text, quality])
    quality_label = "K_glouton" if family == "greedy" else "χ(G)"
    title = ("Temps, speedup et efficacité du glouton (moyenne ± écart-type sur 5 mesures)"
             if family == "greedy" else
             "Temps, speedup et efficacité du backtracking exact (moyenne ± écart-type sur 5 mesures)")
    add_table(doc,
        ["Graphe", "n", "Configuration", "Temps moyen ± σ", "S(p)", "E(p)", quality_label],
        rows,
        caption=title,
        widths=[1.7, 0.8, 2.4, 3.4, 1.2, 1.2, 1.6])


def add_summary_text(doc: Document, summary: list[dict], family: str) -> None:
    mode_seq = "greedy-seq" if family == "greedy" else "exact-seq"
    mode_omp = "greedy-omp" if family == "greedy" else "exact-omp"
    subset = [row for row in summary if row["family"] == family]
    largest = max(subset, key=lambda row: int(row["vertices"]))
    n = largest["graph"]
    by_key = rows_for_graph(subset, n)
    base = float(by_key[(mode_seq, 1)]["mean_seconds"])
    speedups = []
    for p in (2, 4, 8):
        row = by_key.get((mode_omp, p))
        if row:
            speedups.append(f"p={p} : S={format_decimal(float(row['speedup_vs_sequential']))}, E={format_decimal(float(row['efficiency']))}")
    detail = "; ".join(speedups) if speedups else "aucune configuration parallèle mesurée"
    if family == "greedy":
        conclusion = (f"Sur {n}, le glouton séquentiel prend {format_seconds(base)}. "
                      f"Les accélérations et efficacités calculées sont {detail}. "
                      "Le tableau partagé des couleurs interdites impose des opérations atomiques et des barrières à chaque sommet.")
    else:
        best = max(subset, key=lambda row: float(row["speedup_vs_sequential"]))
        conclusion = (f"Sur {n}, le solveur exact séquentiel prend {format_seconds(base)}. "
                      f"Les accélérations et efficacités calculées sont {detail}. "
                      f"Le meilleur speedup observé est {format_decimal(float(best['speedup_vs_sequential']))} sur {best['graph']} avec {best['threads']} threads. "
                      "Le travail varie selon les préfixes et le drapeau d'arrêt peut laisser certaines tâches sans travail utile.")
    doc.add_paragraph(conclusion)


def build_report() -> None:
    global TABLE_NUMBER
    TABLE_NUMBER = 0
    RESULTS.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)

    summary = read_csv(RESULTS / "performance_summary.csv")
    raw = read_csv(RESULTS / "raw_measurements.csv")
    exact_selection = json.loads((RESULTS / "exact_selection.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data" / "generated" / "manifest.json").read_text(encoding="utf-8"))
    lookup = {(row["family"], row["graph"], row["mode"], int(row["threads"])): row for row in summary}

    def result(family: str, graph: str, mode: str, threads: int) -> dict:
        return lookup.get((family, graph, mode, threads), {})

    def performance_rows(family: str, names: list[str]) -> list[list[str]]:
        baseline = "greedy-seq" if family == "greedy" else "exact-seq"
        parallel = "greedy-omp" if family == "greedy" else "exact-omp"
        rows = []
        for name in names:
            row = result(family, name, baseline, 1)
            metrics = [name]
            for threads in (2, 4, 8):
                omp = result(family, name, parallel, threads)
                metrics.append(format_decimal(float(omp["speedup_vs_sequential"])) if omp else "n. m.")
            for threads in (2, 4, 8):
                omp = result(family, name, parallel, threads)
                metrics.append(format_decimal(float(omp["efficiency"])) if omp else "n. m.")
            rows.append(metrics)
        return rows

    exact_names = [item["name"] for item in exact_selection]
    greedy_names = sorted(
        {row["graph"] for row in summary if row["family"] == "greedy"},
        key=lambda name: int("".join(ch for ch in name if ch.isdigit())),
    )
    expected_figures = [
        "cycle5_colore.png", "exam_schedule.png", "arbre_backtracking_c5_k2.png",
        "temps_threads_greedy.png", "speedup_greedy.png", "efficacite_greedy.png",
        "temps_threads_exact.png", "speedup_exact.png", "efficacite_exact.png",
        "taille_greedy.png", "taille_exact.png", "gantt_2threads.png", "gantt_4threads.png",
    ]
    missing = [name for name in expected_figures if not (FIGURES / name).is_file()]
    if missing:
        raise RuntimeError("Figures manquantes : " + ", ".join(missing) + ". Lancez scripts/plot_results.py.")

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.9)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.15)
    section.right_margin = Cm(2.15)
    section.header_distance = Cm(0.75)
    section.footer_distance = Cm(0.75)

    normal = doc.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(34, 43, 52)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12
    for style_name, size in (("Title", 25), ("Heading 1", 16), ("Heading 2", 12.5), ("Heading 3", 10.5)):
        style = doc.styles[style_name]
        style.font.name = "Aptos Display" if style_name != "Heading 3" else "Aptos"
        style.font.size = Pt(size)
        style.font.bold = style_name != "Title"
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.space_before = Pt(12 if style_name != "Title" else 0)
        style.paragraph_format.space_after = Pt(5)

    title_style = doc.styles["Title"]._element.find(qn("w:pPr"))
    if title_style is not None:
        border = title_style.find(qn("w:pBdr"))
        if border is not None:
            title_style.remove(border)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Coloriage de graphes  |  ")
    add_page_field(footer)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(62)
    p.add_run("Institut Supérieur d'Informatique de Mahdia").bold = True
    p = doc.add_paragraph(style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(34)
    p.add_run("Le coloriage de graphes")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Algorithmes séquentiels et parallélisation OpenMP")
    run.font.size = Pt(15)
    run.font.color.rgb = RGBColor(50, 64, 78)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(30)
    p.add_run(
        "Complexité algorithmique  |  Calcul parallèle et distribué\n\n"
        "Zied Chouk, Chayma Hakouna et Wirak\n\n"
        "Année universitaire 2026-2027\nMahdia, 29 novembre 2026\n\n"
        "Implémentation en C11 et OpenMP"
    )
    doc.add_page_break()

    doc.add_heading("Résumé", level=1)
    doc.add_paragraph(
        "Nous étudions deux façons de colorier un graphe : l'algorithme glouton, qui construit rapidement une solution valide, "
        "et le backtracking, qui teste les nombres de couleurs dans l'ordre croissant afin de trouver le minimum. "
        "Les quatre versions C comparées sont séquentielles ou parallèles avec OpenMP. Les mesures montrent que la répartition "
        "des voisins suffit rarement à compenser les synchronisations du glouton, tandis que les tâches du backtracking réduisent "
        "le temps sur plusieurs instances exactes."
    )
    doc.add_heading("Sommaire", level=1)
    for item in (
        "1. Définitions et notions fondamentales", "2. Présentation du problème", "3. Exemple simple",
        "4. Exemple réel d’application", "5. Démarche de résolution", "6. Algorithme et pseudo-code",
        "7. Analyse détaillée de la complexité", "8. Implémentation séquentielle en C",
        "9. Parallélisation du coloriage de graphes avec OpenMP",
        "10. Étude expérimentale et analyse des performances", "11. Conclusion",
    ):
        doc.add_paragraph(item, style="List Bullet")
    doc.add_page_break()

    doc.add_heading("1. Définitions et notions fondamentales", level=1)
    doc.add_paragraph(
        "Un graphe non orienté est un couple G=(V,E). V est l'ensemble des sommets et E l'ensemble des arêtes, "
        "chaque arête reliant deux sommets sans distinguer de sens. Deux sommets reliés par une arête sont adjacents. "
        "Dans ce projet, un sommet représente un objet à planifier et une arête une incompatibilité entre deux objets."
    )
    doc.add_paragraph(
        "Une couleur est une étiquette attribuée à un sommet. Un coloriage est une affectation d'une couleur à chacun des sommets. "
        "Il est propre si les deux extrémités de toute arête reçoivent des couleurs différentes. Un coloriage valide respecte cette "
        "condition. Un coloriage optimal est un coloriage valide qui utilise le minimum de couleurs. Ce minimum est le nombre chromatique, noté χ(G)."
    )
    doc.add_paragraph(
        "Un graphe complet relie chaque paire distincte de sommets. Le degré d(v) d'un sommet v est le nombre de ses voisins; "
        "le degré maximal Δ(G)=max d(v) est le plus grand degré du graphe. Un graphe complet à n sommets a d(v)=n−1 pour chaque sommet "
        "et son nombre chromatique vaut n."
    )

    doc.add_heading("2. Présentation du problème", level=1)
    doc.add_paragraph(
        "Le coloriage consiste à attribuer des couleurs aux sommets pour respecter toutes les arêtes, puis à réduire autant que possible "
        "le nombre de couleurs utilisées. La version de décision demande, pour une valeur K donnée, s'il existe un coloriage propre avec au plus K couleurs. "
        "Pour K≥3, cette décision est NP-complète. Déterminer χ(G) est le problème d'optimisation associé et reste NP-difficile en général."
    )
    doc.add_paragraph(
        "Les deux questions n'ont pas le même résultat attendu. Le test à K couleurs renvoie oui avec un témoin valide, ou non après avoir "
        "épuisé les affectations possibles. La recherche de χ(G) recommence ces tests pour K=1,2,… et s'arrête au premier succès. Une heuristique "
        "comme le glouton fournit une coloration valide et une borne supérieure; elle ne prouve pas que cette borne est minimale."
    )
    doc.add_paragraph(
        "Le problème est difficile parce qu'une décision de couleur restreint les choix des sommets suivants. Le backtracking peut devoir examiner "
        "un grand nombre de combinaisons avant de trouver une solution ou de prouver qu'aucune n'existe."
    )

    doc.add_page_break()
    doc.add_heading("3. Exemple simple", level=1)
    doc.add_paragraph(
        "Nous prenons le cycle impair C₅. Ses sommets sont V={v₁,v₂,v₃,v₄,v₅} et ses arêtes sont "
        "E={(v₁,v₂),(v₂,v₃),(v₃,v₄),(v₄,v₅),(v₅,v₁)}."
    )
    add_figure(doc, FIGURES / "cycle5_colore.png", "C₅ colorié avec trois couleurs.", 5.0)
    add_table(doc, ["Arête", "Couleur du premier sommet", "Couleur du second", "Vérification"], [
        ["(v₁,v₂)", "1", "2", "Valide"], ["(v₂,v₃)", "2", "1", "Valide"],
        ["(v₃,v₄)", "1", "2", "Valide"], ["(v₄,v₅)", "2", "3", "Valide"],
        ["(v₅,v₁)", "3", "1", "Valide"],
    ], caption="Contrôle de chaque arête pour la coloration (1,2,1,2,3)")
    doc.add_paragraph(
        "La coloration (1,2,1,2,3) est propre et utilise trois couleurs. Une couleur ne suffit pas puisqu'il existe des arêtes. Deux couleurs ne suffisent pas non plus : "
        "en parcourant un cycle avec deux couleurs, on doit alterner, et le retour au premier sommet d'un cycle impair crée un conflit. Trois couleurs sont donc nécessaires et suffisantes, d'où χ(C₅)=3."
    )

    doc.add_page_break()
    doc.add_heading("4. Exemple réel d’application", level=1)
    doc.add_paragraph(
        "Pour planifier des examens, nous créons un sommet par examen. Une arête relie deux examens qui partagent au moins un étudiant; "
        "ils ne peuvent donc pas se dérouler au même créneau. Une couleur représente un créneau."
    )
    add_table(doc, ["Sommet", "Examen", "Créneau"], [
        ["v₁", "Algorithmique", "1"], ["v₂", "Bases de données", "2"],
        ["v₃", "Systèmes d'exploitation", "3"], ["v₄", "Mathématiques", "1"],
        ["v₅", "Réseaux", "1"], ["v₆", "Intelligence artificielle", "2"],
    ], caption="Exemple de six examens et des créneaux proposés")
    doc.add_paragraph(
        "Dans l'exemple, les conflits sont (Algorithmique, Bases de données), (Algorithmique, Systèmes), "
        "(Bases de données, Systèmes), (Bases de données, Mathématiques), (Systèmes, Réseaux), "
        "(Mathématiques, Intelligence artificielle) et (Réseaux, Intelligence artificielle)."
    )
    add_figure(doc, FIGURES / "exam_schedule.png", "Graphe de conflits des examens et créneaux attribués.", 5.0)
    doc.add_paragraph(
        "Les trois créneaux regroupent respectivement Algorithmique, Mathématiques et Réseaux; Bases de données et Intelligence artificielle; "
        "puis Systèmes d'exploitation. Aucune paire en conflit ne partage de créneau. La solution décrit un horaire compatible avec ces conflits; "
        "elle ne tient pas compte des disponibilités des étudiants ni de la capacité des salles."
    )

    doc.add_page_break()
    doc.add_heading("5. Démarche de résolution", level=1)
    steps = [
        "Modéliser le problème réel sous forme de graphe.",
        "Identifier les sommets et les contraintes entre les sommets.",
        "Choisir une méthode de coloriage.",
        "Appliquer la méthode au graphe étudié.",
        "Vérifier la validité du coloriage.",
        "Évaluer le nombre de couleurs utilisées.",
        "Discuter de la qualité de la solution et de ses limites.",
    ]
    for index, step in enumerate(steps, start=1):
        doc.add_paragraph(f"{index}. {step}")
    doc.add_paragraph(
        "Pour l'exemple des examens, les examens sont les sommets et les étudiants communs déterminent les arêtes. Le glouton donne rapidement un horaire valide; "
        "le backtracking peut ensuite vérifier si moins de créneaux suffisent. Le contrôle porte sur chaque arête, et la qualité se mesure au nombre de créneaux."
    )

    doc.add_heading("6. Algorithme et pseudo-code", level=1)
    doc.add_heading("6.1 Principe glouton", level=2)
    doc.add_paragraph(
        "Le glouton parcourt les sommets dans un ordre fixé. Pour chacun, il marque les couleurs déjà portées par ses voisins coloriés, puis choisit la plus petite couleur qui reste libre. "
        "La décision est locale : elle ne revient pas sur un sommet déjà traité."
    )
    greedy_code = (
        "Entrées : matrice A, n, ordre des sommets\n"
        "Sorties : tableau couleur, nombre q de couleurs utilisées\n"
        "Initialiser couleur[v] à 0 pour tout sommet v\n"
        "Pour chaque sommet v dans l'ordre choisi :\n"
        "    Initialiser interdit[1..n] à faux\n"
        "    Pour chaque sommet u :\n"
        "        Si A[v,u]=1 et couleur[u]>0, marquer interdit[couleur[u]]\n"
        "    Choisir la plus petite couleur c≥1 telle que interdit[c]=faux\n"
        "    couleur[v] ← c\n"
        "Retourner couleur et max(couleur)\n"
        "Validité : chaque sommet évite les couleurs de ses voisins déjà coloriés."
    )
    add_code_block(doc, greedy_code, size=8.4)
    doc.add_paragraph(
        "À la fin, chaque arête est examinée lorsque son second sommet dans l'ordre est traité. Ce sommet évite alors la couleur de l'autre extrémité, ce qui garantit une coloration propre."
    )

    doc.add_heading("6.2 Principe exact par backtracking", level=2)
    doc.add_paragraph(
        "Pour une valeur K, le solveur essaie les couleurs possibles du sommet courant. Il descend dans la récursion si la couleur ne crée pas de conflit. "
        "Si tous les choix échouent, il remet le sommet à zéro et revient au sommet précédent."
    )
    exact_code = (
        "Entrées : matrice A, n, nombre K\n"
        "Sorties : vrai et un tableau couleur, ou faux\n"
        "COLORIER(v) :\n"
        "    Si v=n, retourner vrai\n"
        "    Pour c de 1 à K :\n"
        "        Si aucun voisin déjà colorié de v ne porte c :\n"
        "            couleur[v] ← c\n"
        "            Si COLORIER(v+1), retourner vrai\n"
        "            couleur[v] ← 0  // retour en arrière\n"
        "    Retourner faux\n"
        "Validité : la couleur est testée contre toute la ligne A[v,*] avant l'appel récursif."
    )
    add_code_block(doc, exact_code, size=8.4)
    doc.add_paragraph(
        "La fonction de vérification parcourt les voisins du sommet et refuse une couleur déjà utilisée par l'un d'eux. Le retour en arrière se produit lorsque toutes les couleurs testées conduisent à un conflit ou à un échec plus profond."
    )
    doc.add_heading("6.3 Arbre de recherche et trace sur C₅", level=2)
    doc.add_paragraph(
        "Un nœud est une affectation partielle, une branche ajoute le choix d'une couleur pour un sommet et une feuille représente soit une coloration complète, soit une impasse. Une branche est poursuivie tant que l'affectation reste valide; elle est abandonnée quand aucune couleur ne convient."
    )
    add_figure(doc, FIGURES / "arbre_backtracking_c5_k2.png", "Les deux choix initiaux échouent pour K=2 sur C₅.", 5.9)
    add_table(doc, ["Test", "Trace", "Résultat"], [
        ["K=1", "v₁=1; v₂ adjacent à v₁ ne peut prendre 1", "Échec"],
        ["K=2, branche 1", "1,2,1,2; v₅ touche v₁=1 et v₄=2", "Retour arrière, puis échec"],
        ["K=2, branche 2", "2,1,2,1; v₅ touche v₁=2 et v₄=1", "Retour arrière, puis échec"],
        ["K=3", "(1,2,1,2,3)", "Coloration valide"],
    ], caption="Trace du backtracking sur le cycle C₅")
    doc.add_paragraph(
        "Une méthode heuristique choisit sans explorer tous les cas et peut manquer l'optimum; une méthode exacte examine assez de branches pour répondre correctement à la question posée. "
        "Le glouton dépend de l'ordre des sommets : un choix local peut réduire les options ultérieures. La difficulté du problème vient de l'arbre de combinaisons, qui peut croître exponentiellement."
    )
    doc.add_heading("6.4 Rôle de la fonction de validité", level=2)
    doc.add_paragraph(
        "La fonction de validité vérifie, pour un sommet et une couleur proposés, toutes les cases de sa ligne dans la matrice. Elle accepte la couleur si aucun voisin déjà colorié ne l'utilise; elle évite ainsi de développer une branche qui viole une arête."
    )
    doc.add_heading("6.5 Situations de retour en arrière", level=2)
    doc.add_paragraph(
        "Le solveur revient en arrière lorsque le sommet courant ne peut recevoir aucune couleur, ou lorsque les affectations qu'il a choisies conduisent plus loin à une impasse. Il efface alors la couleur du dernier sommet et reprend l'essai suivant."
    )
    doc.add_heading("6.6 Méthode heuristique et méthode exacte", level=2)
    doc.add_paragraph(
        "Une heuristique fait un choix rapide sans explorer toutes les possibilités et ne garantit pas le minimum. Une méthode exacte explore les choix nécessaires pour prouver qu'une solution existe ou qu'aucune solution plus petite n'existe."
    )
    doc.add_heading("6.7 Pourquoi le glouton n'est pas toujours optimal", level=2)
    doc.add_paragraph(
        "Le glouton ne considère que les couleurs de voisins déjà traités. Un choix local peut fermer des options pour la suite; l'ordre des sommets peut donc changer le nombre de couleurs obtenu. Il ne revient pas modifier ce choix."
    )
    doc.add_heading("6.8 Pourquoi le coloriage est difficile", level=2)
    doc.add_paragraph(
        "Pour K≥3, la décision est NP-complète. L'arbre du backtracking peut contenir jusqu'à K choix pour chacun des n sommets, et déterminer χ(G) répète les tests pour plusieurs valeurs de K. Le nombre de cas à examiner croît exponentiellement dans le pire cas."
    )

    doc.add_heading("7. Analyse détaillée de la complexité", level=1)
    doc.add_paragraph(
        "Nous notons n=|V| le nombre de sommets et m=|E| le nombre d'arêtes. La matrice d'adjacence comporte n² cases et occupe Θ(n²) espace. "
        "Le coût ci-dessous inclut le balayage des lignes de la matrice réalisé par le programme."
    )
    add_table(doc, ["Méthode", "Meilleur cas", "Cas moyen", "Pire cas", "Espace auxiliaire"], [
        ["Glouton", "Θ(n²)", "Θ(n²)", "Θ(n²)", "Θ(n)"],
        ["Décision à K couleurs", "Θ(n) si conflit immédiat; Θ(n²) pour une solution", "Θ(n·B̄), B̄ = essais moyens observés", "O(nKⁿ), K≥2", "Θ(n) + pile Θ(n)"],
        ["Recherche de χ(G)", "Θ(n²) si χ=1", "Somme des temps moyens des tests successifs", "O(n∑ₖ₌₁^χ kⁿ)", "Θ(n) + pile Θ(n)"],
        ["Backtracking OpenMP", "Dépend des branches explorées", "Mesuré sur les instances retenues", "Ordre exponentiel, plus coûts OpenMP", "O(nQ), Q≤8192 tâches"],
    ], caption="Temps et espace sous représentation par matrice d'adjacence", widths=[3.1, 3.0, 3.8, 3.2, 3.0])
    doc.add_paragraph(
        "Le glouton initialise n couleurs, puis balaie n entrées pour chaque sommet afin de repérer les couleurs interdites et de choisir une couleur. Le nombre de marques dans interdit ne dépasse pas n. Le terme dominant est donc n balayages de n cases, soit Θ(n²), indépendamment de m."
    )
    doc.add_paragraph(
        "Pour un test à K couleurs, chaque affectation valide ajoute un niveau à l'arbre. Il y a au plus K choix par niveau et n niveaux; une vérification de couleur lit jusqu'à n entrées de la matrice. Le nombre maximal de candidats est de l'ordre de Kⁿ, d'où O(nKⁿ) pour K≥2. Un conflit détecté dès les premières affectations peut arrêter le calcul en Θ(n); si une solution est construite, les n niveaux et leurs balayages peuvent coûter Θ(n²)."
    )
    doc.add_paragraph(
        "Il n'existe pas de moyenne unique sans préciser une distribution de graphes. Pour une famille donnée, si B̄ désigne le nombre moyen de candidats examinés, le coût moyen est Θ(n·B̄); les temps expérimentaux plus loin décrivent les instances générées et ne constituent pas une borne générale."
    )
    doc.add_paragraph(
        "La recherche du nombre chromatique lance les tests de K=1 jusqu'au premier K faisable. Son pire cas est O(n∑ₖ₌₁^χ(G) kⁿ), dominé par O(nχ(G)ⁿ). La matrice occupe Θ(n²) espace; tableaux de couleurs et interdit occupent Θ(n), et la récursion une pile de profondeur n. Les tâches parallèles utilisent des copies de Θ(n) couleurs, avec un budget plafonné à 8192 tâches."
    )

    doc.add_heading("8. Implémentation séquentielle en C", level=1)
    doc.add_paragraph(
        "Le programme lit une matrice d'adjacence carrée, vérifie sa symétrie et initialise le tableau des couleurs à zéro. Le mode glouton parcourt les sommets dans l'ordre des lignes, examine les voisins et affecte la première couleur disponible. Le mode exact teste K à partir de 1, explore récursivement les affectations et annule chaque choix après un échec."
    )
    doc.add_heading("8.1 Algorithme glouton", level=2)
    doc.add_paragraph(
        "La fonction de coloriage reçoit la matrice et renvoie un tableau de couleurs ainsi que le nombre utilisé. La matrice reste la représentation du graphe; un tableau de couleurs et un tableau de marques suffisent pour suivre les choix en cours."
    )
    doc.add_heading("8.2 Algorithme exact par backtracking", level=2)
    doc.add_paragraph(
        "Le programme sépare le test de décision à K couleurs de la recherche du minimum. La fonction récursive n'accepte une couleur que si aucun voisin ne la porte. La recherche de χ(G) s'arrête au premier K accepté; ce K est minimal parce que tous les nombres plus petits ont échoué."
    )
    doc.add_paragraph(
        "Sans option de formatage, le terminal affiche la coloration, le nombre de couleurs et le temps d'exécution. Le mode exact affiche également χ(G); le mode glouton indique le nombre obtenu par l'heuristique. L'option facultative --json sert aux scripts de mesure."
    )
    add_code_block(doc,
        "Coloration obtenue : v1=1, v2=2, v3=1, v4=2, v5=3\n"
        "Nombre de couleurs utilisées : 3\n"
        "Nombre chromatique χ(G) = 3\n"
        "Temps d'exécution : 0,000123 s", size=8.7)
    doc.add_paragraph(
        "Le code source se trouve dans src/coloring.c. Il comprend les modes greedy-seq et exact-seq ainsi que leurs variantes OpenMP, le contrôle final de validité et l'affichage de la solution."
    )

    doc.add_heading("9. Parallélisation du coloriage de graphes avec OpenMP", level=1)
    doc.add_heading("9.1 Parallélisation de l'algorithme glouton", level=2)
    doc.add_heading("9.1.1 Analyse de l'algorithme séquentiel", level=3)
    doc.add_paragraph(
        "Le glouton traite les sommets dans l'ordre, marque les couleurs de leurs voisins déjà coloriés et choisit la première couleur libre. La couleur de v dépend donc des décisions prises sur ses voisins précédents."
    )
    doc.add_heading("9.1.2 Étude du parallélisme", level=3)
    doc.add_paragraph(
        "Une boucle parallèle sur tous les sommets peut lire des couleurs encore inconnues et affecter simultanément deux sommets adjacents de la même couleur. Elle ne respecte plus la dépendance de l'algorithme séquentiel. Nous conservons donc l'ordre externe et répartissons uniquement l'examen des n colonnes de la ligne courante."
    )
    doc.add_paragraph(
        "Le graphe et les tableaux colors, forbidden, used et n sont partagés. Les indices de boucle et variables locales sont privés à chaque thread. Les voisins d'une ligne sont indépendants à examiner; plusieurs threads peuvent toutefois marquer la même couleur interdite, d'où l'écriture atomique. Cette stratégie réduit peu le temps lorsque le coût des barrières et des écritures atomiques dépasse celui du balayage."
    )
    doc.add_heading("9.1.3 Implémentation OpenMP", level=3)
    omp_greedy = (
        "/* Graphe, couleurs et marques sont partagés pendant un sommet. */\n"
        "#pragma omp parallel num_threads(threads) shared(colors, forbidden, used, graph, n)\n"
        "pour v dans l'ordre séquentiel :\n"
        "    #pragma omp single  // un thread efface les marques\n"
        "        forbidden[1..n] ← faux\n"
        "    #pragma omp for schedule(static)  // répartit les voisins de v\n"
        "        pour u=0..n−1 : si A[v,u] et colors[u]>0 :\n"
        "            #pragma omp atomic write  // protège la marque partagée\n"
        "                forbidden[colors[u]] ← vrai\n"
        "    #pragma omp single  // choisit la couleur après la barrière du for\n"
        "        colors[v] ← première couleur libre"
    )
    add_code_block(doc, omp_greedy, size=8.0)
    doc.add_paragraph(
        "Le single d'initialisation évite plusieurs effacements concurrents. La barrière implicite après omp for attend toutes les marques avant le choix; "
        "la barrière de single empêche le sommet suivant de commencer trop tôt. Le programme commente chaque directive et ses clauses shared ou firstprivate."
    )
    doc.add_heading("9.1.4 Vérification de la correction", level=3)
    doc.add_paragraph(
        "Comme l'ordre des sommets et la règle de première couleur restent identiques, la version OpenMP doit produire la même affectation que le glouton séquentiel. Les deux tableaux sont aussi contrôlés contre chaque arête. Les tests du projet comparent les sorties JSON des deux modes sur des graphes de référence."
    )

    doc.add_heading("9.2 Parallélisation du coloriage exact par Backtracking", level=2)
    doc.add_heading("9.2.1 Étude de l'algorithme et du parallélisme", level=3)
    doc.add_paragraph(
        "À un niveau de l'arbre, le solveur a affecté les sommets précédents; chaque couleur admissible pour le sommet courant ouvre une branche. Une feuille correspond à une coloration complète ou à une branche sans choix possible. Les branches peuvent être explorées en parallèle si chacune reçoit une copie indépendante du tableau de couleurs."
    )
    doc.add_paragraph(
        "Toutes les tâches lisent la même matrice. Elles disposent chacune de leur tableau de couleurs; elles partagent l'état du solveur, le compteur de tâches et l'espace réservé à la première solution. critical protège les mises à jour du compteur et la copie; atomic protège le drapeau de solution. taskwait attend la fin des tâches enfants, tandis que critical et atomic protègent les accès concurrents. Ces mécanismes ont des rôles distincts."
    )
    doc.add_paragraph(
        "Augmenter la profondeur de création expose davantage de branches, mais multiplie les créations de tâches et les copies de tableaux. Une profondeur faible garde le coût réduit, au prix d'un parallélisme limité. Le programme limite la profondeur à 1..4 et plafonne les tâches à 8192; au-delà du budget, il poursuit la branche sur le thread courant."
    )
    doc.add_heading("9.2.2 Implémentation parallèle avec OpenMP", level=3)
    task_requirements = [
        ["1", "parallel", "Crée l'équipe de threads pour la recherche."],
        ["2", "single", "Un seul thread démarre la racine."],
        ["3", "task", "Répartit les branches de couleur."],
        ["4", "Copie du tableau", "Chaque branche reçoit sa propre allocation et une copie de colors."],
        ["5", "Récursion", "Chaque tâche poursuit le backtracking à partir du sommet suivant."],
        ["6", "Profondeur et budget", "La profondeur est bornée; le nombre de tâches est plafonné."],
        ["7", "critical et atomic", "Protègent le compteur, le drapeau et la copie du résultat."],
        ["8", "taskwait et barrières", "Attend les tâches enfants et ordonne les étapes nécessaires."],
        ["9", "Affichage", "Le mode exact affiche une coloration valide et χ(G)."],
        ["10", "Commentaires", "Les directives et les clauses de partage sont justifiées en français dans src/coloring.c."],
    ]
    add_table(doc, ["Exigence", "Mécanisme", "Réalisation"], task_requirements,
              caption="Vérification des dix exigences OpenMP de la section 9.2.2", widths=[1.5, 3.2, 10.5])
    doc.add_heading("9.2.3 Recherche du nombre chromatique", level=3)
    doc.add_paragraph(
        "Le solveur teste K=1,2,… jusqu'à obtenir une coloration valide. À valeur K fixée, il arrête les branches restantes dès qu'une solution est publiée; critical garantit une seule copie complète dans le résultat partagé et atomic signale l'arrêt. taskwait termine les enfants avant de quitter la recherche."
    )
    doc.add_paragraph(
        "Le premier K accepté est minimal : le test exact a déjà rejeté chaque valeur plus petite. Une coloration trouvée pour un K arbitraire ne suffirait pas à prouver l'optimalité; la preuve vient des échecs précédents et de la validité du témoin."
    )

    doc.add_heading("10. Étude expérimentale et analyse des performances", level=1)
    doc.add_heading("10.1 Mesure des temps d'exécution", level=2)
    doc.add_paragraph(
        "Les graphes exacts sont des préfixes déterministes d'une même instance aléatoire, de densité cible 0,45. G1 à G4 désignent respectivement G20, G24, G30 et G36. Les graphes gloutons couvrent n=1 000 à 12 000, avec une densité cible de 0,10. Chaque configuration comprend un échauffement et cinq répétitions; les mesures de chaque résolution sont conservées dans results/raw_measurements.csv."
    )
    exact_time_rows = []
    for index, name in enumerate(exact_names, start=1):
        seq = result("exact", name, "exact-seq", 1)
        n = seq.get("vertices", "")
        exact_time_rows.append([
            f"G{index} ({name}, n={n})", format_mean_and_stdev(seq),
            *[format_mean_and_stdev(result("exact", name, "exact-omp", p)) for p in (1, 2, 4, 8)],
        ])
    add_table(doc, ["Graphe", "Séquentiel", "1 thread", "2 threads", "4 threads", "8 threads"], exact_time_rows,
              caption="Temps moyens ± écart-type du backtracking; format de synthèse de la fiche", widths=[3.0, 2.6, 2.6, 2.6, 2.6, 2.6])
    doc.add_page_break()
    greedy_time_rows = []
    for name in greedy_names:
        seq = result("greedy", name, "greedy-seq", 1)
        greedy_time_rows.append([
            f"{name} (n={seq.get('vertices','')})", format_mean_and_stdev(seq),
            *[format_mean_and_stdev(result("greedy", name, "greedy-omp", p)) for p in (1, 2, 4, 8)],
        ])
    add_table(doc, ["Graphe", "Séquentiel", "1 thread", "2 threads", "4 threads", "8 threads"], greedy_time_rows,
              caption="Temps moyens ± écart-type du glouton", widths=[3.0, 2.6, 2.6, 2.6, 2.6, 2.6])
    doc.add_paragraph(
        "Les lignes « Séquentiel » sont les modes exact-seq ou greedy-seq. Les colonnes avec threads sont les modes OpenMP; p=1 est conservé pour mesurer le coût propre de la région parallèle."
    )

    doc.add_heading("10.2 Calcul de l'accélération (Speedup)", level=2)
    doc.add_paragraph("Pour chaque graphe et chaque configuration, S(p)=Tₛ/Tₚ, où Tₛ est le temps séquentiel et Tₚ le temps OpenMP avec p threads.")
    add_table(doc, ["Graphe exact", "S(2)", "S(4)", "S(8)", "E(2)", "E(4)", "E(8)"],
              performance_rows("exact", exact_names), caption="Accélération et efficacité du backtracking exact")
    add_table(doc, ["Graphe glouton", "S(2)", "S(4)", "S(8)", "E(2)", "E(4)", "E(8)"],
              performance_rows("greedy", greedy_names), caption="Accélération et efficacité du glouton")
    doc.add_heading("10.2.1 Calcul pour 2, 4 et 8 threads", level=3)
    doc.add_paragraph(
        "Les tableaux donnent S(2), S(4) et S(8) pour chaque instance exacte et gloutonne; l'efficacité correspondante est incluse pour permettre la lecture conjointe. Par exemple, G36 obtient S(2)=1,27, S(4)=1,85 et S(8)=2,62."
    )
    doc.add_heading("10.2.2 Proportionnalité au nombre de threads", level=3)
    doc.add_paragraph(
        "L'accélération n'est pas proportionnelle au nombre de threads. Sur G36, huit threads ne donnent qu'un speedup de 2,62. La courbe idéale S₍idéal₎(p)=p sert de référence; les gains observés restent en dessous pour les grands graphes exacts."
    )
    doc.add_heading("10.2.3 Accélération supérieure au nombre de threads", level=3)
    doc.add_paragraph(
        "Elle peut apparaître si les threads explorent les branches dans un ordre différent et que la première solution valide interrompt tôt des recherches concurrentes, réduisant le travail total. Sur G20, les mesures donnent S(2)=3,41 et S(4)=4,07. Ces valeurs dépendent de l'instance et de l'ordre de recherche; elles ne garantissent pas un gain général supérieur au nombre de threads."
    )
    doc.add_heading("10.2.4 Causes d'une accélération limitée", level=3)
    doc.add_paragraph(
        "Le temps comprend le travail séquentiel, la création et l'ordonnancement des tâches, les copies de tableaux, les synchronisations et les branches de tailles différentes. Pour le glouton, les atomiques et les barrières sont exécutés pour chaque sommet; sur les graphes mesurés, le mode parallèle est plus lent que le mode séquentiel à partir de deux threads."
    )

    doc.add_heading("10.3 Calcul de l'efficacité parallèle", level=2)
    doc.add_paragraph("L'efficacité est E(p)=S(p)/p=Tₛ/(p×Tₚ). Elle mesure le speedup obtenu par thread mobilisé.")
    doc.add_heading("10.3.1 Calcul pour 2, 4 et 8 threads", level=3)
    doc.add_paragraph(
        "Les valeurs E(2), E(4) et E(8), calculées à partir des temps moyens, figurent à côté des speedups dans les tableaux précédents. Pour G36, elles valent respectivement 0,63, 0,46 et 0,33."
    )
    doc.add_heading("10.3.2 Évolution de l'efficacité", level=3)
    doc.add_paragraph(
        "L'efficacité baisse généralement quand p augmente : le temps parallèle diminue moins vite que le nombre de threads ne croît. Les valeurs supérieures à 1 observées sur quelques petites instances reflètent une quantité de recherche variable entre les ordres d'exploration et la sensibilité des mesures courtes; elles ne décrivent pas une utilisation physique durable supérieure à 100 %."
    )
    doc.add_heading("10.3.3 Baisse de l'efficacité", level=3)
    doc.add_paragraph(
        "Quand davantage de threads sont mobilisés, les coûts de synchronisation et de création des tâches occupent une part plus grande du calcul. Certaines branches se terminent rapidement alors que d'autres continuent, ce qui laisse des threads sans branche prête."
    )
    doc.add_heading("10.3.4 Compromis entre accélération et efficacité", level=3)
    doc.add_paragraph(
        "Quatre threads offrent un compromis raisonnable pour G24 à G36 : le temps baisse nettement par rapport au séquentiel tout en gardant une efficacité supérieure à celle mesurée à huit threads. Pour le glouton, le séquentiel reste le meilleur choix parmi les configurations mesurées."
    )

    doc.add_heading("10.4 Représentation graphique des performances obtenues", level=2)
    doc.add_paragraph(
        "Les courbes ci-dessous présentent le temps, le speedup, l'efficacité et l'évolution avec la taille du graphe. Les graphiques du backtracking répondent à la comparaison des instances exactes; ceux du glouton montrent le coût de la stratégie retenue pour paralléliser l'examen des voisins."
    )
    for family, label, graph_text in (
        ("exact", "Backtracking exact", "G20, G24, G30 et G36"),
        ("greedy", "Glouton", "G1000, G2000, G4000, G8000 et G12000"),
    ):
        add_figure(doc, FIGURES / f"temps_threads_{family}.png",
                   f"Temps moyen selon le nombre de threads — {label} ({graph_text}).", 6.0)
        add_figure(doc, FIGURES / f"speedup_{family}.png",
                   f"Accélération S(p) selon le nombre de threads — {label}, avec S₍idéal₎(p)=p.", 6.0)
        add_figure(doc, FIGURES / f"efficacite_{family}.png",
                   f"Efficacité E(p)=S(p)/p selon le nombre de threads — {label}.", 6.0)
        add_figure(doc, FIGURES / f"taille_{family}.png",
                   f"Temps d'exécution selon la taille n — {label}, séquentiel et OpenMP à quatre threads.", 6.0)

    doc.add_heading("10.5 Diagrammes de Gantt et ordonnancement des tâches", level=2)
    doc.add_paragraph(
        "Les deux traces utilisent G36 avec K=6. Le graphe a χ(G36)=7 : aucun coloriage à six couleurs n'existe. La recherche explore donc les branches jusqu'à leur échec. Les tâches affichées sont les branches OpenMP créées au niveau 2; leur résolution du sous-arbre restant se fait dans la tâche."
    )
    add_figure(doc, FIGURES / "gantt_2threads.png",
               "Répartition des tâches de G36 sur deux threads. L'axe horizontal indique les temps de début et de fin.", 6.0)
    add_figure(doc, FIGURES / "gantt_4threads.png",
               "Répartition des tâches de G36 sur quatre threads. L'axe horizontal indique les temps de début et de fin.", 6.0)
    doc.add_heading("10.5.1 Exécution sur deux puis quatre threads", level=3)
    doc.add_paragraph(
        "Chaque ligne correspond à un identifiant de thread. Une barre nommée Tn représente la tâche n; sa position sur l'axe donne son début et sa fin, et sa longueur sa durée. Les deux figures reprennent les traces de results/gantt_2threads.csv et results/gantt_4threads.csv."
    )
    doc.add_heading("10.5.2 Tâches et durée", level=3)
    doc.add_paragraph(
        "Les identifiants inscrits dans les barres permettent de suivre les tâches exécutées sur chaque thread. L'échelle en secondes fournit leur intervalle temporel et la largeur de chaque barre permet de comparer leur durée."
    )
    doc.add_heading("10.5.3 Périodes d'attente", level=3)
    doc.add_paragraph(
        "Les espaces gris entre les barres indiquent qu'aucune tâche de profondeur 2 n'est journalisée sur cette période; ils comprennent les attentes à taskwait. La trace porte sur ces tâches seulement et ne mesure pas les instructions exécutées en dehors des tâches tracées."
    )
    doc.add_heading("10.5.4 Équilibrage de charge", level=3)
    doc.add_paragraph(
        "La charge n'est pas uniforme : les sous-arbres ont des nombres de conflits et des profondeurs de recherche différents. Avec quatre threads, plusieurs branches peuvent progresser simultanément, mais le nombre de threads ne garantit pas des durées identiques."
    )
    doc.add_heading("10.5.5 Durées différentes des tâches", level=3)
    doc.add_paragraph(
        "Une tâche peut échouer dès qu'un sommet n'a plus de couleur admissible; une autre peut parcourir beaucoup plus de niveaux avant de rencontrer une impasse. Cette différence explique les écarts de durée visibles dans les barres."
    )
    doc.add_heading("10.5.6 Pistes d'amélioration", level=3)
    doc.add_paragraph(
        "On peut ajuster la profondeur et le seuil de création selon la taille des sous-arbres, puis comparer plusieurs valeurs de p. Un ordre de sommets qui fait apparaître tôt les contraintes peut couper certaines branches plus vite. Il faut conserver toutes les possibilités nécessaires à la preuve exacte et mesurer le coût de chaque stratégie."
    )

    doc.add_heading("11. Conclusion", level=1)
    doc.add_paragraph(
        "Le glouton donne une coloration valide avec un coût Θ(n²) sous matrice d'adjacence, mais son résultat dépend de l'ordre choisi. Le backtracking teste les affectations et, en augmentant K, certifie χ(G) au prix d'un coût exponentiel dans le pire cas. OpenMP exploite l'examen indépendant des voisins et les branches indépendantes du backtracking; les mesures montrent que ces deux formes de parallélisme ont des résultats différents."
    )
    add_table(doc, ["Domaine", "Sommets", "Arêtes", "Couleurs"], [
        ["Planification des examens", "Examens", "Étudiant commun", "Créneaux"],
        ["Télécommunications", "Émetteurs", "Interférence possible", "Fréquences"],
        ["Compilation", "Variables", "Durées de vie qui se chevauchent", "Registres"],
        ["Industrie", "Tâches", "Ressource ou période incompatible", "Machines ou créneaux"],
    ], caption="Applications du coloriage dans quatre domaines")
    doc.add_paragraph(
        "En télécommunications, deux émetteurs susceptibles de se brouiller sont adjacents et doivent recevoir des fréquences différentes. En compilation, "
        "deux variables dont les durées de vie se chevauchent sont reliées; des couleurs distinctes leur attribuent des registres différents. Dans l'industrie, "
        "les tâches qui ne peuvent partager une machine ou une période sont reliées, et les couleurs indiquent des ressources ou créneaux compatibles. En planification des examens, les arêtes empêchent de réunir dans le même créneau des examens ayant des étudiants en commun."
    )
    references = doc.add_paragraph(
        "Références du projet : Sujet de Projet – Coloriage de graphes; Fiche d'évaluation générale; "
        "Fiche d'évaluation – Complexité algorithmique; Fiche d'évaluation – Calcul parallèle et distribué."
    )
    references.paragraph_format.space_before = Pt(5)
    for run in references.runs:
        run.font.size = Pt(8.5)
        run.italic = True
        run.font.color.rgb = RGBColor(90, 100, 110)

    doc.core_properties.title = "Le coloriage de graphes"
    doc.core_properties.subject = "Algorithmes séquentiels et parallélisation OpenMP"
    doc.core_properties.author = "Zied Chouk, Chayma Hakouna, Wirak"
    doc.core_properties.keywords = "coloriage de graphes, backtracking, OpenMP, complexité"
    doc.save(OUT)
    print(f"Rapport écrit : {OUT}")
    print(f"Mesures lues : {len(raw)} répétitions brutes")


if __name__ == "__main__":
    build_report()
