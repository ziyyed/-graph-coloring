const C = {
  bg: "#F5F6F3",
  ink: "#172A3A",
  muted: "#63717D",
  teal: "#0B7A75",
  orange: "#D77A46",
  green: "#5A9B75",
  violet: "#8B6AAE",
  red: "#C14953",
  pale: "#E7ECEF",
  line: "#CBD4D8",
  white: "#FFFFFF",
  navy: "#263648",
};

const COLOR = { 1: C.teal, 2: C.orange, 3: C.green, 4: C.violet, 5: C.red, 6: "#4D7C8A", 7: "#9A7B4F" };
const FONT = "Aptos";

function addText(slide, left, top, width, height, text, options = {}) {
  const shape = slide.shapes.add({
    geometry: "textbox",
    name: options.name,
    position: { left, top, width, height },
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  shape.text = text;
  shape.text.style = {
    typeface: options.typeface ?? FONT,
    fontSize: options.size ?? 24,
    bold: options.bold ?? false,
    italic: options.italic ?? false,
    color: options.color ?? C.ink,
    alignment: options.align ?? "left",
    verticalAlignment: options.valign ?? "middle",
    autoFit: "shrinkText",
    wrap: "square",
    insets: options.insets ?? 0,
  };
  return shape;
}

function addRect(slide, left, top, width, height, fill, options = {}) {
  return slide.shapes.add({
    geometry: options.geometry ?? "rect",
    name: options.name,
    position: { left, top, width, height, rotation: options.rotation ?? 0 },
    fill,
    line: { style: options.lineStyle ?? "solid", fill: options.line ?? fill, width: options.lineWidth ?? 0 },
  });
}

function addSequenceParticipant(slide, x, label, options = {}) {
  const width = options.width ?? 176;
  const headerTop = options.top ?? 154;
  const bodyTop = options.bodyTop ?? 204;
  const bodyBottom = options.bodyBottom ?? 578;
  const shape = addRect(slide, x - width / 2, headerTop, width, 48, C.navy, {
    geometry: "roundRect",
    line: C.navy,
    lineWidth: 1,
  });
  shape.text = label;
  shape.text.style = {
    typeface: FONT,
    fontSize: options.fontSize ?? 18,
    bold: true,
    color: C.white,
    alignment: "center",
    verticalAlignment: "middle",
    autoFit: "shrinkText",
    insets: 4,
  };
  addRect(slide, x - 1, bodyTop, 2, bodyBottom - bodyTop, C.line);
  return x;
}

function addSequenceNote(slide, top, text, options = {}) {
  const left = options.left ?? 82;
  const width = options.width ?? 1116;
  const height = options.height ?? 34;
  const color = options.accent ?? C.pale;
  addRect(slide, left, top, width, height, color, {
    geometry: "roundRect",
    line: options.line ?? C.line,
    lineWidth: 1,
  });
  addText(slide, left + 12, top + 2, width - 24, height - 4, text, {
    size: options.size ?? 18,
    bold: options.bold ?? false,
    color: options.textColor ?? C.ink,
    align: options.align ?? "center",
  });
}

function addSequenceMessage(slide, fromX, toX, y, text, options = {}) {
  if (toX <= fromX) throw new Error("Les messages de séquence doivent aller de gauche à droite.");
  slide.shapes.add({
    geometry: "connector",
    kind: "straight",
    position: { left: fromX, top: y, width: toX - fromX, height: 0 },
    line: { style: options.dashed ? "dashed" : "solid", fill: options.color ?? C.teal, width: 2 },
    tail: { type: "arrow", width: "sm", length: "sm" },
  });
  addText(slide, fromX + 8, y - 31, toX - fromX - 16, 27, text, {
    size: options.size ?? 18,
    bold: options.bold ?? false,
    color: options.textColor ?? C.ink,
    align: "center",
  });
}

function addMachineNote(slide, top = 642) {
  addText(slide, 82, top, 1116, 20,
    "Résultats dépendants de la machine et de sa charge.",
    { size: 14, italic: true, color: C.muted, align: "center" });
}

function addBase(presentation, title, number, section = "COLORIAGE DE GRAPHES") {
  const slide = presentation.slides.add();
  slide.background.fill = C.bg;
  addText(slide, 72, 28, 540, 22, section, { size: 14, bold: true, color: C.teal });
  addText(slide, 72, 56, 1136, 58, title, { size: 42, bold: true, color: C.ink });
  addRect(slide, 72, 126, 1136, 2, C.line);
  addText(slide, 72, 682, 850, 20, "Complexité algorithmique  |  Calcul parallèle et distribué", { size: 13, color: C.muted });
  addText(slide, 1150, 682, 58, 20, String(number).padStart(2, "0"), { size: 13, color: C.muted, align: "right" });
  return slide;
}

function addNotes(slide, text) {
  slide.speakerNotes.text = text;
}

function drawGraph(slide, { labels, edges, colors, left, top, width, height, radius, nodeSize = 66, fontSize = 17 }) {
  const cx = left + width / 2;
  const cy = top + height / 2;
  const r = radius ?? Math.min(width, height) * 0.36;
  const points = labels.map((_, i) => {
    const angle = -Math.PI / 2 + 2 * Math.PI * i / labels.length;
    return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) };
  });
  for (const [u, v] of edges) {
    const a = points[u], b = points[v];
    const dx = b.x - a.x, dy = b.y - a.y;
    const length = Math.sqrt(dx * dx + dy * dy) - nodeSize * 0.72;
    const angle = Math.atan2(dy, dx) * 180 / Math.PI;
    addRect(slide, (a.x + b.x) / 2 - length / 2, (a.y + b.y) / 2 - 2,
      Math.max(1, length), 4, C.muted, { rotation: angle });
  }
  labels.forEach((label, i) => {
    const p = points[i];
    const node = slide.shapes.add({
      geometry: "ellipse",
      name: `sommet-${label}`,
      position: { left: p.x - nodeSize / 2, top: p.y - nodeSize / 2, width: nodeSize, height: nodeSize },
      fill: COLOR[colors[i]] ?? C.teal,
      line: { style: "solid", fill: C.white, width: 2 },
    });
    node.text = label;
    node.text.style = { typeface: FONT, fontSize, bold: true, color: C.white,
      alignment: "center", verticalAlignment: "middle", autoFit: "shrinkText", insets: 2 };
  });
}

