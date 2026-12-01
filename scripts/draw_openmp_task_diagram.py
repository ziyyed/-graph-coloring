#!/usr/bin/env python3
"""Draw the report diagram for the exact OpenMP search."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "results" / "figures" / "omp_exact_branching.png"

INK = "#263648"
TEAL = "#0B7A75"
LINE = "#9AAAB5"
PALE = "#F2F6FA"
PALE_TEAL = "#E7F3F1"
PALE_BLUE = "#EAF0F5"
WHITE = "#FFFFFF"


def box(ax, xy, width, height, title, body="", *, face=WHITE, edge=INK, title_color=INK, fs=11):
    x, y = xy
    patch = FancyBboxPatch(
        (x, y), width, height,
        boxstyle="round,pad=0.025,rounding_size=0.08",
        linewidth=1.5, edgecolor=edge, facecolor=face,
    )
    ax.add_patch(patch)
    ax.text(x + width / 2, y + height - 0.18, title,
            ha="center", va="top", color=title_color,
            fontsize=fs, fontweight="bold", wrap=True)
    if body:
        ax.text(x + width / 2, y + height / 2 - 0.08, body,
                ha="center", va="center", color=INK,
                fontsize=fs - 1.3, linespacing=1.35, wrap=True)


def arrow(ax, start, end, *, color=LINE, style="-|>", width=1.5, curve=0.0, dashed=False):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=14,
        linewidth=width, color=color,
        connectionstyle=f"arc3,rad={curve}",
        linestyle="--" if dashed else "-",
    ))


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(14, 8), dpi=220)
    fig.patch.set_facecolor(WHITE)
    ax.set_facecolor(WHITE)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 8)
    ax.axis("off")

    ax.text(0.35, 7.62, "Recherche exacte OpenMP pour une valeur K fixée",
            ha="left", va="center", fontsize=17, fontweight="bold", color=INK)
    ax.text(0.35, 7.25,
            "Les branches partagent le graphe, mais gardent une coloration partielle indépendante.",
            ha="left", va="center", fontsize=10.5, color=INK)

    box(ax, (0.45, 6.05), 2.3, 0.88, "Région parallèle",
        "omp parallel, P threads", face=PALE_BLUE, edge=TEAL, title_color=TEAL, fs=10)
    box(ax, (3.35, 6.05), 2.55, 0.88, "Lancement unique",
        "omp single démarre la racine", face=PALE_BLUE, edge=TEAL, title_color=TEAL, fs=10)
    box(ax, (6.5, 6.05), 2.75, 0.88, "État de recherche",
        "sommet v, couleurs, limite K", face=PALE_TEAL, edge=TEAL, title_color=TEAL, fs=10)
    box(ax, (9.75, 5.65), 3.8, 1.28, "Données partagées",
        "graphe A en lecture seule\nrésultat couleurs_solution\ndrapeau atomique et compteur critical",
        face=PALE, edge=INK, fs=10)

    arrow(ax, (2.75, 6.49), (3.35, 6.49))
    arrow(ax, (5.9, 6.49), (6.5, 6.49))
    arrow(ax, (9.25, 6.49), (9.75, 6.49), dashed=True)

    ax.text(0.5, 5.47, "Chaque couleur admissible ouvre une branche",
            color=INK, fontsize=11, fontweight="bold", ha="left", va="center")
    branch_boxes = [
        (0.45, "Tâche : couleur c₁", "copie indépendante\ncolors_branche[v] = c₁"),
        (3.4, "Tâche : couleur c₂", "copie indépendante\ncolors_branche[v] = c₂"),
        (6.35, "Tâche : couleur c₃", "copie indépendante\ncolors_branche[v] = c₃"),
    ]
    for x, title, body in branch_boxes:
        box(ax, (x, 3.8), 2.55, 1.25, title, body,
            face=PALE_TEAL, edge=TEAL, title_color=TEAL, fs=10)
    box(ax, (9.3, 3.8), 3.0, 1.25, "Profondeur ou budget atteint",
        "poursuite récursive locale\nsur le thread courant", face=PALE_BLUE, edge=INK, fs=9.5)

    branch_centers = [1.725, 4.675, 7.625]
    for center in branch_centers:
        arrow(ax, (7.85, 6.05), (center, 5.05), curve=(center - 4.7) * 0.012)
        ax.text(center, 5.17, "omp task", fontsize=8.5, color=TEAL, ha="center")
    arrow(ax, (7.85, 6.05), (10.8, 5.05), curve=-0.05)
    ax.text(10.8, 5.17, "profondeur 1–4 / Q ≤ 8192", fontsize=8.5,
            color=INK, ha="center")

    box(ax, (1.0, 2.15), 8.5, 0.9, "Équipe de threads OpenMP",
        "L'ordonnanceur distribue les tâches prêtes; une tâche n'est pas attachée à un thread fixe.",
        face=WHITE, edge=TEAL, title_color=TEAL, fs=10)
    for center in branch_centers:
        arrow(ax, (center, 3.8), (center, 3.05), color=TEAL)
    arrow(ax, (10.8, 3.8), (9.5, 2.6), color=LINE, curve=0.05, dashed=True)

    box(ax, (10.0, 2.0), 3.35, 1.15, "Coloration complète",
        "critical copie une seule solution;\natomic publie le drapeau",
        face=PALE_TEAL, edge=TEAL, title_color=TEAL, fs=10)
    arrow(ax, (9.5, 2.55), (10.0, 2.55), color=TEAL)

    box(ax, (0.45, 0.45), 6.1, 0.95, "Arrêt coopératif",
        "Les tâches relisent le drapeau et retournent au prochain contrôle;\nle code n'utilise pas omp cancel.",
        face=PALE_BLUE, edge=INK, fs=9.5)
    box(ax, (7.0, 0.45), 6.35, 0.95, "Synchronisation",
        "taskwait attend les tâches enfants avant la fin de la portée du parent.",
        face=PALE_BLUE, edge=INK, fs=9.5)
    arrow(ax, (11.65, 2.0), (4.0, 1.4), color=LINE, curve=0.04, dashed=True)
    arrow(ax, (6.55, 0.92), (7.0, 0.92), color=LINE)

    fig.savefig(OUTPUT, dpi=220, bbox_inches="tight", facecolor=WHITE)
    plt.close(fig)
    print(OUTPUT)


if __name__ == "__main__":
    main()
