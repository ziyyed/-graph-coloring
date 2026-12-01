#!/usr/bin/env python3
"""Démarre la démo locale et transmet les requêtes au programme C."""

from __future__ import annotations

import json
import mimetypes
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SOURCE = ROOT / "src" / "coloring.c"
BUILD = ROOT / "build"
EXECUTABLE = BUILD / ("coloring.exe" if os.name == "nt" else "coloring")
MAX_DEMO_VERTICES = 64
MAX_REPEAT = 10
MAX_REQUEST_BYTES = 1_000_000
SOLVER_TIMEOUT_SECONDS = 45
PROOF_TIMEOUT_SECONDS = 15
MODES = ("greedy-seq", "greedy-omp", "exact-seq", "exact-omp")
EXACT_SELECTION = ROOT / "results" / "exact_selection.json"


class RequestError(ValueError):
    """Entrée invalide pour l’API de démonstration."""


def ensure_executable() -> Path:
    """Compile le solveur s’il manque ou si son source C est plus récent."""
    if EXECUTABLE.exists() and EXECUTABLE.stat().st_mtime >= SOURCE.stat().st_mtime:
        return EXECUTABLE
    compiler = shutil.which("gcc")
    if compiler is None:
        raise RuntimeError("GCC est introuvable. Installez GCC avec OpenMP et ajoutez-le au PATH.")
    BUILD.mkdir(parents=True, exist_ok=True)
    command = [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Wpedantic",
               "-fopenmp", str(SOURCE), "-o", str(EXECUTABLE), "-fopenmp"]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=90)
    if completed.returncode != 0:
        details = completed.stderr.strip() or completed.stdout.strip() or "erreur de compilation inconnue"
        raise RuntimeError(f"Impossible de compiler le solveur C : {details}")
    return EXECUTABLE