function addTable(slide, values, position, columnWidths = undefined) {
  const rows = values.length;
  const columns = values[0].length;
  const table = slide.tables.add({
    rows, columns,
    left: position.left, top: position.top, width: position.width, height: position.height,
    values,
    ...(columnWidths ? { columnWidths } : {}),
  });
  table.borders.assign({ style: "solid", fill: C.line, width: 1 });
  const header = table.cells.block({ row: 0, column: 0, rowCount: 1, columnCount: columns });
  header.fill = C.navy;
  header.textStyle.color = C.white;
  header.textStyle.fontSize = 18;
  header.textStyle.typeface = FONT;
  header.textStyle.bold = true;
  header.textStyle.alignment = "center";
  for (let row = 1; row < rows; row++) {
    const range = table.cells.block({ row, column: 0, rowCount: 1, columnCount: columns });
    range.fill = row % 2 === 0 ? "#EDF2F3" : C.white;
    range.textStyle.color = C.ink;
    range.textStyle.fontSize = 16;
    range.textStyle.typeface = FONT;
  }
  return table;
}

function summaryRow(rows, graph, mode, threads) {
  return rows.find(row => row.graph === graph && row.mode === mode && Number(row.threads) === threads);
}

function formatSeconds(value) {
  return Number(value).toFixed(3).replace(".", ",");
}

function formatMeasuredTime(value) {
  const seconds = Number(value);
  return seconds < 1
    ? `${(seconds * 1000).toFixed(2).replace(".", ",")} ms`
    : `${formatSeconds(seconds)} s`;
}

function lineChart(slide, { left, top, width, height, categories, series, yFormat = "0.00" }) {
  return slide.charts.add("line", {
    position: { left, top, width, height },
    categories,
    series: series.map(item => ({
      name: item.name,
      // Keep literal chart values within Excel's 15 significant-digit limit.
      values: item.values.map(value => Number(Number(value).toPrecision(12))),
      line: { style: item.dash ?? "solid", fill: item.color, width: item.width ?? 3 },
      marker: { symbol: "circle", size: 6, fill: item.color },
    })),
    lineOptions: { smooth: false },
    hasLegend: true,
    legend: { position: "bottom", overlay: false },
    chartFill: C.bg,
    plotAreaFill: C.bg,
    chartLine: { style: "solid", fill: C.bg, width: 0 },
    xAxis: {
      textStyle: { typeface: FONT, fontSize: 14, fill: C.muted },
      line: { style: "solid", fill: C.line, width: 1 },
    },
    yAxis: {
      numberFormatCode: yFormat,
      textStyle: { typeface: FONT, fontSize: 13, fill: C.muted },
      majorGridlines: { style: "solid", fill: C.pale, width: 1 },
      line: { style: "solid", fill: C.line, width: 1 },
    },
  });
}

function addGraphDrawing(slide, { labels, edges, colors, left, top, width, height, radius, nodeSize, fontSize }) {
  drawGraph(slide, { labels, edges, colors, left, top, width, height, radius, nodeSize, fontSize });
}

function exactTables(slide) {
  addTable(slide, [
    ["Méthode", "Temps au pire", "Mémoire auxiliaire"],
    ["Glouton sur matrice", "Θ(n²)", "Θ(n)"],
    ["Décision exacte, K fixé", "O(n Kⁿ)", "Θ(n)"],
    ["Calcul de χ(G)", "O(n · Σ(Kⁿ), K = 1…χ(G))", "Θ(n)"],
  ], { left: 82, top: 184, width: 1116, height: 300 }, [360, 440, 316]);
  addText(slide, 92, 514, 510, 82,
    "La matrice d’adjacence occupe Θ(n²), en plus de la mémoire auxiliaire.",
    { size: 22, bold: true, color: C.ink });
  addRect(slide, 622, 515, 2, 78, C.line);
  addText(slide, 656, 514, 540, 82,
    "Pour χ(G), on teste K = 1, 2, … en séquence. Le premier K faisable est optimal.",
    { size: 22, color: C.ink });
}

