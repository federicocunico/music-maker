// Draws the pieces with alphaTab, as sheets for the tests of the reader.
//
//   node tests/sheets/draw.mjs [NAME...]      needs Google Chrome; CHROME gives its place
//
// For each sheet `drawn/<piece>-<what it shows>.pdf`, with a `.json` beside it: which piece it shows and
// where each of its bars is on the paper. The tests read these files and never draw them.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const entry = createRequire(path.join(here, "../../exporter/export.mjs")).resolve("@coderline/alphatab");
const loaded = await import(pathToFileURL(entry).href);
const alphaTab = loaded.model ? loaded : loaded.default;
const FONT = path.join(path.dirname(entry), "font/Bravura.woff2");
const CHROMES = [
  process.env.CHROME,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
];

// What a sheet shows: standard notation, tab, and stems under the tab.
const LAYOUTS = {
  both: [true, true, "Hidden"],
  staff: [true, false, "Hidden"],
  stems: [false, true, "ShowWithBeams"],
  tab: [false, true, "Hidden"],
};
const PAPERS = { a4: [794, 1123], letter: [816, 1056], wide: [1123, 794], a3: [1123, 1587] }; // pixels, 96 an inch
const MARGIN = 48;
// piece, layout, paper, size of the notes, and what else is different about the page: also the signs
// that alphaTab leaves out there
const SHEETS = [
  ["guitar-scales", "staff", "letter", 0.8, { text: "Georgia, serif" }],
  ["guitar-scales", "tab", "a4", 1.2],
  ["guitar-short-notes", "both", "a4", 0.9, { text: "Verdana, sans-serif" }],
  ["guitar-short-notes", "stems", "letter", 1],
  ["guitar-triplets", "both", "letter", 0.7, { grey: true }],
  ["guitar-triplets", "stems", "a4", 1.1, { text: "Georgia, serif" }],
  ["guitar-tuplets", "both", "wide", 1],
  ["guitar-riff-drop-d", "both", "a4", 1.1, { text: "Verdana, sans-serif" }],
  ["guitar-riff-drop-d", "stems", "letter", 0.9, { grey: true }],
  ["guitar-signs", "both", "a4", 1],
  ["guitar-signs", "stems", "wide", 0.8, { text: "Georgia, serif" }],
  ["guitar-beat-signs", "both", "letter", 1],
  ["guitar-grace-notes", "both", "a4", 1.2],
  ["guitar-two-voices", "both", "a4", 1, { text: "Georgia, serif" }],
  ["guitar-seven-strings", "both", "letter", 0.9],
  ["guitar-capo", "both", "a4", 1],
  ["guitar-ties-and-repeats", "both", "a4", 0.8],
  ["guitar-ties-and-repeats", "stems", "letter", 1.1],
  ["guitar-keys", "both", "wide", 0.7, { grey: true }],
  ["guitar-times", "both", "letter", 1],
  ["bass-slap", "both", "letter", 0.8, { grey: true }],
  ["bass-five-strings", "tab", "letter", 1],
  ["piano-two-staves", "staff", "a4", 1],
  ["piano-voices-and-clefs", "staff", "letter", 0.9, { text: "Georgia, serif", left_out: ["staccato"] }],
  ["viola-clefs", "staff", "a4", 1.2],
  ["drums-groove", "staff", "a4", 1],
  ["drums-two-voices", "staff", "letter", 1, { text: "Verdana, sans-serif" }],
  ["drums-kit", "staff", "a4", 1.2],
  ["band", "both", "a4", 0.8],
  ["band", "staff", "a3", 1, { hidden: true, grey: true, left_out: ["bend", "palm"] }],
];

function open(piece, layout, more) {
  const bytes = new Uint8Array(fs.readFileSync(path.join(here, `${piece}.gp`)));
  const score = alphaTab.importer.ScoreLoader.loadScoreFromBytes(bytes, new alphaTab.Settings());
  const [notation, tab] = LAYOUTS[layout];
  for (const staff of score.tracks.flatMap((track) => track.staves)) {
    const strings = staff.stringTuning.tunings.length > 0;
    staff.showStandardNotation = notation || !strings;
    staff.showTablature = tab && strings;
  }
  // A rest for the whole bar is printed as a whole one in any time. Guitar Pro stores its real length.
  for (const beat of score.tracks.flatMap((track) => track.staves.flatMap(loneRests))) {
    Object.assign(beat, { duration: alphaTab.model.Duration.Whole, dots: 0 });
  }
  score.stylesheet.hideEmptyStaves = Boolean(more.hidden);
  return score;
}

function loneRests(staff) {
  const voices = staff.bars.flatMap((bar) => bar.voices);
  return voices.filter((voice) => voice.beats.length === 1 && voice.isRestOnly && !voice.isEmpty).map((voice) => voice.beats[0]);
}