def validate_graph(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RequestError("Le graphe doit être un objet valide.")
    adjacency = value.get("adjacency")
    if not isinstance(adjacency, list) or len(adjacency) > MAX_DEMO_VERTICES:
        raise RequestError(f"Le graphe doit contenir entre 0 et {MAX_DEMO_VERTICES} sommets.")
    n = len(adjacency)
    normalized: list[list[int]] = []
    for row_index, row in enumerate(adjacency):
        if not isinstance(row, list) or len(row) != n:
            raise RequestError("La matrice d’adjacence doit être carrée.")
        normalized_row: list[int] = []
        for cell in row:
            if isinstance(cell, bool):
                normalized_row.append(int(cell))
            elif isinstance(cell, int) and cell in (0, 1):
                normalized_row.append(cell)
            else:
                raise RequestError("Les valeurs de la matrice d’adjacence doivent être 0 ou 1.")
        if normalized_row[row_index] != 0:
            raise RequestError("Les boucles sont interdites : la diagonale de la matrice doit être nulle.")
        normalized.append(normalized_row)

    for i in range(n):
        for j in range(i + 1, n):
            if normalized[i][j] != normalized[j][i]:
                raise RequestError("Le graphe doit être non orienté : la matrice d’adjacence doit être symétrique.")

    raw_labels = value.get("labels", [])
    if raw_labels is None:
        raw_labels = []
    if not isinstance(raw_labels, list) or (raw_labels and len(raw_labels) != n):
        raise RequestError("Les étiquettes doivent être omises ou contenir une valeur par sommet.")
    labels = []
    for index in range(n):
        label = raw_labels[index] if raw_labels else f"v{index + 1}"
        if not isinstance(label, str):
            raise RequestError("Chaque étiquette de sommet doit être du texte.")
        label = " ".join(label.split())[:64]
        labels.append(label or f"v{index + 1}")

    edges = [[i, j] for i in range(n) for j in range(i + 1, n) if normalized[i][j]]
    return {"adjacency": normalized, "labels": labels, "vertices": n, "edges": edges}


def load_large_examples() -> list[dict[str, Any]]:
    """Expose the retained, known-chromatic-number exact graphs to the local UI."""
    records = json.loads(EXACT_SELECTION.read_text(encoding="utf-8"))
    examples = []
    for record in records:
        graph_name = str(record["name"])
        path_parts = Path(str(record["path"]).replace("\\", "/"))
        graph_path = ROOT.joinpath(*path_parts.parts)
        tokens = graph_path.read_text(encoding="ascii").split()
        if not tokens:
            raise RuntimeError(f"Le fichier de l’exemple {graph_name} est vide.")
        try:
            n = int(tokens[0])
            rows = tokens[1:]
            if n < 0 or len(rows) != n or any(len(row) != n for row in rows):
                raise ValueError
            adjacency = [[int(cell) for cell in row] for row in rows]
        except ValueError as exc:
            raise RuntimeError(f"La matrice de l’exemple {graph_name} est invalide.") from exc
        graph = validate_graph({"adjacency": adjacency})
        examples.append({
            "key": graph_name.lower(),
            "name": f"{graph_name} · {graph['vertices']} sommets · {len(graph['edges'])} arêtes",
            "graph": {"adjacency": graph["adjacency"], "labels": graph["labels"]},
            "expected": int(record["chromatic_number"]),
        })
    return examples


def validate_run_options(value: Any) -> tuple[str, int, int]:
    if not isinstance(value, dict):
        raise RequestError("Le corps de la requête doit être un objet valide.")
    mode = value.get("mode")
    if mode not in MODES:
        raise RequestError("Choisissez l’un des quatre algorithmes proposés.")
    threads = value.get("threads", 4)
    repeat = value.get("repeat", 3)
    if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 256:
        raise RequestError("Le nombre de fils doit être un entier compris entre 1 et 256.")
    if isinstance(repeat, bool) or not isinstance(repeat, int) or not 1 <= repeat <= MAX_REPEAT:
        raise RequestError(f"Le nombre de mesures doit être un entier compris entre 1 et {MAX_REPEAT}.")
    return mode, threads, repeat


def write_matrix(graph: dict[str, Any], path: Path) -> None:
    n = graph["vertices"]
    rows = ["".join(str(bit) for bit in row) for row in graph["adjacency"]]
    path.write_text(f"{n}\n" + "\n".join(rows) + ("\n" if rows else ""), encoding="ascii")


def independent_check(graph: dict[str, Any], colors: Any, color_limit: int) -> dict[str, Any]:
    n = graph["vertices"]
    errors: list[str] = []
    if not isinstance(colors, list) or len(colors) != n:
        return {"valid": False, "errors": ["Le solveur n’a pas renvoyé une couleur par sommet."], "used_colors": 0}
    for vertex, color in enumerate(colors):
        if isinstance(color, bool) or not isinstance(color, int) or color < 1 or color > color_limit:
            errors.append(f"Le sommet {vertex + 1} a une couleur hors de l’intervalle 1..{color_limit}.")
    for i, j in graph["edges"]:
        if isinstance(colors[i], int) and isinstance(colors[j], int) and colors[i] == colors[j]:
            errors.append(f"Les sommets voisins {i + 1} et {j + 1} ont la même couleur {colors[i]}.")
    used_colors = len({color for color in colors if isinstance(color, int) and not isinstance(color, bool)})
    if used_colors != color_limit:
        errors.append(f"Le solveur annonce {color_limit} couleurs, mais la coloration en utilise {used_colors}.")
    return {"valid": not errors, "errors": errors, "used_colors": used_colors}


def run_process(binary: Path, graph_path: Path, mode: str, threads: int, repeat: int,
                decision_k: int | None = None, timeout_seconds: int = SOLVER_TIMEOUT_SECONDS) -> dict[str, Any]:
    command = [str(binary), str(graph_path), mode, "--threads", str(threads)]
    if decision_k is not None:
        command.extend(["--k", str(decision_k), "--warmup", "0", "--repeat", "1"])
    else:
        command.extend(["--warmup", "1", "--repeat", str(repeat)])
    command.extend(["--batch", "1", "--json"])
    try:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                   timeout=timeout_seconds, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"ok": False, "kind": "timeout",
                "message": f"Le solveur a dépassé le délai maximal de {timeout_seconds} secondes."}
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "Le solveur a renvoyé une erreur."
        return {"ok": False, "kind": "solver", "message": message[-2000:]}
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "kind": "solver", "message": "Le solveur n’a pas renvoyé de JSON valide."}
    return {"ok": True, "data": data}


def run_demo(graph_input: Any, mode: str, threads: int, repeat: int,
             binary: Path | None = None) -> dict[str, Any]:
    graph = validate_graph(graph_input)
    if mode not in MODES:
        raise RequestError("Choisissez l’un des quatre algorithmes proposés.")
    if not 1 <= threads <= 256:
        raise RequestError("Le nombre de fils doit être compris entre 1 et 256.")
    if not 1 <= repeat <= MAX_REPEAT:
        raise RequestError(f"Le nombre de mesures doit être compris entre 1 et {MAX_REPEAT}.")
    binary = binary or ensure_executable()

    with tempfile.TemporaryDirectory(prefix="graph-color-demo-") as temporary:
        graph_path = Path(temporary) / "input.txt"
        write_matrix(graph, graph_path)
        outcome = run_process(binary, graph_path, mode, threads, repeat)
        if not outcome["ok"]:
            return {"mode": mode, "ok": False, "error": outcome}

        result = outcome["data"]
        if "chromatic_number" not in result or not isinstance(result.get("colors"), list):
            return {"mode": mode, "ok": False,
                    "error": {"kind": "solver", "message": "La réponse du solveur ne contient pas de coloration."}}
        color_count = result["chromatic_number"]
        verification = independent_check(graph, result["colors"], color_count)
        verification["solver_claimed_valid"] = result.get("solution_valid") is True
        verification["valid"] = verification["valid"] and verification["solver_claimed_valid"]

        times = result.get("seconds", [])
        median_seconds = statistics.median(times) if times else None
        return {"mode": mode, "ok": True, "graph": {"vertices": graph["vertices"], "edges": len(graph["edges"])},
                "result": result, "verification": verification, "proof": None,
                "timing": {"samples": times, "median_seconds": median_seconds}}