function addGantt(slide, events) {
  const threads = [...new Set(events.map(e => Number(e.thread_id)))].sort((a, b) => a - b);
  const total = Math.max(...events.map(e => Number(e.end_s)));
  const compact = threads.length <= 2;
  const x0 = 150, chartWidth = 930, y0 = 210, rowGap = compact ? 182 : 86, barHeight = compact ? 48 : 38;
  const axisY = y0 + threads.length * rowGap - 20;
  addText(slide, 82, 156, 1120, 34,
    `G36, K = 6, ${threads.length} fils. Le traçage séparé journalise les tâches feuilles créées au niveau 2.`,
    { size: 20, color: C.muted });
  threads.forEach((thread, index) => {
    const y = y0 + index * rowGap;
    addText(slide, 72, y - 2, 70, 36, `T${thread}`, { size: 19, bold: true, color: C.ink });
    addRect(slide, x0, y, chartWidth, barHeight, C.pale);
  });
  const tickCount = 6;
  for (let tick = 0; tick <= tickCount; tick++) {
    const time = total * tick / tickCount;
    const x = x0 + time / total * chartWidth;
    addRect(slide, x, y0 - 8, 1, axisY - y0 + 8, C.line);
    const label = `${time.toFixed(2).replace(".", ",")} s`;
    const left = tick === 0 ? x - 4 : (tick === tickCount ? x - 86 : x - 42);
    addText(slide, left, axisY + 6, 86, 25, label,
      { size: 13, color: C.muted, align: tick === 0 ? "left" : (tick === tickCount ? "right" : "center") });
  }
  threads.forEach((thread, index) => {
    const y = y0 + index * rowGap;
    for (const event of events.filter(e => Number(e.thread_id) === thread)) {
      const start = Number(event.start_s), end = Number(event.end_s);
      const width = Math.max(2, (end - start) / total * chartWidth);
      const x = x0 + start / total * chartWidth;
      addRect(slide, x, y + 3, width, barHeight - 6, C.teal, { line: C.white, lineWidth: 1 });
      if (width > 34) {
        addText(slide, x, y + 3, width, barHeight - 6, `T${event.task_id}`,
          { size: 13, bold: true, color: C.white, align: "center" });
      }
    }
  });
  addRect(slide, x0, axisY, chartWidth, 2, C.muted);
  addRect(slide, 150, 640, 20, 14, C.teal);
  addText(slide, 180, 632, 235, 28, "Tâche exécutée", { size: 16, color: C.muted });
  addRect(slide, 430, 640, 20, 14, C.pale);
  addText(slide, 460, 632, 650, 28, "Aucune tâche feuille journalisée, attente comprise", { size: 16, color: C.muted });
}

