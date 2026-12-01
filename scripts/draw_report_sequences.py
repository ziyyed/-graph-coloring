#!/usr/bin/env python3
"""Draw sequence-style OpenMP diagrams for the French project report."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "figures"
INK = "#263648"
TEAL = "#0B7A75"
MUTED = "#758594"
LINE = "#A7B5C0"
PALE = "#EEF5F6"
PALE_BLUE = "#F1F5F9"


def prepare(ax, width: float, title: str) -> None:
    ax.set_xlim(0, width)
    ax.set_ylim(0, 11.2)
    ax.axis("off")
    ax.text(width / 2, 10.72, title, ha="center", va="center",
            fontsize=21, fontweight="bold", color=INK)


def participant(ax, x: float, label: str, box_width: float = 2.35) -> None:
    box = FancyBboxPatch(
        (x - box_width / 2, 9.35), box_width, 0.68,
        boxstyle="round,pad=0.10,rounding_size=0.12",
        facecolor=INK, edgecolor=INK, linewidth=1.0, zorder=4,
    )
    ax.add_patch(box)
    ax.text(x, 9.69, label, ha="center", va="center", color="white",
            fontsize=14.2, fontweight="bold", linespacing=1.0, zorder=5)
    ax.plot([x, x], [9.25, 0.85], color=LINE, linewidth=1.35,
            linestyle=(0, (3, 4)), zorder=1)


def note(ax, x0: float, x1: float, y: float, label: str,
         *, fill: str = PALE, fontsize: float = 13.0) -> None:
    width = x1 - x0
    patch = FancyBboxPatch(
        (x0, y - 0.24), width, 0.48,
        boxstyle="round,pad=0.07,rounding_size=0.08",
        facecolor=fill, edgecolor="#C4D2D9", linewidth=0.9, zorder=3,
    )
    ax.add_patch(patch)
    ax.text((x0 + x1) / 2, y, label, ha="center", va="center",
            color=INK, fontsize=fontsize, linespacing=1.0, zorder=4)


def message(ax, x0: float, x1: float, y: float, label: str,
            *, dashed: bool = False, color: str = TEAL,
            fontsize: float = 13.2) -> None:
    style = (0, (4, 3)) if dashed else "solid"
    ax.annotate(
        "", xy=(x1, y), xytext=(x0, y),
        arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.7,
                    "linestyle": style, "mutation_scale": 14},
        zorder=2,
    )
    ax.text((x0 + x1) / 2, y - 0.09, label, ha="center", va="top",
            color=INK if color == TEAL else MUTED, fontsize=fontsize,
            linespacing=1.0, bbox={"facecolor": "white", "edgecolor": "none",
                                   "alpha": 0.94, "pad": 2.1}, zorder=3)


def draw_greedy() -> None:
    width = 13.2
    fig, ax = plt.subplots(figsize=(width, 6.1), facecolor="white")
    prepare(ax, width, "Chronologie du glouton OpenMP")
    xs = [1.7, 4.95, 8.2, 11.45]
    labels = ["Thread choisi\npar single", "Équipe de threads\nomp for",
              "Matrice A\n(partagée)", "Couleurs et\ninterdites"]
    for x, label in zip(xs, labels):
        participant(ax, x, label, box_width=2.55)

    note(ax, 0.65, 12.55, 8.85,
         "Pour chaque sommet v : l'ordre externe reste séquentiel", fontsize=14)
    message(ax, xs[0], xs[3], 8.25, "single : remettre interdites à zéro")
    note(ax, 3.25, 9.85, 7.24, "Barrière implicite du single", fill=PALE_BLUE)

    # The parallel region represents the static distribution of matrix columns.
    frame = Rectangle((3.55, 4.38), 8.65, 2.38, facecolor="#F6FAFB",
                      edgecolor="#9BB7B7", linewidth=1.1, linestyle="--", zorder=0)
    ax.add_patch(frame)
    ax.add_patch(Rectangle((xs[1] - 0.065, 4.56), 0.13, 2.00,
                           facecolor="#6EA9A4", edgecolor="none", alpha=0.55, zorder=1))
    ax.text(3.75, 6.57, "parallèle : colonnes u réparties", ha="left", va="center",
            color=TEAL, fontsize=12.7, fontweight="bold", zorder=2)
    message(ax, xs[1], xs[2], 6.05, "lire A[v,u]")
    message(ax, xs[2], xs[1], 5.38, "adjacence 0 ou 1", dashed=True, color=MUTED)
    message(ax, xs[1], xs[3], 4.70,
            "si voisin déjà colorié : atomic write interdites[c]")

    note(ax, 3.25, 9.85, 3.70, "Barrière implicite de omp for", fill=PALE_BLUE)
    message(ax, xs[0], xs[3], 3.12,
            "single : choisir puis écrire la première couleur libre")
    note(ax, 3.25, 9.85, 2.20, "Barrière implicite du single", fill=PALE_BLUE)
    note(ax, 0.65, 12.55, 1.27,
         "Le sommet v+1 ne commence qu'après ces synchronisations", fontsize=13.2)

    fig.subplots_adjust(left=0.025, right=0.975, top=0.985, bottom=0.025)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "sequence_glouton_openmp.png", dpi=240, facecolor="white")
    plt.close(fig)


def draw_exact() -> None:
    width = 14.0
    fig, ax = plt.subplots(figsize=(width, 6.8), facecolor="white")
    prepare(ax, width, "Chronologie d'une recherche exacte OpenMP")
    xs = [1.25, 3.55, 5.85, 8.15, 10.45, 12.75]
    labels = ["Thread racine\n(single)", "Ordonnanceur\nOpenMP", "Thread A",
              "Thread B", "Matrice A\npartagée", "Résultat et drapeau\npartagés"]
    widths = [2.10, 2.20, 1.75, 1.75, 2.10, 2.40]
    for x, label, box_width in zip(xs, labels, widths):
        participant(ax, x, label, box_width=box_width)

    message(ax, xs[0], xs[1], 8.65,
            "task A : copie privée", fontsize=14.2)
    message(ax, xs[0], xs[1], 7.90,
            "task B : copie privée", fontsize=14.2)
    note(ax, 5.0, 9.0, 7.15,
         "firstprivate transmet le pointeur vers la copie privée", fontsize=13.7)

    # A parallel fragment emphasizes that these are concurrent, independent branches.
    frame = Rectangle((5.0, 3.35), 4.60, 1.75, facecolor="#F6FAFB",
                      edgecolor="#9BB7B7", linewidth=1.1, linestyle="--", zorder=0)
    ax.add_patch(frame)
    ax.add_patch(Rectangle((xs[2] - 0.065, 3.93), 0.13, 0.82,
                           facecolor="#6EA9A4", edgecolor="none", alpha=0.55, zorder=1))
    ax.add_patch(Rectangle((xs[3] - 0.065, 3.93), 0.13, 0.82,
                           facecolor="#6EA9A4", edgecolor="none", alpha=0.55, zorder=1))
    ax.text(5.18, 4.92, "par : branches indépendantes", ha="left", va="center",
            color=TEAL, fontsize=13.6, fontweight="bold", zorder=2)

    message(ax, xs[1], xs[2], 6.55, "planifier la tâche A", fontsize=14.4)
    message(ax, xs[1], xs[3], 5.95, "planifier la tâche B", fontsize=14.4)
    message(ax, xs[2], xs[4], 4.58, "tester une couleur", fontsize=14.0)
    message(ax, xs[3], xs[4], 4.03, "tester une couleur", fontsize=14.0)

    message(ax, xs[3], xs[5], 3.00,
            "critical : copier la solution gagnante", fontsize=14.0)
    message(ax, xs[3], xs[5], 2.42, "atomic write : drapeau = 1", fontsize=14.0)
    message(ax, xs[2], xs[5], 1.90, "atomic read : voir 1, puis retour", fontsize=14.0)
    note(ax, 4.95, 9.95, 1.15,
         "Le parent attend les tâches avec taskwait.", fill=PALE_BLUE,
         fontsize=13.0)
    ax.text(8.03, 0.35,
            "Exemple possible; l'affectation au thread varie.\nL'arrêt est coopératif, sans directive omp cancel.",
            ha="center", va="center", color=MUTED, fontsize=12.4, linespacing=1.0)

    fig.subplots_adjust(left=0.02, right=0.98, top=0.985, bottom=0.02)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "sequence_exact_openmp.png", dpi=240, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    draw_greedy()
    draw_exact()
    print(f"Figures générées dans {OUT}")
