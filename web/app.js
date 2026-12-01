(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const WIDTH = 760;
  const HEIGHT = 440;
  const PALETTE = ["#178776", "#d58c4c", "#6381b7", "#bf6868", "#84a34d", "#9875ad", "#4a9aa1", "#c1779c", "#77828e", "#bdab4d"];
  const MODE_INFO = {
    "greedy-seq": { title: "Glouton · séquentiel", chart: "Glouton séq.", family: "greedy", color: "#4f9b7d" },
    "greedy-omp": { title: "Glouton · OpenMP", chart: "Glouton OMP", family: "greedy", color: "#81b59d" },
    "exact-seq": { title: "Exact · séquentiel", chart: "Exact séq.", family: "exact", color: "#c3874f" },
    "exact-omp": { title: "Exact · OpenMP", chart: "Exact OMP", family: "exact", color: "#d4ad78" }
  };

  const elements = Object.fromEntries([
    "service-status", "vertex-count", "edge-count", "preset-select", "add-vertex", "edge-mode", "rearrange-graph",
    "remove-selected", "clear-graph", "editor-graph", "empty-hint", "edge-hint", "cancel-edge",
    "graph-tab", "matrix-tab", "graph-view", "matrix-view", "matrix-input", "apply-matrix", "matrix-status",
    "mode-select", "threads-input", "repeat-select", "run-selected", "compare-all", "run-status",
    "color-legend", "load-c5", "result-context", "results-empty", "result-cards", "runtime-chart", "colors-chart",
    "speedup-chart", "efficiency-chart"
  ].map(id => [id.replaceAll("-", "_"), document.getElementById(id)]));

  function graphFromEdges(labels, edges, expected = null, shortLabels = null) {
    const n = labels.length;
    const adjacency = Array.from({ length: n }, () => Array(n).fill(0));
    for (const [a, b] of edges) adjacency[a][b] = adjacency[b][a] = 1;
    return { adjacency, labels: [...labels], expected, shortLabels: shortLabels || [...labels] };
  }

  const PRESETS = {
    c5: { name: "Cycle C₅", graph: graphFromEdges(["v1", "v2", "v3", "v4", "v5"], [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0]], 3) },
    exam: { name: "Emploi du temps d’examens", graph: graphFromEdges(
      ["Algorithmique", "Bases de données", "Systèmes d'exploitation", "Mathématiques", "Réseaux", "Intelligence artificielle"],
      [[0, 1], [0, 2], [1, 2], [1, 3], [2, 4], [3, 5], [4, 5]], 3,
      ["Algo", "BD", "Syst.", "Maths", "Réseaux", "IA"]
    ) },
    k4: { name: "Graphe complet K₄", graph: graphFromEdges(["v1", "v2", "v3", "v4"], [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]], 4) },
    disconnected: { name: "Graphe déconnecté", graph: graphFromEdges(["v1", "v2", "v3", "v4", "v5", "v6"], [[0, 1], [1, 2], [2, 0], [3, 4]], 3) },
    edgeless: { name: "Sans arêtes · 5 sommets", graph: graphFromEdges(["v1", "v2", "v3", "v4", "v5"], [], 1) },
    empty: { name: "Graphe vide", graph: graphFromEdges([], [], 0) }
  };
  const MODES = Object.keys(MODE_INFO);
  let graph = PRESETS.c5.graph;
  let positions = [];
  let edgeMode = false;
  let pendingEdge = null;
  let selectedVertex = null;
  let selectedEdge = null;
  let dragging = null;
  let running = false;
  let results = {};
  let runExpected = null;
  let matrixDirty = false;

  function layout(count) {
    if (count === 0) return [];
    if (count === 1) return [{ x: WIDTH / 2, y: HEIGHT / 2 }];
    if (count > 12) {
      const columns = Math.min(8, Math.ceil(Math.sqrt(count * 1.35)));
      const rows = Math.ceil(count / columns);
      return Array.from({ length: count }, (_, index) => ({
        x: 44 + (index % columns) * ((WIDTH - 88) / Math.max(1, columns - 1)),
        y: 36 + Math.floor(index / columns) * ((HEIGHT - 72) / Math.max(1, rows - 1))
      }));
    }
    const radius = Math.min(166, 31 + count * 11.7);
    return Array.from({ length: count }, (_, index) => {
      const angle = -Math.PI / 2 + (2 * Math.PI * index / count);
      return { x: WIDTH / 2 + radius * Math.cos(angle), y: HEIGHT / 2 + radius * Math.sin(angle) };
    });
  }

  function setStatus(message, kind = "") {
    const status = elements.run_status;
    status.className = `run-status ${kind}`.trim();
    status.replaceChildren();
    const icon = document.createElement("span");
    icon.className = "status-icon";
    icon.textContent = kind === "loading" ? "↻" : kind === "error" ? "!" : kind === "success" ? "✓" : "i";
    const text = document.createElement("span");
    text.textContent = message;
    status.append(icon, text);
  }

  function edgePairs(source = graph) {
    const pairs = [];
    for (let i = 0; i < source.adjacency.length; i++) {
      for (let j = i + 1; j < source.adjacency.length; j++) {
        if (source.adjacency[i][j]) pairs.push([i, j]);
      }
    }
    return pairs;
  }

  function clearResults(message = "Graphe modifié · relancez un algorithme pour actualiser les résultats.") {
    results = {};
    runExpected = graph.expected;
    elements.result_context.textContent = "Aucune exécution";
    renderResults();
    renderLegend();
    setStatus(message);
  }

  function renderCounts() {
    elements.vertex_count.textContent = String(graph.adjacency.length);
    elements.edge_count.textContent = String(edgePairs().length);
    elements.empty_hint.hidden = graph.adjacency.length !== 0;
  }

  function shortLabel(index, max = 9) {
    const label = graph.shortLabels[index] || graph.labels[index] || `s${index + 1}`;
    return label.length > max ? `${label.slice(0, max - 1)}…` : label;
  }

  function svgElement(name, attributes = {}) {
    const node = document.createElementNS(SVG_NS, name);
    for (const [key, value] of Object.entries(attributes)) if (value !== null && value !== undefined) node.setAttribute(key, String(value));
    return node;
  }

  function renderEditor() {
    const svg = elements.editor_graph;
    svg.replaceChildren();
    const positionsForGraph = positions.length === graph.adjacency.length ? positions : layout(graph.adjacency.length);
    const edgeLayer = svgElement("g", { class: "edges" });
    for (const [a, b] of edgePairs()) {
      const line = svgElement("line", {
        x1: positionsForGraph[a].x, y1: positionsForGraph[a].y,
        x2: positionsForGraph[b].x, y2: positionsForGraph[b].y,
        class: `graph-edge${selectedEdge && selectedEdge[0] === a && selectedEdge[1] === b ? " selected" : ""}`,
        "data-edge-a": a, "data-edge-b": b
      });
      const title = svgElement("title");
      title.textContent = `${graph.labels[a]} — ${graph.labels[b]}`;
      line.append(title);
      line.addEventListener("pointerdown", event => {
        event.stopPropagation();
        if (running || edgeMode) return;
        selectedEdge = [a, b];
        selectedVertex = null;
        renderEditor();
      });
      edgeLayer.append(line);
    }
    svg.append(edgeLayer);

    const nodeLayer = svgElement("g", { class: "nodes" });
    graph.adjacency.forEach((_, index) => {
      const point = positionsForGraph[index];
      const node = svgElement("g", {
        class: `node-group${selectedVertex === index ? " selected" : ""}${pendingEdge === index ? " pending" : ""}`,
        transform: `translate(${point.x} ${point.y})`, "data-node": index
      });
      const circle = svgElement("circle", { class: "node-ring", r: 24 });
      const text = svgElement("text", { class: "node-label", "font-size": shortLabel(index).length > 7 ? 8.5 : 10.5 });
      text.textContent = shortLabel(index);
      const title = svgElement("title");
      title.textContent = graph.labels[index];
      node.append(circle, text, title);
      node.addEventListener("pointerdown", event => {
        if (running) return;
        event.preventDefault();
        event.stopPropagation();
        if (edgeMode) {
          chooseEdgeEndpoint(index);
          return;
        }
        selectedVertex = index;
        selectedEdge = null;
        dragging = { index, pointerId: event.pointerId };
        svg.setPointerCapture(event.pointerId);
        renderEditor();
      });
      nodeLayer.append(node);
    });
    svg.append(nodeLayer);
    svg.style.cursor = edgeMode ? "crosshair" : "default";
    elements.edge_hint.hidden = !edgeMode;
  }

  function chooseEdgeEndpoint(index) {
    if (pendingEdge === null) {
      pendingEdge = index;
      selectedVertex = index;
      setStatus(`Choisissez un second sommet à relier à « ${graph.labels[index]} ».`);
      renderEditor();
      return;
    }
    if (pendingEdge === index) {
      setStatus("Choisissez un autre sommet : les boucles sont interdites.", "error");
      return;
    }
    const a = Math.min(pendingEdge, index);
    const b = Math.max(pendingEdge, index);
    if (graph.adjacency[a][b]) {
      pendingEdge = null;
      setStatus("Ces sommets sont déjà reliés.");
      renderEditor();
      return;
    }
    graph.adjacency[a][b] = graph.adjacency[b][a] = 1;
    pendingEdge = null;
    edgeMode = false;
    elements.edge_mode.classList.remove("active");
    selectedEdge = null;
    markCustomGraph();
    renderEditor();
    renderCounts();
    clearResults("Arête ajoutée · le graphe reste non orienté et sans boucle.");
  }

  function pointerPosition(event) {
    const svg = elements.editor_graph;
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const local = point.matrixTransform(svg.getScreenCTM().inverse());
    return { x: Math.max(26, Math.min(WIDTH - 26, local.x)), y: Math.max(26, Math.min(HEIGHT - 26, local.y)) };
  }

  function addVertex() {
    if (running || graph.adjacency.length >= 64) return;
    const n = graph.adjacency.length;
    graph.adjacency.forEach(row => row.push(0));
    graph.adjacency.push(Array(n + 1).fill(0));
    graph.labels.push(`s${n + 1}`);
    graph.shortLabels.push(`s${n + 1}`);
    positions = layout(n + 1);
    selectedVertex = n;
    markCustomGraph();
    renderEditor();
    renderCounts();
    clearResults("Sommet ajouté.");
    elements.add_vertex.disabled = graph.adjacency.length >= 64;
  }

  function removeSelected() {
    if (running) return;
    if (selectedVertex !== null) {
      const index = selectedVertex;
      graph.adjacency.splice(index, 1);
      graph.adjacency.forEach(row => row.splice(index, 1));
      graph.labels.splice(index, 1);
      graph.shortLabels.splice(index, 1);
      positions.splice(index, 1);
      selectedVertex = null;
    } else if (selectedEdge) {
      const [a, b] = selectedEdge;
      graph.adjacency[a][b] = graph.adjacency[b][a] = 0;
      selectedEdge = null;
    } else {
      setStatus("Sélectionnez un sommet ou une arête à supprimer.");
      return;
    }
    markCustomGraph();
    renderEditor();
    renderCounts();
    clearResults("Élément supprimé.");
    elements.add_vertex.disabled = graph.adjacency.length >= 64;
  }

  function markCustomGraph() {
    graph.expected = null;
    if (![...elements.preset_select.options].some(option => option.value === "custom")) {
      const option = document.createElement("option");
      option.value = "custom";
      option.textContent = "Graphe personnalisé";
      elements.preset_select.append(option);
    }
    elements.preset_select.value = "custom";
    syncMatrixInput(true);
  }

  function serializeMatrix(source = graph) {
    const n = source.adjacency.length;
    return [String(n), ...source.adjacency.map(row => row.join(""))].join("\n");
  }

  function syncMatrixInput(force = false) {
    if (matrixDirty && !force) return;
    elements.matrix_input.value = serializeMatrix();
    matrixDirty = false;
  }

  function parseMatrixInput(value) {
    const lines = value.split(/\r?\n/).map(line => line.split("#", 1)[0].trim()).filter(Boolean);
    if (!lines.length) throw new Error("Saisissez une matrice ou indiquez 0 pour le graphe vide.");
    const hasHeader = /^\d+$/.test(lines[0]) && (lines.length > 1 || lines[0] === "0");
    const expectedSize = hasHeader ? Number.parseInt(lines.shift(), 10) : null;
    if (expectedSize !== null && expectedSize > 64) throw new Error("La matrice ne peut pas dépasser 64 sommets.");
    if (expectedSize === 0) return { adjacency: [], labels: [], shortLabels: [], expected: null };
    const rows = lines.map(line => /[\s,;\t]/.test(line)
      ? line.split(/[\s,;]+/).filter(Boolean)
      : [...line]);
    const size = expectedSize ?? rows.length;
    if (size < 1 || size > 64) throw new Error("La matrice doit contenir entre 1 et 64 sommets.");
    if (rows.length !== size || rows.some(row => row.length !== size)) {
      throw new Error(`La matrice doit être carrée et contenir exactement ${size} lignes de ${size} valeurs.`);
    }
    const adjacency = rows.map((row, i) => row.map((cell, j) => {
      if (cell !== "0" && cell !== "1") throw new Error("Chaque valeur de la matrice doit être 0 ou 1.");
      if (i === j && cell !== "0") throw new Error("La diagonale doit être nulle : les boucles sont interdites.");
      return Number(cell);
    }));
    for (let i = 0; i < size; i++) for (let j = i + 1; j < size; j++) {
      if (adjacency[i][j] !== adjacency[j][i]) throw new Error("La matrice doit être symétrique : le graphe est non orienté.");
    }
    const labels = size === graph.labels.length ? [...graph.labels] : Array.from({ length: size }, (_, i) => `s${i + 1}`);
    const shortLabels = size === graph.shortLabels.length ? [...graph.shortLabels] : [...labels];
    return { adjacency, labels, shortLabels, expected: null };
  }

  function setEditorTab(tab) {
    const matrix = tab === "matrix";
    elements.graph_view.hidden = matrix;
    elements.matrix_view.hidden = !matrix;
    elements.graph_tab.classList.toggle("active", !matrix);
    elements.matrix_tab.classList.toggle("active", matrix);
    elements.graph_tab.setAttribute("aria-selected", String(!matrix));
    elements.matrix_tab.setAttribute("aria-selected", String(matrix));
    if (matrix) syncMatrixInput();
  }

  function applyMatrix() {
    if (running) return;
    try {
      graph = parseMatrixInput(elements.matrix_input.value);
      positions = layout(graph.adjacency.length);
      selectedVertex = null;
      selectedEdge = null;
      pendingEdge = null;
      edgeMode = false;
      elements.edge_mode.classList.remove("active");
      markCustomGraph();
      elements.add_vertex.disabled = graph.adjacency.length >= 64;
      renderEditor();
      renderCounts();
      clearResults("Matrice appliquée · la coloration sera vérifiée indépendamment.");
      elements.matrix_status.className = "matrix-status success";
      elements.matrix_status.textContent = `${graph.adjacency.length} sommets · ${edgePairs().length} arêtes · matrice valide.`;
    } catch (error) {
      elements.matrix_status.className = "matrix-status error";
      elements.matrix_status.textContent = error.message || "Matrice invalide.";
      setStatus(error.message || "Matrice invalide.", "error");
    }
  }

  function loadPreset(key) {
    if (running) return;
    const preset = PRESETS[key];
    if (!preset) return;
    graph = {
      adjacency: preset.graph.adjacency.map(row => [...row]), labels: [...preset.graph.labels],
      shortLabels: [...preset.graph.shortLabels], expected: preset.graph.expected
    };
    positions = layout(graph.adjacency.length);
    selectedVertex = null;
    selectedEdge = null;
    pendingEdge = null;
    edgeMode = false;
    elements.edge_mode.classList.remove("active");
    elements.preset_select.value = key;
    elements.add_vertex.disabled = false;
    syncMatrixInput(true);
    elements.matrix_status.className = "matrix-status";
    elements.matrix_status.textContent = "La matrice décrit un graphe non orienté.";
    renderEditor();
    renderCounts();
    clearResults(`${preset.name} chargé${graph.expected === null ? "" : ` · χ attendu = ${graph.expected}`}.`);
  }

  function renderLegend(colors = []) {
    elements.color_legend.replaceChildren();
    const used = [...new Set(colors)].sort((a, b) => a - b);
    for (const color of used) {
      const chip = document.createElement("span");
      chip.className = "legend-chip";
      const swatch = document.createElement("i");
      swatch.className = "legend-swatch";
      swatch.style.background = colorFor(color);
      const label = document.createElement("span");
      label.textContent = `Couleur ${color}`;
      chip.append(swatch, label);
      elements.color_legend.append(chip);
    }
    if (!used.length) {
      const note = document.createElement("span");
      note.className = "legend-title-note";
      note.textContent = "Les couleurs apparaîtront après une exécution";
      elements.color_legend.append(note);
    }
  }

  function colorFor(color) { return PALETTE[(Math.max(1, color) - 1) % PALETTE.length]; }

  function clientVerify(sourceGraph, colors, count) {
    const n = sourceGraph.adjacency.length;
    const errors = [];
    if (!Array.isArray(colors) || colors.length !== n) return { valid: false, errors: ["Le nombre de couleurs ne correspond pas au nombre de sommets."], used: 0 };
    colors.forEach((color, index) => {
      if (!Number.isInteger(color) || color < 1 || color > count) errors.push(`Le sommet ${index + 1} a une couleur hors de l’intervalle 1..${count}.`);
    });
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        if (sourceGraph.adjacency[i][j] && colors[i] === colors[j]) errors.push(`Les sommets voisins ${i + 1} et ${j + 1} ont la même couleur.`);
      }
    }
    const used = new Set(colors.filter(Number.isInteger)).size;
    if (used !== count) errors.push(`${count} couleurs annoncées, mais ${used} sont utilisées.`);
    return { valid: errors.length === 0, errors, used };
  }

  function renderGraphSvg(svg, sourceGraph, sourcePositions, colors = null, invalidEdges = []) {
    svg.replaceChildren();
    const n = sourceGraph.adjacency.length;
    const pts = sourcePositions.length === n ? sourcePositions : layout(n);
    const edgeLayer = svgElement("g");
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) if (sourceGraph.adjacency[i][j]) {
      const bad = invalidEdges.some(pair => pair[0] === i && pair[1] === j);
      edgeLayer.append(svgElement("line", {
        x1: pts[i].x, y1: pts[i].y, x2: pts[j].x, y2: pts[j].y,
        class: colors ? "result-edge" : "graph-edge", stroke: bad ? "#c74d45" : null,
        "stroke-width": bad ? 4 : null
      }));
    }
    svg.append(edgeLayer);
    const nodeLayer = svgElement("g");
    for (let i = 0; i < n; i++) {
      const color = colors && colors[i] > 0 ? colorFor(colors[i]) : "#ffffff";
      const group = svgElement("g", { class: colors ? "node-group result-node" : "node-group", transform: `translate(${pts[i].x} ${pts[i].y})` });
      const ring = svgElement("circle", { class: "node-ring", r: colors ? 23 : 24, fill: color });
      ring.style.fill = color;
      group.append(ring);
      const label = svgElement("text", { class: "node-label", "font-size": (sourceGraph.shortLabels[i] || sourceGraph.labels[i] || "").length > 7 ? 8.5 : 10.5 });
      label.textContent = sourceGraph.shortLabels[i] || sourceGraph.labels[i] || `v${i + 1}`;
      const title = svgElement("title");
      title.textContent = `${sourceGraph.labels[i]}${colors ? ` · couleur ${colors[i]}` : ""}`;
      group.append(label, title);
      nodeLayer.append(group);
    }
    svg.append(nodeLayer);
  }

  function formatTime(seconds) {
    if (seconds === null || !Number.isFinite(seconds)) return "—";
    if (seconds < 0.000001) return "< 1 µs";
    if (seconds < 0.001) return `${(seconds * 1e6).toFixed(1)} µs`;
    if (seconds < 1) return `${(seconds * 1000).toFixed(2)} ms`;
    return `${seconds.toFixed(2)} s`;
  }

  function createResultCard(mode, record) {
    const info = MODE_INFO[mode];
    const card = document.createElement("article");
    card.className = "result-card";
    const header = document.createElement("div");
    header.className = "result-card-header";
    const titleWrap = document.createElement("div");
    titleWrap.className = "result-card-title";
    const title = document.createElement("strong");
    title.textContent = info.title;
    const sub = document.createElement("small");
    sub.textContent = mode.endsWith("omp") ? `${record.threads} FILS` : "1 FIL";
    titleWrap.append(title, sub);
    const badge = document.createElement("span");
    badge.className = "result-badge";

    if (!record.response || !record.response.ok) {
      badge.classList.add("failed");
      badge.textContent = "AUCUN RÉSULTAT";
      header.append(titleWrap, badge);
      card.append(header);
      const error = document.createElement("div");
      error.className = "card-error";
      error.textContent = record.response?.error?.message || "Impossible de joindre le solveur local.";
      card.append(error);
      return card;
    }

    const response = record.response;
    const raw = response.result;
    const check = clientVerify(record.graph, raw.colors, raw.chromatic_number);
    const verified = check.valid && response.verification?.valid === true && raw.solution_valid === true;
    badge.classList.add(verified ? "valid" : "invalid");
    badge.textContent = verified ? "✓ VÉRIFIÉ" : "ÉCHEC DE VÉRIFICATION";
    header.append(titleWrap, badge);
    card.append(header);

    const conflicts = [];
    if (!check.valid) {
      for (let i = 0; i < record.graph.adjacency.length; i++) {
        for (let j = i + 1; j < record.graph.adjacency.length; j++) {
          if (record.graph.adjacency[i][j] && raw.colors[i] === raw.colors[j]) conflicts.push([i, j]);
        }
      }
    }
    const frame = document.createElement("div");
    frame.className = "mini-graph-frame";
    const svg = svgElement("svg", { class: "mini-graph", viewBox: `0 0 ${WIDTH} ${HEIGHT}`, role: "img", "aria-label": `Coloration du graphe avec le mode ${info.title}` });
    if (verified) renderGraphSvg(svg, record.graph, record.positions, raw.colors);
    else renderGraphSvg(svg, record.graph, record.positions, null, conflicts);
    frame.append(svg);
    card.append(frame);

    const metric = document.createElement("div");
    metric.className = "result-metrics";
    const number = document.createElement("span");
    number.className = "metric-number";
    number.textContent = String(check.used);
    const copy = document.createElement("span");
    copy.className = "metric-copy";
    const claim = document.createElement("strong");
    claim.textContent = info.family === "exact" ? "χ(G) certifié" : "couleurs · borne supérieure";
    const runtime = document.createElement("small");
    runtime.textContent = `Médiane : ${formatTime(response.timing?.median_seconds)}`;
    copy.append(claim, runtime);
    metric.append(number, copy);
    card.append(metric);

    if (!verified) {
      const warning = document.createElement("div");
      warning.className = "proof-strip failed";
      warning.textContent = check.errors[0] || "Le solveur et la vérification indépendante ne concordent pas.";
      card.append(warning);
    }
    if (runExpected !== null && info.family === "exact") {
      const expected = document.createElement("div");
      expected.className = `proof-strip${raw.chromatic_number === runExpected ? "" : " failed"}`;
      expected.textContent = raw.chromatic_number === runExpected ? `✓ Exemple vérifié · χ attendu = ${runExpected}` : `! χ attendu pour cet exemple : ${runExpected}`;
      card.append(expected);
    }
    if (info.family === "exact" && response.proof) {
      const proof = document.createElement("div");
      proof.className = `proof-strip${response.proof.status === "failed" ? " failed" : response.proof.status === "not-needed" ? " skipped" : ""}`;
      proof.innerHTML = "";
      const icon = document.createElement("span");
      icon.className = "proof-check";
      icon.textContent = response.proof.status === "verified" ? "✓" : response.proof.status === "not-needed" ? "·" : response.proof.status === "pending" ? "…" : "!";
      const text = document.createElement("span");
      if (response.proof.status === "pending") {
        text.textContent = "Vérification des bornes exactes…";
      } else if (response.proof.status === "verified") {
        text.textContent = response.proof.lower ? `K=${response.proof.upper.k} réalisable · K=${response.proof.lower.k} impossible` : `K=${response.proof.upper.k} réalisable · vérification inférieure ignorée pour χ=1`;
      } else if (response.proof.status === "not-needed") {
        text.textContent = "Graphe vide · aucune couleur nécessaire";
      } else if (response.proof.status === "incomplete") {
        const reason = response.proof.lower_error?.message || response.proof.upper_error?.message || response.proof.error;
        text.textContent = reason ? `Résultat exact obtenu; vérification incomplète : ${reason}` : "Résultat exact obtenu; la vérification des bornes a échoué ou expiré.";
      } else {
        text.textContent = "La vérification des bornes ne correspond pas au résultat exact.";
      }
      proof.append(icon, text);
      card.append(proof);
    } else if (info.family === "greedy") {
      const note = document.createElement("div");
      note.className = "proof-strip skipped";
      note.textContent = verified ? "✓ Chaque arête relie deux couleurs différentes" : check.errors[0] || "Échec de la vérification de la coloration.";
      card.append(note);
    }
    return card;
  }

  function chartRow(label, value, max, color, formatted) {
    const row = document.createElement("div");
    row.className = "bar-row";
    const name = document.createElement("span");
    name.className = "bar-label";
    name.textContent = label;
    const track = document.createElement("span");
    track.className = "bar-track";
    const fill = document.createElement("span");
    fill.className = "bar-fill";
    fill.style.background = color;
    fill.style.width = `${Math.max(value > 0 ? 2 : 0, max > 0 ? value / max * 100 : 0)}%`;
    track.append(fill);
    const amount = document.createElement("span");
    amount.className = "bar-value";
    amount.textContent = formatted;
    row.append(name, track, amount);
    return row;
  }

  function showEmptyChart(chart, message) {
    chart.replaceChildren();
    chart.classList.add("empty-chart");
    const note = document.createElement("span");
    note.textContent = message;
    chart.append(note);
  }

  function renderBasicChart(chart, entries, emptyMessage, accessor, formatter) {
    const values = entries.map(([, record]) => accessor(record)).filter(value => Number.isFinite(value));
    if (!values.length) {
      showEmptyChart(chart, emptyMessage);
      return;
    }
    chart.replaceChildren();
    chart.classList.remove("empty-chart");
    const max = Math.max(...values, 0);
    for (const [mode, record] of entries) {
      const value = accessor(record);
      if (!Number.isFinite(value)) continue;
      const label = `${MODE_INFO[mode].chart}${mode.endsWith("omp") ? ` · ${record.threads} fils` : ""}`;
      chart.append(chartRow(label, value, max, MODE_INFO[mode].color, formatter(value)));
    }
  }

  function pairedPerformance(family) {
    const seq = results[`${family}-seq`];
    const omp = results[`${family}-omp`];
    if (!seq?.response?.ok || !omp?.response?.ok || seq.response.verification?.valid !== true || omp.response.verification?.valid !== true) return null;
    const sequentialSeconds = seq.response.timing?.median_seconds;
    const parallelSeconds = omp.response.timing?.median_seconds;
    const threads = Math.max(1, omp.threads || 1);
    if (!Number.isFinite(sequentialSeconds) || !Number.isFinite(parallelSeconds) || sequentialSeconds <= 0 || parallelSeconds <= 0) return null;
    return {
      label: `${family === "greedy" ? "Glouton" : "Exact"} · ${threads} fils`,
      speedup: sequentialSeconds / parallelSeconds,
      efficiency: sequentialSeconds / parallelSeconds / threads,
      color: family === "greedy" ? MODE_INFO["greedy-omp"].color : MODE_INFO["exact-omp"].color
    };
  }

  function renderPairedChart(chart, metric, message, formatter) {
    const entries = [pairedPerformance("greedy"), pairedPerformance("exact")].filter(Boolean);
    if (!entries.length) {
      showEmptyChart(chart, message);
      return;
    }
    chart.replaceChildren();
    chart.classList.remove("empty-chart");
    const max = Math.max(...entries.map(entry => entry[metric]), 0);
    for (const entry of entries) chart.append(chartRow(entry.label, entry[metric], max, entry.color, formatter(entry[metric])));
  }

  function renderCharts() {
    const entries = Object.entries(results).filter(([, record]) => record.response?.ok && record.response.verification?.valid === true);
    renderBasicChart(elements.runtime_chart, entries, "Lancez un algorithme pour afficher son temps.", record => record.response.timing?.median_seconds, formatTime);
    renderBasicChart(elements.colors_chart, entries, "Lancez un algorithme pour comparer les colorations.", record => record.response.result.chromatic_number, value => String(value));
    renderPairedChart(elements.speedup_chart, "speedup", "Comparez les modes séquentiels et OpenMP.", value => `${value.toFixed(2)}×`);
    renderPairedChart(elements.efficiency_chart, "efficiency", "Les deux temps d’un même algorithme sont nécessaires.", value => `${(value * 100).toFixed(1)} %`);
  }

  function renderResults() {
    const modes = MODES.filter(mode => results[mode]);
    elements.result_cards.replaceChildren();
    elements.results_empty.hidden = modes.length > 0;
    for (const mode of modes) elements.result_cards.append(createResultCard(mode, results[mode]));
    renderCharts();
    if (modes.length > 0) {
      const n = graph.adjacency.length;
      const m = edgePairs().length;
      const presetName = elements.preset_select.selectedOptions[0]?.textContent || "Graphe";
      elements.result_context.textContent = `${presetName} · ${n} sommets · ${m} arêtes`;
      const latest = results[modes[modes.length - 1]];
      if (latest?.response?.ok) renderLegend(latest.response.result.colors || []);
    }
  }

  function snapshotGraph() {
    return {
      adjacency: graph.adjacency.map(row => [...row]),
      labels: [...graph.labels],
      shortLabels: [...graph.shortLabels],
      expected: graph.expected
    };
  }

  function setRunning(value) {
    running = value;
    for (const control of [elements.preset_select, elements.add_vertex, elements.edge_mode, elements.remove_selected,
      elements.rearrange_graph, elements.clear_graph, elements.graph_tab, elements.matrix_tab, elements.matrix_input,
      elements.apply_matrix, elements.mode_select, elements.threads_input, elements.repeat_select,
      elements.run_selected, elements.compare_all, elements.load_c5]) control.disabled = value;
    if (!value) elements.add_vertex.disabled = graph.adjacency.length >= 64;
  }

  async function runOne(mode, sourceGraph, index, total) {
    const threads = Math.max(1, Math.min(256, Number.parseInt(elements.threads_input.value, 10) || 4));
    const repeat = Number.parseInt(elements.repeat_select.value, 10) || 3;
    setStatus(`Exécution : ${MODE_INFO[mode].title} · ${index} sur ${total}. Les preuves exactes suivent la mesure.`, "loading");
    const apiGraph = { adjacency: sourceGraph.adjacency, labels: sourceGraph.labels };
    let response;
    try {
      const result = await fetch("/api/run", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ graph: apiGraph, mode, threads, repeat })
      });
      const body = await result.json();
      if (!result.ok) throw new Error(body.error || `Le service local a renvoyé l’erreur HTTP ${result.status}.`);
      response = body;
    } catch (error) {
      response = { ok: false, error: { kind: "network", message: error.message || "Impossible de joindre le solveur local." } };
    }
    results[mode] = { response, graph: sourceGraph, positions: positions.map(point => ({ ...point })), threads };
    renderResults();
    if (response?.ok && mode.startsWith("exact-")) {
      response.proof = { status: "pending" };
      renderResults();
      setStatus(`Vérification des bornes exactes : ${MODE_INFO[mode].title}.`, "loading");
      try {
        const proofResponse = await fetch("/api/proof", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ graph: apiGraph, mode, threads, color_count: response.result.chromatic_number })
        });
        const proofBody = await proofResponse.json();
        if (!proofResponse.ok) throw new Error(proofBody.error || `Le service local a renvoyé l’erreur HTTP ${proofResponse.status}.`);
        response.proof = proofBody.proof;
      } catch (error) {
        response.proof = { status: "incomplete", error: error.message || "Impossible de vérifier les bornes exactes." };
      }
      renderResults();
    }
    return response;
  }

  async function runModes(modes) {
    if (running) return;
    const sourceGraph = snapshotGraph();
    if (sourceGraph.adjacency.length > 64) {
      setStatus("L’éditeur accepte au maximum 64 sommets.", "error");
      return;
    }
    setRunning(true);
    results = {};
    runExpected = sourceGraph.expected;
    renderResults();
    let failed = 0;
    let proofIssues = 0;
    try {
      for (let i = 0; i < modes.length; i++) {
        const response = await runOne(modes[i], sourceGraph, i + 1, modes.length);
        if (!response?.ok || response.verification?.valid === false) failed++;
        else if (response.proof && !["verified", "not-needed"].includes(response.proof.status)) proofIssues++;
      }
    } finally {
      setRunning(false);
    }
    if (failed) {
      const passed = modes.length - failed;
      const summary = passed === 1 ? "1 exécution a passé" : `${passed} exécutions ont passé`;
      setStatus(`${summary} les vérifications sur ${modes.length}. Consultez les cartes en échec ou interrompues.`, "error");
    } else if (proofIssues) {
      const message = proofIssues === 1
        ? "Résultats vérifiés; une vérification des bornes exactes n’a pas abouti."
        : `Résultats vérifiés; ${proofIssues} vérifications des bornes exactes n’ont pas abouti.`;
      setStatus(message, "error");
    } else {
      const count = modes.length === 1 ? "1 exécution terminée" : `${modes.length} exécutions terminées`;
      setStatus(`${count}. Les colorations ont été vérifiées sur le graphe.`, "success");
    }
  }

  function populatePresets() {
    for (const [key, preset] of Object.entries(PRESETS)) {
      const option = document.createElement("option");
      option.value = key;
      option.textContent = preset.name;
      elements.preset_select.append(option);
    }
  }

  async function loadLargeExamples() {
    try {
      const response = await fetch("/api/examples", { cache: "no-store" });
      if (!response.ok) throw new Error("Les exemples avancés sont indisponibles.");
      const body = await response.json();
      for (const example of body.examples || []) {
        const source = example.graph;
        if (!source || !Array.isArray(source.adjacency)) continue;
        PRESETS[example.key] = {
          name: example.name,
          graph: {
            adjacency: source.adjacency.map(row => [...row]),
            labels: [...source.labels],
            shortLabels: source.labels.map((label, index) => label.length > 9 ? `v${index + 1}` : label),
            expected: example.expected
          }
        };
        const option = document.createElement("option");
        option.value = example.key;
        option.textContent = example.name;
        elements.preset_select.append(option);
      }
    } catch {
      // Les exemples intégrés restent utilisables si les graphes générés ne sont pas présents.
    }
  }

  elements.preset_select.addEventListener("change", () => loadPreset(elements.preset_select.value));
  elements.graph_tab.addEventListener("click", () => setEditorTab("graph"));
  elements.matrix_tab.addEventListener("click", () => setEditorTab("matrix"));
  elements.matrix_input.addEventListener("input", () => {
    matrixDirty = true;
    elements.matrix_status.className = "matrix-status";
    elements.matrix_status.textContent = "Modifications en attente · appliquez la matrice pour mettre à jour le graphe.";
  });
  elements.apply_matrix.addEventListener("click", applyMatrix);
  elements.add_vertex.addEventListener("click", addVertex);
  elements.rearrange_graph.addEventListener("click", () => {
    if (running) return;
    positions = layout(graph.adjacency.length);
    for (const record of Object.values(results)) record.positions = positions.map(point => ({ ...point }));
    renderEditor();
    renderResults();
    setStatus("Sommets replacés automatiquement.");
  });
  elements.edge_mode.addEventListener("click", () => {
    if (running) return;
    edgeMode = !edgeMode;
    pendingEdge = null;
    selectedEdge = null;
    elements.edge_mode.classList.toggle("active", edgeMode);
    renderEditor();
    setStatus(edgeMode ? "Mode Relier · cliquez sur deux sommets différents." : "Mode Relier désactivé.");
  });
  elements.cancel_edge.addEventListener("click", () => {
    edgeMode = false;
    pendingEdge = null;
    elements.edge_mode.classList.remove("active");
    renderEditor();
    setStatus("Mode Relier désactivé.");
  });
  elements.remove_selected.addEventListener("click", removeSelected);
  elements.clear_graph.addEventListener("click", () => {
    if (running) return;
    graph = { adjacency: [], labels: [], shortLabels: [], expected: 0 };
    positions = [];
    selectedVertex = null;
    selectedEdge = null;
    pendingEdge = null;
    edgeMode = false;
    elements.edge_mode.classList.remove("active");
    elements.preset_select.value = "empty";
    syncMatrixInput(true);
    renderEditor();
    renderCounts();
    clearResults("Graphe effacé. Ajoutez des sommets ou chargez un exemple.");
  });
  elements.run_selected.addEventListener("click", () => runModes([elements.mode_select.value]));
  elements.compare_all.addEventListener("click", () => runModes(MODES));
  elements.load_c5.addEventListener("click", () => loadPreset("c5"));
  elements.editor_graph.addEventListener("pointermove", event => {
    if (!dragging || running) return;
    positions[dragging.index] = pointerPosition(event);
    renderEditor();
  });
  elements.editor_graph.addEventListener("pointerup", event => {
    if (!dragging) return;
    if (elements.editor_graph.hasPointerCapture(event.pointerId)) elements.editor_graph.releasePointerCapture(event.pointerId);
    dragging = null;
  });
  elements.editor_graph.addEventListener("pointercancel", () => { dragging = null; });
  window.addEventListener("keydown", event => {
    if (event.key === "Escape" && edgeMode) elements.cancel_edge.click();
    if ((event.key === "Delete" || event.key === "Backspace") && !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) removeSelected();
  });

  async function checkService() {
    const dot = document.querySelector(".state-dot");
    try {
      const response = await fetch("/api/health", { cache: "no-store" });
      if (!response.ok) throw new Error("Le service du solveur local n’est pas prêt.");
      const health = await response.json();
      dot.classList.add("ready");
      elements.service_status.textContent = `Solveur local prêt · ${health.cpu_threads} fils logiques`;
    } catch {
      dot.classList.add("error");
      elements.service_status.textContent = "Solveur local indisponible";
    }
  }

  populatePresets();
  elements.preset_select.value = "c5";
  positions = layout(graph.adjacency.length);
  syncMatrixInput(true);
  renderCounts();
  renderEditor();
  renderLegend();
  renderResults();
  setStatus("Cycle C₅ chargé · χ attendu = 3.");
  checkService();
  loadLargeExamples();
})();