def run_exact_proof(graph_input: Any, mode: str, threads: int, color_count: int,
                    binary: Path | None = None) -> dict[str, Any]:
    graph = validate_graph(graph_input)
    if mode not in ("exact-seq", "exact-omp"):
        raise RequestError("La vérification des bornes est réservée aux algorithmes exacts.")
    if isinstance(threads, bool) or not isinstance(threads, int) or not 1 <= threads <= 256:
        raise RequestError("Le nombre de fils doit être un entier compris entre 1 et 256.")
    if isinstance(color_count, bool) or not isinstance(color_count, int) or not 0 <= color_count <= graph["vertices"]:
        raise RequestError("Le nombre exact de couleurs est hors des limites admises pour ce graphe.")
    if graph["vertices"] == 0:
        return {"status": "not-needed", "reason": "Le graphe vide utilise zéro couleur."}
    if color_count < 1:
        raise RequestError("Un graphe non vide doit utiliser au moins une couleur.")
    binary = binary or ensure_executable()
    with tempfile.TemporaryDirectory(prefix="graph-color-proof-") as temporary:
        graph_path = Path(temporary) / "input.txt"
        write_matrix(graph, graph_path)
        upper_outcome = run_process(binary, graph_path, mode, threads, 1, decision_k=color_count,
                                   timeout_seconds=PROOF_TIMEOUT_SECONDS)
        lower_outcome = None
        if color_count > 1:
            lower_outcome = run_process(binary, graph_path, mode, threads, 1,
                                        decision_k=color_count - 1,
                                        timeout_seconds=PROOF_TIMEOUT_SECONDS)
        if not upper_outcome["ok"] or (lower_outcome is not None and not lower_outcome["ok"]):
            return {"status": "incomplete",
                    "upper_error": None if upper_outcome["ok"] else upper_outcome,
                    "lower_error": None if lower_outcome is None or lower_outcome["ok"] else lower_outcome}
        upper = upper_outcome["data"]
        upper_check = independent_check(graph, upper.get("colors"), color_count) if upper.get("colorable") else None
        lower = lower_outcome["data"] if lower_outcome is not None else None
        proof_ok = upper.get("colorable") is True and upper_check is not None and upper_check["valid"]
        if lower is not None:
            proof_ok = proof_ok and lower.get("colorable") is False
        return {"status": "verified" if proof_ok else "failed",
                "upper": {"k": color_count, "colorable": upper.get("colorable"),
                          "valid": upper_check["valid"] if upper_check else False},
                "lower": None if lower is None else {"k": color_count - 1, "colorable": lower.get("colorable")}}


class DemoHandler(BaseHTTPRequestHandler):
    server_version = "GraphColorDemo/1.0"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802 - standard library handler API
        path = urlsplit(self.path).path
        if path == "/api/examples":
            try:
                self._send_json(200, {"examples": load_large_examples()})
            except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
                self._send_json(500, {"error": f"Impossible de charger les exemples avancés : {exc}"})
            return
        if path == "/api/health":
            self._send_json(200, {"ready": True, "cpu_threads": os.cpu_count() or 1,
                                  "max_vertices": MAX_DEMO_VERTICES,
                                  "timeout_seconds": SOLVER_TIMEOUT_SECONDS,
                                  "proof_timeout_seconds": PROOF_TIMEOUT_SECONDS})
            return
        files = {"/": WEB / "index.html", "/app.js": WEB / "app.js", "/styles.css": WEB / "styles.css"}
        target = files.get(path)
        if target is None or not target.is_file():
            self.send_error(404, "Page introuvable")
            return
        body = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 - standard library handler API
        endpoint = urlsplit(self.path).path
        if endpoint not in ("/api/run", "/api/proof"):
            self._send_json(404, {"error": "Page introuvable"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > MAX_REQUEST_BYTES:
                raise RequestError("La requête est vide ou trop volumineuse.")
            payload = json.loads(self.rfile.read(length))
            if endpoint == "/api/run":
                mode, threads, repeat = validate_run_options(payload)
                result = run_demo(payload.get("graph"), mode, threads, repeat)
            else:
                mode, threads, _ = validate_run_options({**payload, "repeat": 1})
                result = {"proof": run_exact_proof(payload.get("graph"), mode, threads, payload.get("color_count"))}
            self._send_json(200, result)
        except (RequestError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            self._send_json(500, {"error": str(exc)})

    def log_message(self, format_string: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {format_string % args}")


def main() -> int:
    try:
        ensure_executable()
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"Échec du démarrage de la démo : {exc}", file=sys.stderr)
        return 1
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 8765), DemoHandler)
    except OSError as exc:
        print(f"Impossible de démarrer la démo locale sur http://127.0.0.1:8765 : {exc}", file=sys.stderr)
        return 1
    print("La démo de coloriage de graphes est disponible sur http://127.0.0.1:8765")
    print("Appuyez sur Ctrl+C pour arrêter le serveur local.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du laboratoire de coloriage de graphes.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
