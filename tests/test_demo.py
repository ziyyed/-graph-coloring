#!/usr/bin/env python3
"""Integration checks for the local graph-coloring demo adapter."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from unittest import mock
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import serve_demo  # noqa: E402


def graph_from_edges(vertices: int, edges: list[tuple[int, int]]) -> dict:
    adjacency = [[0] * vertices for _ in range(vertices)]
    for a, b in edges:
        adjacency[a][b] = adjacency[b][a] = 1
    return {"adjacency": adjacency, "labels": [f"v{i + 1}" for i in range(vertices)]}


class DemoAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.binary = serve_demo.ensure_executable()

    def test_known_graphs_return_expected_exact_counts(self) -> None:
        cases = [
            ("cycle5", graph_from_edges(5, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)]), 3),
            ("exam schedule", graph_from_edges(6, [(0, 1), (0, 2), (1, 2), (1, 3), (2, 4), (3, 5), (4, 5)]), 3),
            ("K4", graph_from_edges(4, [(a, b) for a in range(4) for b in range(a + 1, 4)]), 4),
            ("disconnected", graph_from_edges(6, [(0, 1), (1, 2), (2, 0), (3, 4)]), 3),
            ("edgeless", graph_from_edges(5, []), 1),
            ("empty", graph_from_edges(0, []), 0),
        ]
        for name, graph, expected in cases:
            with self.subTest(name=name):
                result = serve_demo.run_demo(graph, "exact-seq", 4, 1, binary=self.binary)
                self.assertTrue(result["ok"])
                self.assertEqual(result["result"]["chromatic_number"], expected)
                self.assertTrue(result["verification"]["valid"])

    def test_cycle5_modes_agree_and_exact_boundary_is_checked(self) -> None:
        graph = graph_from_edges(5, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)])
        for mode in serve_demo.MODES:
            with self.subTest(mode=mode):
                result = serve_demo.run_demo(graph, mode, 4, 1, binary=self.binary)
                self.assertTrue(result["ok"])
                self.assertTrue(result["verification"]["valid"])
                self.assertEqual(result["result"]["chromatic_number"], 3)
        for mode in ("exact-seq", "exact-omp"):
            with self.subTest(proof_mode=mode):
                proof = serve_demo.run_exact_proof(graph, mode, 4, 3, binary=self.binary)
                self.assertEqual(proof["status"], "verified")
                self.assertEqual(proof["upper"], {"k": 3, "colorable": True, "valid": True})
                self.assertEqual(proof["lower"], {"k": 2, "colorable": False})

    def test_invalid_graph_shapes_are_rejected(self) -> None:
        for graph in (
            {"adjacency": [[0, 1], [0, 0]]},
            {"adjacency": [[1]]},
            {"adjacency": [[0, 2], [2, 0]]},
            {"adjacency": [[0, 1], [1]]},
        ):
            with self.subTest(graph=graph), self.assertRaises(serve_demo.RequestError):
                serve_demo.validate_graph(graph)

    def test_solver_timeout_is_returned_as_a_clear_failure(self) -> None:
        with mock.patch.object(serve_demo.subprocess, "run", side_effect=serve_demo.subprocess.TimeoutExpired("solver", 1)):
            outcome = serve_demo.run_process(self.binary, Path("unused"), "exact-seq", 1, 1, timeout_seconds=1)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["kind"], "timeout")

    def test_http_api_returns_result_and_rejects_bad_input(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), serve_demo.DemoHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        graph = graph_from_edges(5, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)])
        try:
            request = Request(f"{base}/api/run", data=json.dumps({
                "graph": graph, "mode": "exact-seq", "threads": 2, "repeat": 1
            }).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=20) as response:
                result = json.load(response)
            self.assertTrue(result["ok"])
            self.assertTrue(result["verification"]["valid"])

            proof_request = Request(f"{base}/api/proof", data=json.dumps({
                "graph": graph, "mode": "exact-seq", "threads": 2, "color_count": 3
            }).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(proof_request, timeout=20) as response:
                proof = json.load(response)["proof"]
            self.assertEqual(proof["status"], "verified")

            bad_request = Request(f"{base}/api/run", data=json.dumps({
                "graph": {"adjacency": [[0, 1], [0, 0]]}, "mode": "greedy-seq"
            }).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(HTTPError) as error:
                urlopen(bad_request, timeout=5)
            self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