export function buildDeck(presentation, data) {
  presentation.theme.defaultFont = FONT;
  const { summary, exactSelection, exactManifest, greedyManifest, events, eventsTwo, eventsFour } = data;
  const exactLargest = exactSelection.reduce((a, b) => a.n > b.n ? a : b);
  const exactName = exactLargest.name;
  const greedyLargest = greedyManifest.reduce((a, b) => a.n > b.n ? a : b);
  const greedyName = greedyLargest.name;
  const threadCategories = ["1", "2", "4", "8"];
  const sourceGeneral = "Sources : sujet de projet « Le problème du coloriage de graphes », sections 1 à 11 ; fiche d'évaluation générale.";
  const sourceComplexity = "Sources : sujet de projet, sections 6 à 8 ; fiche d'évaluation de Complexité algorithmique.";
  const sourceParallel = "Sources : sujet de projet, section 9 ; fiche d'évaluation de Calcul parallèle et distribué.";

  // 1. Minimal cover.
  {
    const slide = presentation.slides.add();
    slide.background.fill = C.bg;
    addRect(slide, 82, 116, 7, 420, C.teal);
    addText(slide, 124, 154, 930, 30, "PROJET UNIVERSITAIRE", { size: 16, bold: true, color: C.teal });
    addText(slide, 124, 224, 1020, 142, "Le coloriage\nde graphes", { size: 62, bold: true, color: C.ink });
    addText(slide, 124, 402, 990, 48, "Complexité algorithmique et parallélisation OpenMP", { size: 26, color: C.muted });
    addRect(slide, 124, 514, 500, 2, C.line);
    addText(slide, 124, 542, 900, 50, "Implémentations, analyse et étude expérimentale", { size: 21, color: C.ink });
    addText(slide, 124, 614, 1080, 28, "Zied Chouk, Chayma Hakouna et Wirak Jemli", { size: 17, color: C.muted });
    addNotes(slide, `Présentation de projet. ${sourceGeneral}`);
  }

  // 2. Problem statement.
  {
    const slide = addBase(presentation, "Colorier sous contraintes", 2);
    addText(slide, 92, 176, 480, 40, "Le modèle", { size: 27, bold: true, color: C.teal });
    addText(slide, 92, 228, 480, 168,
      "Un sommet représente un objet.\nUne arête représente une incompatibilité.\nUne couleur représente une ressource ou un créneau.",
      { size: 26, color: C.ink });
    addRect(slide, 626, 176, 2, 395, C.line);
    addText(slide, 676, 176, 480, 40, "Deux objectifs distincts", { size: 27, bold: true, color: C.teal });
    addText(slide, 676, 228, 470, 128,
      "Coloration valide\nAucune arête ne relie deux sommets de même couleur.",
      { size: 24, color: C.ink });
    addText(slide, 676, 390, 470, 132,
      "Coloration optimale\nElle utilise le minimum de couleurs : χ(G).",
      { size: 24, color: C.ink });
    addText(slide, 92, 572, 1060, 54,
      "La décision « G est-il coloriable avec K couleurs ? » est NP-complète pour K ≥ 3.",
      { size: 22, bold: true, color: C.orange });
    addNotes(slide, `Définir G=(V,E), sommets adjacents, coloration propre, graphe complet, degré et nombre chromatique. Distinguer la décision à K couleurs de l'optimisation. ${sourceGeneral}`);
  }

  // 3. Five-cycle graph.
  {
    const slide = addBase(presentation, "Exemple théorique : le cycle C₅", 3);
    addText(slide, 82, 180, 390, 150,
      "V = {v₁, v₂, v₃, v₄, v₅}\n\nE = {(v₁,v₂), (v₂,v₃), (v₃,v₄), (v₄,v₅), (v₅,v₁)}",
      { size: 21, color: C.ink });
    addText(slide, 82, 420, 370, 94, "Coloration valide :\n(1, 2, 1, 2, 3)", { size: 25, bold: true, color: C.teal });
    addGraphDrawing(slide, {
      labels: ["v₁", "v₂", "v₃", "v₄", "v₅"],
      edges: [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0]],
      colors: [1, 2, 1, 2, 3], left: 560, top: 160, width: 590, height: 460, radius: 178, nodeSize: 72,
    });
    addText(slide, 900, 606, 220, 38, "χ(C₅) = 3", { size: 26, bold: true, color: C.ink, align: "center" });
    addNotes(slide, `Le cycle impair ne peut pas être colorié avec deux couleurs. La coloration affichée utilise trois couleurs, donc elle est optimale. ${sourceGeneral}`);
  }

  // 4. Greedy trace.
  {
    const slide = addBase(presentation, "Trace gloutonne sur C₅", 4);
    addTable(slide, [
      ["Sommet", "Couleurs déjà prises par les voisins", "Choix"],
      ["v₁", "aucune", "1"],
      ["v₂", "1", "2"],
      ["v₃", "2", "1"],
      ["v₄", "1", "2"],
      ["v₅", "1 et 2", "3"],
    ], { left: 82, top: 174, width: 1110, height: 360 }, [150, 720, 180]);
    addText(slide, 92, 568, 1090, 58,
      "Optimalité : un cycle impair n'est pas biparti. Deux couleurs échouent, trois suffisent.",
      { size: 22, bold: true, color: C.teal });
    addNotes(slide, `Cette trace est distincte de l'exemple réel d'emploi du temps présenté plus loin. Elle sert à illustrer l'ordre de parcours et la preuve d'optimalité. ${sourceGeneral}`);
  }

  // 5. Greedy method.
  {
    const slide = addBase(presentation, "Méthode gloutonne", 5);
    addText(slide, 86, 174, 505, 48, "Choix local", { size: 28, bold: true, color: C.teal });
    addText(slide, 86, 230, 505, 276,
      "1. Parcourir les sommets dans l'ordre fixé.\n\n2. Examiner les couleurs des voisins déjà traités.\n\n3. Affecter la plus petite couleur disponible.",
      { size: 23, color: C.ink });
    addRect(slide, 640, 178, 2, 380, C.line);
    addText(slide, 690, 176, 490, 54, "Garantie et limite", { size: 27, bold: true, color: C.teal });
    addText(slide, 690, 238, 468, 190,
      "Chaque étape respecte les arêtes déjà traitées.\n\nLe résultat est valide. Son nombre de couleurs dépend de l'ordre et peut dépasser χ(G).",
      { size: 23, color: C.ink });
    addText(slide, 690, 474, 450, 46, "Temps avec matrice : Θ(n²)", { size: 26, bold: true, color: C.orange });
    addNotes(slide, `La matrice impose un parcours complet des n voisins potentiels pour chacun des n sommets. La complexité reste quadratique même lorsque le graphe ne contient aucune arête. ${sourceComplexity}`);
  }

  // 6. Exact method.
  {
    const slide = addBase(presentation, "Retour sur trace", 6);
    addText(slide, 82, 175, 515, 50, "Retour arrière (backtracking), test à K fixé", { size: 24, bold: true, color: C.teal });
    addText(slide, 82, 230, 510, 300,
      "Essayer une couleur au sommet courant.\n\nSi aucun voisin n'a cette couleur, descendre d'un niveau.\n\nSi toutes les couleurs échouent, annuler l'affectation et remonter.",
      { size: 23, color: C.ink });
    addRect(slide, 632, 180, 2, 378, C.line);
    addText(slide, 680, 176, 470, 52, "Recherche de χ(C₅)", { size: 27, bold: true, color: C.teal });
    addText(slide, 680, 242, 470, 244,
      "K = 1 : échec, car une arête impose deux couleurs.\n\nK = 2 : les contraintes du cycle impair épuisent les branches.\n\nK = 3 : une solution existe.",
      { size: 22, color: C.ink });
    addText(slide, 680, 510, 470, 52, "χ(C₅) = 3", { size: 28, bold: true, color: C.orange });
    addNotes(slide, `Une solution trouvée à K ne prouve pas à elle seule la minimalité. On teste les K croissants ; l'échec pour K=1 et K=2, puis la réussite à K=3, certifient χ(C₅)=3. Le glouton borne supérieurement la recherche. ${sourceComplexity}`);
  }

  // 7. Complexity.
  {
    const slide = addBase(presentation, "Complexité temporelle et spatiale des algorithmes", 7);
    exactTables(slide);
    addNotes(slide, `La matrice commune occupe Θ(n²) octets. Pour le glouton, chaque sommet entraîne le balayage complet d'une ligne de n cases. Pour le test exact à K fixé, l'arbre a au plus Kⁿ affectations candidates et chaque contrôle peut examiner n voisins, d'où O(n Kⁿ). Calculer χ(G) relance ces tests successivement de K=1 à χ(G). Le premier K faisable certifie l'optimalité. L'espace auxiliaire séquentiel reste Θ(n) pour les couleurs et la pile. Le cas moyen dépend de la famille de graphes, de l'ordre des sommets et de l'exploration effective; il n'existe pas une borne moyenne universelle. ${sourceComplexity}`);
  }

  // 8. Parallel greedy.
  {
    const slide = addBase(presentation, "Le glouton OpenMP se synchronise à chaque sommet", 8);
    const x = [172, 407, 642, 877, 1112];
    const participants = ["Fil maître", "Équipe OpenMP", "Matrice A", "Marques interdites", "Couleurs affectées"];
    participants.forEach((label, i) => addSequenceParticipant(slide, x[i], label));

    addSequenceNote(slide, 211, "Pour chaque sommet v, la boucle externe reste séquentielle.", { size: 18 });
    addSequenceMessage(slide, x[0], x[3], 273, "single : effacer les marques");
    addSequenceNote(slide, 292, "Barrière implicite du single", { height: 30, size: 16 });
    addSequenceMessage(slide, x[0], x[1], 347, "omp for : répartir u", { bold: true });
    addSequenceMessage(slide, x[1], x[2], 391, "lire A[v,u]");
    addSequenceMessage(slide, x[1], x[3], 431, "écriture atomique : couleur interdite", { color: C.orange, size: 16 });
    addSequenceNote(slide, 449, "Barrière implicite du omp for : toutes les marques sont visibles", { height: 30, size: 16 });
    addSequenceMessage(slide, x[0], x[4], 515, "single : choisir puis écrire la première couleur libre", { bold: true });
    addSequenceNote(slide, 534, "Barrière implicite du single avant le sommet suivant", { height: 30, size: 16 });
    addSequenceNote(slide, 584, "3 barrières implicites par sommet : les deux single et le omp for.", {
      height: 48, size: 20, bold: true, accent: "#E6F1EF", line: C.teal, textColor: C.teal,
    });
    addNotes(slide, `La boucle externe conserve l'ordre des sommets car la couleur de v dépend des précédents. Un single remet d'abord forbidden à zéro. omp for distribue les colonnes u de la ligne A[v,u]. Plusieurs fils peuvent interdire la même couleur, donc atomic write protège cette marque. La barrière du omp for termine le balayage avant qu'un single choisisse la première couleur libre et l'affecte à v. Les deux single et le omp for ont chacun une barrière implicite. ${sourceParallel}`);
  }

  // 9. Tasks and synchronization.
  {
    const slide = addBase(presentation, "Les tâches isolent les branches du retour arrière exact", 9);
    const x = [166, 355, 544, 733, 922, 1111];
    addRect(slide, 496, 326, 474, 151, "#EDF4F3", { line: "#C7D8D6", lineWidth: 1 });
    const participants = [
      "Fil racine", "Ordonnanceur", "Fil A", "Fil B",
      "Graphe partagé", "Résultat partagé",
    ];
    participants.forEach((label, i) => addSequenceParticipant(slide, x[i], label, {
      width: 164, fontSize: 18, bodyTop: 202, bodyBottom: 584,
    }));
    addSequenceNote(slide, 210, "Chaque branche reçoit une copie indépendante du tableau de couleurs.", { size: 18 });
    addSequenceMessage(slide, x[0], x[1], 267, "task : copie privée A");
    addSequenceMessage(slide, x[0], x[1], 302, "task : copie privée B");
    addSequenceMessage(slide, x[1], x[2], 345, "planifier A");
    addSequenceMessage(slide, x[1], x[3], 380, "planifier B");
    addSequenceMessage(slide, x[2], x[4], 421, "tester une couleur, lire le graphe");
    addSequenceMessage(slide, x[3], x[4], 453, "tester une couleur, lire le graphe");
    addSequenceMessage(slide, x[2], x[5], 493, "critical : copier la solution", { size: 16 });
    addSequenceMessage(slide, x[2], x[5], 526, "atomic write : solution_trouvee = 1", { color: C.orange, size: 16 });
    addSequenceNote(slide, 545, "Les autres branches lisent le drapeau atomique et arrêtent leur recherche.", { height: 30, size: 16 });
    addSequenceNote(slide, 583, "taskwait : le parent attend ses tâches enfants", { height: 30, size: 16 });
    addText(slide, 82, 623, 1116, 27,
      "Profondeur configurable : 1 à 4 ; plafond : 8 192 tâches. Au plafond, la branche continue localement.",
      { size: 16, color: C.muted, align: "center" });
    addNotes(slide, `parallel forme l'équipe et single lance la racine. Le graphe reste partagé en lecture seule. Chaque branche reçoit son propre tableau de couleurs, transmis à la tâche avec firstprivate. L'ordonnanceur peut exécuter ces branches sur différents fils. À la solution complète, critical protège la copie du tableau gagnant et atomic write publie solution_found après cette copie. Les autres branches lisent ce drapeau atomique et quittent leur recherche de façon coopérative; aucun omp cancel n'est utilisé. taskwait attend les enfants avant la fin de l'appel parent. La création de tâches s'arrête à la profondeur configurée, de 1 à 4, ou au plafond de 8 192. Les autres branches continuent localement. ${sourceParallel}`);
  }

  // 10. Real-world example.
  {
    const slide = addBase(presentation, "Application réelle : emploi du temps", 10);
    addGraphDrawing(slide, {
      // Short labels stay legible inside the fixed-size graph nodes; full names
      // are defined in the speaker notes and the accompanying exam table.
      labels: ["Algo", "BD", "Syst.", "Maths", "Réseau", "IA"],
      edges: [[0,1],[0,2],[1,2],[1,3],[2,4],[3,5],[4,5]],
      colors: [1,2,3,1,1,2], left: 72, top: 155, width: 640, height: 470, radius: 175, nodeSize: 84, fontSize: 14,
    });
    addText(slide, 738, 178, 410, 46, "Trois créneaux", { size: 28, bold: true, color: C.teal });
    addTable(slide, [
      ["Créneau", "Examens"],
      ["1", "Algo, Maths, Réseaux"],
      ["2", "BD, IA"],
      ["3", "Systèmes"],
    ], { left: 738, top: 240, width: 420, height: 250 }, [115, 300]);
    addText(slide, 738, 526, 410, 80, "Chaque arête relie deux examens qui partagent un étudiant.", { size: 19, color: C.muted });
    addNotes(slide, `Les six sommets sont Algorithmique, Bases de données, Systèmes d'exploitation, Mathématiques, Réseaux et Intelligence artificielle. La matrice contient 7 conflits. Une couleur représente un créneau. ${sourceGeneral}`);
  }

  // 11. Exact measurements and experimental setup.
  {
    const slide = addBase(presentation, "Mesures exactes et protocole", 11);
    addTable(slide, [
      ["Graphe", "Séquentiel", "1 fil", "2 fils", "4 fils", "8 fils"],
      ...exactSelection.map(graph => [
        graph.name,
        formatMeasuredTime(summaryRow(summary, graph.name, "exact-seq", 1).mean_seconds),
        ...[1, 2, 4, 8].map(p => formatMeasuredTime(summaryRow(summary, graph.name, "exact-omp", p).mean_seconds)),
      ]),
    ], { left: 82, top: 174, width: 1110, height: 236 }, [120, 198, 198, 198, 198, 198]);
    addText(slide, 94, 438, 1060, 138,
      "Mesures : 1 échauffement, puis 5 répétitions, avec 1, 2, 4 et 8 fils.\nLes mêmes graphes sont chargés une fois ; l’entrée et la vérification sont hors chronométrage.\nUn lot amortit la granularité de l’horloge sur les petits cas.",
      { size: 21, color: C.ink });
    addNotes(slide, `Les lignes G20 à G36 sont les instances exactes retenues après calibration séquentielle sous 60 secondes. Les temps sont des moyennes en millisecondes pour les petits cas et en secondes pour les autres. Un échauffement précède cinq répétitions à 1, 2, 4 et 8 fils. Le chargement et la validation sont hors chronométrage ; un lot amortit la granularité de l'horloge sur les petits cas. ${sourceParallel}`);
  }

  // 12. Runtime chart pair.
  {
    const greedy4Speedup = Number(summaryRow(summary, greedyName, "greedy-omp", 4).speedup_vs_sequential);
    const exact4Speedup = Number(summaryRow(summary, exactName, "exact-omp", 4).speedup_vs_sequential);
    const finding = greedy4Speedup < 1 && exact4Speedup > 1
      ? "À 4 fils, le glouton ralentit et l’exact accélère"
      : "Temps moyen selon l’algorithme et le nombre de fils";
    const slide = addBase(presentation, finding, 12);
    addText(slide, 78, 152, 530, 34, `Glouton sur ${greedyName}`, { size: 22, bold: true, color: C.teal, align: "center" });
    addText(slide, 668, 152, 530, 34, `Retour arrière exact sur ${exactName}`, { size: 22, bold: true, color: C.orange, align: "center" });
    const greedySequential = Number(summaryRow(summary, greedyName, "greedy-seq", 1).mean_seconds);
    const greedyParallel = [1,2,4,8].map(p => Number(summaryRow(summary, greedyName, "greedy-omp", p).mean_seconds));
    const exactSequential = Number(summaryRow(summary, exactName, "exact-seq", 1).mean_seconds);
    const exactParallel = [1,2,4,8].map(p => Number(summaryRow(summary, exactName, "exact-omp", p).mean_seconds));
    lineChart(slide, { left: 52, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "OpenMP", values: greedyParallel, color: C.teal }], yFormat: "0.000" });
    lineChart(slide, { left: 654, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "OpenMP", values: exactParallel, color: C.orange }], yFormat: "0.000" });
    addText(slide, 62, 600, 540, 32,
      `Référence séquentielle : ${formatSeconds(greedySequential)} s`,
      { size: 17, color: C.muted, align: "center" });
    addText(slide, 662, 600, 540, 32,
      `Référence séquentielle : ${formatSeconds(exactSequential)} s`,
      { size: 17, color: C.muted, align: "center" });
    addMachineNote(slide, 638);
    addNotes(slide, `Sur ${greedyName}, le glouton passe de ${formatSeconds(greedySequential)} s en séquentiel à ${formatSeconds(greedyParallel[2])} s à quatre fils. Sur ${exactName}, le retour arrière passe de ${formatSeconds(exactSequential)} s à ${formatSeconds(exactParallel[2])} s. Les barrières pénalisent le glouton, tandis que les tâches donnent plus de travail parallèle à la recherche exacte. Ces moyennes dépendent de la machine. ${sourceParallel}`);
  }

  // 13. Speedup.
  {
    const exactSpeedup8 = Number(summaryRow(summary, exactName, "exact-omp", 8).speedup_vs_sequential);
    const slide = addBase(presentation, `Retour arrière exact sur ${exactName} : S(8) = ${exactSpeedup8.toFixed(2).replace(".", ",")}`, 13);
    addText(slide, 78, 152, 530, 34, `Glouton sur ${greedyName}`, { size: 22, bold: true, color: C.teal, align: "center" });
    addText(slide, 668, 152, 530, 34, `Retour arrière exact sur ${exactName}`, { size: 22, bold: true, color: C.orange, align: "center" });
    const ideal = [1,2,4,8];
    const greedyS = ideal.map(p => Number(summaryRow(summary, greedyName, "greedy-omp", p).speedup_vs_sequential));
    const exactS = ideal.map(p => Number(summaryRow(summary, exactName, "exact-omp", p).speedup_vs_sequential));
    lineChart(slide, { left: 52, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "Mesuré", values: greedyS, color: C.teal }, { name: "Idéal", values: ideal, color: C.navy, dash: "dashed", width: 2 }], yFormat: "0.0" });
    lineChart(slide, { left: 654, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "Mesuré", values: exactS, color: C.orange }, { name: "Idéal", values: ideal, color: C.navy, dash: "dashed", width: 2 }], yFormat: "0.0" });
    addText(slide, 82, 602, 1100, 32, "Accélération : S(p) = Tₛ / Tₚ", { size: 20, bold: true, color: C.ink, align: "center" });
    addMachineNote(slide, 638);
    addNotes(slide, `La ligne pointillée représente l'idéal S(p)=p. Pour ${exactName}, S(4)=${Number(summaryRow(summary, exactName, "exact-omp", 4).speedup_vs_sequential).toFixed(2)} et S(8)=${exactSpeedup8.toFixed(2)}. Pour ${greedyName}, S(4)=${Number(summaryRow(summary, greedyName, "greedy-omp", 4).speedup_vs_sequential).toFixed(3)}. Ce sont des mesures de ces instances sur cette machine, pas des garanties. ${sourceParallel}`);
  }

  // 14. Efficiency.
  {
    const greedyE = [1,2,4,8].map(p => Number(summaryRow(summary, greedyName, "greedy-omp", p).efficiency));
    const exactE = [1,2,4,8].map(p => Number(summaryRow(summary, exactName, "exact-omp", p).efficiency));
    const allBelowIdeal = [...greedyE, ...exactE].every(value => value <= 1);
    const title = allBelowIdeal
      ? "L’efficacité reste sous la référence idéale"
      : "Efficacité selon l’algorithme et le nombre de fils";
    const slide = addBase(presentation, title, 14);
    addText(slide, 78, 152, 530, 34, `Glouton sur ${greedyName}`, { size: 22, bold: true, color: C.teal, align: "center" });
    addText(slide, 668, 152, 530, 34, `Retour arrière exact sur ${exactName}`, { size: 22, bold: true, color: C.orange, align: "center" });
    lineChart(slide, { left: 52, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "Mesurée", values: greedyE, color: C.teal }, { name: "Efficacité idéale", values: [1,1,1,1], color: C.navy, dash: "dashed", width: 2 }], yFormat: "0.0" });
    lineChart(slide, { left: 654, top: 190, width: 560, height: 400, categories: threadCategories,
      series: [{ name: "Mesurée", values: exactE, color: C.orange }, { name: "Efficacité idéale", values: [1,1,1,1], color: C.navy, dash: "dashed", width: 2 }], yFormat: "0.0" });
    addText(slide, 82, 602, 1100, 32, "Efficacité : E(p) = S(p) / p", { size: 20, bold: true, color: C.ink, align: "center" });
    addMachineNote(slide, 638);
    addNotes(slide, `Sur ${exactName}, l'efficacité mesurée est E(4)=${exactE[2].toFixed(2)} et E(8)=${exactE[3].toFixed(2)}. Elle diminue lorsque le nombre de fils augmente, notamment à cause du coût des tâches et de l'équilibrage des sous-arbres. Ces valeurs sont propres aux graphes et à la machine testés. ${sourceParallel}`);
  }

  // 15. Scaling.
  {
    const slide = addBase(presentation, "La taille seule ne prédit pas le temps de calcul", 15);
    addText(slide, 78, 152, 530, 34, "Glouton : p=1 et OpenMP p=4", { size: 22, bold: true, color: C.teal, align: "center" });
    addText(slide, 668, 152, 530, 34, "Retour arrière : p=1 et OpenMP p=4", { size: 22, bold: true, color: C.orange, align: "center" });
    const greedySeq = greedyManifest.map(x => Number(summaryRow(summary, x.name, "greedy-seq", 1).mean_seconds));
    const greedyOmp = greedyManifest.map(x => Number(summaryRow(summary, x.name, "greedy-omp", 4).mean_seconds));
    const greedyCats = greedyManifest.map(x => x.n.toLocaleString("fr-FR"));
    const exactSeq = exactSelection.map(x => Number(summaryRow(summary, x.name, "exact-seq", 1).mean_seconds));
    const exactOmp = exactSelection.map(x => Number(summaryRow(summary, x.name, "exact-omp", 4).mean_seconds));
    const exactCats = exactSelection.map(x => String(x.n));
    lineChart(slide, { left: 52, top: 190, width: 560, height: 400, categories: greedyCats,
      series: [{ name: "Séquentiel", values: greedySeq, color: C.navy }, { name: "OpenMP 4", values: greedyOmp, color: C.teal }], yFormat: "0.000" });
    lineChart(slide, { left: 654, top: 190, width: 560, height: 400, categories: exactCats,
      series: [{ name: "Séquentiel", values: exactSeq, color: C.navy }, { name: "OpenMP 4", values: exactOmp, color: C.orange }], yFormat: "0.000" });
    addMachineNote(slide, 620);
    addNotes(slide, `Les tailles exactes sont choisies par le pilote séquentiel de 60 secondes. Les tailles gloutonnes vont jusqu'à 12 000 sommets. Chaque panneau a sa propre échelle verticale. Les durées dépendent de la machine. ${sourceParallel}`);
  }

  // 16. Gantt, two threads.
  {
    const slide = addBase(presentation, "Ordonnancement Gantt des tâches — 2 fils", 16);
    addGantt(slide, eventsTwo ?? events);
    addNotes(slide, `Gantt distinct des mesures de performance. La trace utilise G36, K=6 et une profondeur de tâches 2. Les barres turquoise sont les tâches feuilles journalisées ; les bandes grises signifient qu'aucune tâche feuille n'a été journalisée sur ce thread pendant cet intervalle. Ces intervalles comprennent les attentes et les périodes sans travail disponible. ${sourceParallel}`);
  }

  // 17. Gantt, four threads.
  {
    const slide = addBase(presentation, "Ordonnancement Gantt des tâches — 4 fils", 17);
    addGantt(slide, eventsFour ?? events);
    addNotes(slide, `Gantt distinct des mesures de performance. La trace utilise G36, K=6 et une profondeur de tâches 2. Les barres turquoise sont les tâches feuilles journalisées ; les bandes grises signifient qu'aucune tâche feuille n'a été journalisée sur ce thread pendant cet intervalle. Ces intervalles comprennent les attentes et les périodes sans travail disponible. ${sourceParallel}`);
  }

  // 18. Applications and close.
  {
    const slide = addBase(presentation, "Applications et conclusion", 18);
    addTable(slide, [
      ["Domaine", "Sommet", "Arête", "Couleur"],
      ["Examens", "Examen", "Étudiant commun", "Créneau"],
      ["Télécommunications", "Émetteur", "Interférence", "Fréquence"],
      ["Compilation", "Variable", "Durées de vie chevauchées", "Registre"],
      ["Industrie", "Tâche", "Incompatibilité", "Machine ou période"],
    ], { left: 82, top: 172, width: 1110, height: 300 }, [220, 250, 390, 250]);
    addText(slide, 92, 526, 1080, 88,
      "Le glouton donne vite une solution valide. Le retour arrière certifie l'optimum. OpenMP exploite les voisins indépendants et les branches de recherche, avec des gains qui dépendent de la charge et des synchronisations.",
      { size: 22, color: C.ink });
    addNotes(slide, `Conclusion : présenter les compromis entre méthode heuristique et méthode exacte, puis interpréter les résultats mesurés. Exemples d'applications : télécommunications, allocation de registres dans les compilateurs et planification industrielle. ${sourceGeneral} ${sourceComplexity} ${sourceParallel}`);
  }

  return { exactName, greedyName, slideCount: presentation.slides.items.length };
}