function settingsFor(layout, scale, more) {
  const settings = new alphaTab.Settings();
  Object.assign(settings.core, { engine: "svg", enableLazyLoading: false, useWorkers: false, includeNoteBounds: true });
  settings.display.scale = scale;
  settings.notation.rhythmMode = alphaTab.TabRhythmMode[LAYOUTS[layout][2]];
  const resources = settings.display.resources;
  const black = new alphaTab.model.Color(0, 0, 0, 255);
  for (const part of ["mainGlyphColor", "secondaryGlyphColor", "barNumberColor", "scoreInfoColor"]) resources[part] = black;
  if (!more.grey) resources.staffLineColor = resources.barSeparatorColor = black;
  if (more.text) {
    for (const [element, font] of resources.elementFonts) {
      resources.elementFonts.set(element, alphaTab.model.Font.withFamilyList([more.text], font.size, font.style, font.weight));
    }
    resources.tablatureFont = alphaTab.model.Font.withFamilyList([more.text], resources.tablatureFont.size);
  }
  return settings;
}

function render(score, settings, width) {
  const renderer = new alphaTab.rendering.ScoreRenderer(settings);
  const parts = [];
  renderer.width = width;
  renderer.error.on((error) => {
    throw error;
  });
  renderer.partialRenderFinished.on((part) => parts.push(part));
  renderer.renderScore(score, score.tracks.map((track) => track.index));
  return { parts, systems: renderer.boundsLookup.staffSystems };
}

// Puts what alphaTab drew on pages, without cutting a system in two.
function paginate(parts, height) {
  const placed = [];
  let [page, y] = [1, MARGIN];
  for (const part of parts) {
    if (y + part.height > height - MARGIN && y > MARGIN) [page, y] = [page + 1, MARGIN];
    placed.push({ page, y, from: part.y, to: part.y + part.height, svg: part.renderResult });
    y += part.height;
  }
  return placed;
}

const points = (pixels) => Math.round(pixels * 7.5) / 10;

function barsOf(systems, placed) {
  const boxes = systems.flatMap((system) => system.bars).map((bar) => ({ bar: bar.index, ...bar.realBounds }));
  return boxes.map(({ bar, x, y, w, h }) => {
    const part = placed.find((p) => y + 2 >= p.from && y + 2 < p.to);
    const top = y - part.from + part.y;
    return {
      bar,
      page: part.page,
      x: [points(x + MARGIN), points(x + w + MARGIN)],
      y: [points(top), points(top + h)],
    };
  });
}

function html(placed, [width, height], scale) {
  const pages = Array.from({ length: placed.at(-1).page }, (_, i) => placed.filter((part) => part.page === i + 1));
  const style = `
    @font-face { font-family: alphaTab; src: url(data:font/woff2;base64,${fs.readFileSync(FONT).toString("base64")}) }
    @page { size: ${width}px ${height}px; margin: 0 }
    body { margin: 0 }
    .page { position: relative; width: ${width}px; height: ${height}px; overflow: hidden; break-after: page }
    .page:last-child { break-after: auto }
    .part { position: absolute; left: ${MARGIN}px }
    .at { font-family: alphaTab; font-size: ${36 * scale}px; line-height: 1 }
    .at text { white-space: pre }`;
  const part = ({ y, svg }) => `<div class="part" style="top:${y}px">${svg}</div>`;
  return `<!doctype html><meta charset="utf-8"><style>${style}</style>${pages
    .map((parts) => `<div class="page">${parts.map(part).join("")}</div>`)
    .join("")}`;
}

function print(page, out) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "sheet-"));
  fs.writeFileSync(path.join(folder, "page.html"), page);
  const chrome = CHROMES.find((file) => file && fs.existsSync(file));
  if (!chrome) throw new Error("Google Chrome is needed to draw. Set CHROME to its place.");
  const args = ["--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--disable-pdf-tagging", `--user-data-dir=${folder}/chrome`];
  execFileSync(chrome, [...args, `--print-to-pdf=${out}`, pathToFileURL(path.join(folder, "page.html")).href], {
    stdio: "ignore",
    timeout: 60_000,
  });
  fs.rmSync(folder, { recursive: true, force: true, maxRetries: 5 });
  // The same day in every file, so that drawing again changes nothing that did not change.
  const content = fs.readFileSync(out).toString("latin1").replace(/\(D:\d{14}/g, "(D:20260101000000");
  fs.writeFileSync(out, content, "latin1");
}

const wanted = process.argv.slice(2);
fs.mkdirSync(path.join(here, "drawn"), { recursive: true });
for (const [piece, layout, paper, scale, more = {}] of SHEETS) {
  if (wanted.length && !wanted.includes(piece)) continue;
  const [width, height] = PAPERS[paper];
  const score = open(piece, layout, more);
  const { parts, systems } = render(score, settingsFor(layout, scale, more), width - 2 * MARGIN);
  const placed = paginate(parts, height);
  const name = `${piece}-${layout}${more.hidden ? "-hidden" : ""}${SHEETS.some((s) => s[0] === piece && s[1] === layout && s[2] !== paper) ? `-${paper}` : ""}`;
  const about = {
    piece,
    engraver: "alphaTab",
    layout,
    size: [points(width), points(height)],
    scale,
    ...more,
    bars: barsOf(systems, placed),
  };
  print(html(placed, [width, height], scale), path.join(here, "drawn", `${name}.pdf`));
  fs.writeFileSync(path.join(here, "drawn", `${name}.json`), `${JSON.stringify(about)}\n`);
  console.log(name, `${placed.at(-1).page} pages`);
}
