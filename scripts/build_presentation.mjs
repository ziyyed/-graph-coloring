import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { buildDeck } from "./artifact_deck.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const runtimeModules = process.env.RUNTIME_NODE_MODULES ?? process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const artifactToolUrl = runtimeModules
  ? pathToFileURL(path.join(runtimeModules, "@oai", "artifact-tool", "dist", "artifact_tool.mjs")).href
  : "@oai/artifact-tool";
const { Presentation, PresentationFile } = await import(artifactToolUrl);

function parseCsv(text) {
  const [header, ...lines] = text.trim().split(/\r?\n/);
  const keys = header.split(",");
  return lines.map(line => Object.fromEntries(
    line.split(",").map((value, index) => [keys[index], value]),
  ));
}

async function read(relativePath) {
  return fs.readFile(path.join(root, relativePath), "utf8");
}

const summary = parseCsv(await read("results/performance_summary.csv"));
const exactSelection = JSON.parse(await read("results/exact_selection.json"));
const greedyManifest = [...new Map(
  summary
    .filter(row => row.family === "greedy" && row.mode === "greedy-seq")
    .map(row => [row.graph, { name: row.graph, n: Number(row.vertices), m: Number(row.edges) }]),
).values()].sort((a, b) => a.n - b.n);

async function readEvents(relativePath) {
  return parseCsv(await read(relativePath)).map(event => ({
    task_id: event.task_id,
    depth: event.depth,
    thread_id: event.thread_id,
    start_s: event.start_s,
    end_s: event.end_s,
    duration_s: event.duration_s,
  }));
}

const eventsTwo = await readEvents("results/gantt_2threads.csv");
const eventsFour = await readEvents("results/gantt_4threads.csv");
const presentation = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const result = buildDeck(presentation, {
  summary,
  exactSelection,
  exactManifest: exactSelection,
  greedyManifest,
  events: eventsFour,
  eventsTwo,
  eventsFour,
});
const outputArg = process.argv.indexOf("--output");
const outputPath = outputArg >= 0 && process.argv[outputArg + 1]
  ? path.resolve(process.argv[outputArg + 1])
  : path.join(root, "deliverables", "presentation_coloriage_graphes.pptx");
await fs.mkdir(path.dirname(outputPath), { recursive: true });
await (await PresentationFile.exportPptx(presentation)).save(outputPath);
console.log(`Présentation écrite : ${outputPath} (${result.slideCount} diapositives)`);
