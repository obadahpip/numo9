#!/usr/bin/env node
/**
 * i18n-route-namespaces (X-01-T10): which catalogue namespaces each app route segment needs.
 *
 *   node scripts/i18n-route-namespaces.mjs            # write src/i18n/routeNamespaces.json
 *   node scripts/i18n-route-namespaces.mjs --check    # exit 1 if the committed file is stale
 *   node scripts/i18n-route-namespaces.mjs --report [--budget 60]
 *                                                     # gzip size per segment and locale (kB);
 *                                                     # exit 1 if one is over the budget
 *
 * For every `page.tsx` / `layout.tsx` under `src/app` it follows the static imports inside `src`
 * (`@/…` and relative; `@numo9/ui` takes its texts as props) and collects the first two parts of
 * the message ids defined on the way (`id: "sales.invoice.title"` → `sales.invoice`). Pages are grouped by
 * route segment (up to three fixed parts: `/o/[org]/sales/invoices/…` → `o/sales/invoices`,
 * `/console/packages` → `console/packages`), with the namespaces of every layout above the page.
 * The root layout sends a request only the namespaces of its longest matching segment
 * (src/web/clientMessages.ts); a route not in the file gets the whole catalogue (never a missing
 * message). The public website `(web)` keeps its own namespaces (Q-01-T09).
 */
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const SRC = join(ROOT, "src");
const APP = join(SRC, "app");
export const OUTPUT = join(SRC, "i18n", "routeNamespaces.json");
const MESSAGES = join(ROOT, "messages");

const IMPORT =
  /(?:import|export)\s[^;]*?\sfrom\s*["']([^"']+)["']|import\(\s*["']([^"']+)["']\s*\)|^import\s+["']([^"']+)["']/gm;
// The first two parts of a message id: `sales.invoice.title` → `sales.invoice` (the unit sent).
const MESSAGE_ID = /\bid:\s*["']([a-z][A-Za-z0-9]*\.[A-Za-z0-9]+)(?:\.[A-Za-z0-9.]+)?["']/g;
const EXTENSIONS = [".ts", ".tsx", "/index.ts", "/index.tsx"];
const SPECIAL_FILES = ["layout.tsx", "template.tsx", "error.tsx", "loading.tsx", "not-found.tsx"];

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, out);
    else if (/\.(ts|tsx)$/.test(name) && !/\.(test|stories)\.(ts|tsx)$/.test(name)) out.push(path);
  }
  return out;
}

function resolveImport(from, specifier) {
  let base;
  if (specifier.startsWith("@/")) base = join(SRC, specifier.slice(2));
  else if (specifier.startsWith(".")) base = resolve(dirname(from), specifier);
  else return null;
  if (existsSync(base) && statSync(base).isFile()) return base;
  for (const ext of EXTENSIONS) if (existsSync(base + ext)) return base + ext;
  return null;
}

export function analyse(files = walk(SRC)) {
  const graph = new Map();
  for (const file of files) {
    const text = readFileSync(file, "utf8");
    const imports = new Set();
    for (const match of text.matchAll(IMPORT)) {
      const target = resolveImport(file, match[1] ?? match[2] ?? match[3]);
      if (target) imports.add(target);
    }
    const namespaces = new Set([...text.matchAll(MESSAGE_ID)].map((m) => m[1]));
    graph.set(file, { imports, namespaces });
  }
  return graph;
}

function reachableNamespaces(graph, entry) {
  const seen = new Set();
  const namespaces = new Set();
  const stack = [entry];
  while (stack.length) {
    const file = stack.pop();
    if (seen.has(file) || !graph.has(file)) continue;
    seen.add(file);
    const node = graph.get(file);
    for (const ns of node.namespaces) namespaces.add(ns);
    for (const next of node.imports) stack.push(next);
  }
  return namespaces;
}

/**
 * Route segment of a page: `src/app/o/[org]/sales/invoices/[id]/page.tsx` → `o/sales/invoices`
 * (organisation routes keep module + screen), `console/packages/page.tsx` → `console/packages`;
 * dynamic parts stop the key; `(web)` and the root page → null.
 */
export function segmentOf(appRelative) {
  const parts = appRelative.split(sep).join("/").split("/").slice(0, -1);
  if (parts.length === 0 || parts[0].startsWith("(")) return null;
  const fixed = parts[0] === "o" ? ["o", ...parts.slice(2)] : parts;
  const key = [];
  for (const part of fixed.slice(0, 3)) {
    if (part.startsWith("[")) break;
    key.push(part);
  }
  return key.join("/");
}

export function routeNamespaces(graph = analyse()) {
  const pages = [...graph.keys()].filter(
    (file) => file.startsWith(APP + sep) && file.endsWith(`${sep}page.tsx`),
  );
  const segments = {};
  for (const file of pages) {
    const segment = segmentOf(relative(APP, file));
    if (segment === null) continue;
    const set = (segments[segment] ??= new Set());
    for (const ns of reachableNamespaces(graph, file)) set.add(ns);
    // Every layout (and error / loading / not-found / template file) above the page renders with
    // it (Next.js nesting), the root ones included — e.g. notFound() in a page shows the root
    // not-found.tsx inside this route's catalogue.
    for (let dir = dirname(file); dir.startsWith(APP); dir = dirname(dir)) {
      for (const special of SPECIAL_FILES) {
        const path = join(dir, special);
        if (graph.has(path)) for (const ns of reachableNamespaces(graph, path)) set.add(ns);
      }
      if (dir === APP) break;
    }
  }
  return Object.fromEntries(
    Object.keys(segments)
      .sort()
      .map((key) => [key, [...segments[key]].sort()]),
  );
}

/** Longest segment of `map` that `pathname` lies in (`/o/<id>/sales/invoices/9` → `o/sales/invoices`). */
export function segmentForPath(map, pathname) {
  const parts = pathname.split("/").filter(Boolean);
  const fixed = parts[0] === "o" ? ["o", ...parts.slice(2)] : parts;
  for (let depth = Math.min(3, fixed.length); depth > 0; depth -= 1) {
    const key = fixed.slice(0, depth).join("/");
    if (key in map) return key;
  }
  return null;
}

/** The parts of a nested catalogue named by `units` (`"sales.invoice"` → catalogue.sales.invoice). */
export function pick(catalogue, units) {
  const out = {};
  for (const unit of units) {
    const [ns, sub] = unit.split(".");
    const value = catalogue[ns]?.[sub];
    if (value === undefined) continue;
    (out[ns] ??= {})[sub] = value;
  }
  return out;
}

/**
 * Compact file: every unit once, and per segment a base64 bitset over `units` (a plain list per
 * segment would be ~750 kB). Decoded by `src/i18n/routeMessages.ts`.
 */
export function render(map) {
  const units = [...new Set(Object.values(map).flat())].sort();
  const index = new Map(units.map((unit, i) => [unit, i]));
  const segments = {};
  for (const [segment, list] of Object.entries(map)) {
    const bits = new Uint8Array(Math.ceil(units.length / 8));
    for (const unit of list) {
      const i = index.get(unit);
      bits[i >> 3] |= 1 << (i & 7);
    }
    segments[segment] = Buffer.from(bits).toString("base64");
  }
  const body = JSON.stringify({ version: 1, units, segments }, null, 1);
  return `${body}\n`;
}

/** Inverse of `render` (tests and `--report` on the committed file). */
export function decode(file) {
  const out = {};
  for (const [segment, encoded] of Object.entries(file.segments)) {
    const bits = Buffer.from(encoded, "base64");
    out[segment] = file.units.filter((_, i) => (bits[i >> 3] >> (i & 7)) & 1);
  }
  return out;
}

/** Gzip size (bytes) of the namespaces of a segment, per locale. */
export function sizes(map, locales = ["en-CA", "fr-CA"]) {
  const catalogues = Object.fromEntries(
    locales.map((l) => [l, JSON.parse(readFileSync(join(MESSAGES, `${l}.json`), "utf8"))]),
  );
  const rows = [];
  for (const [segment, namespaces] of Object.entries(map)) {
    const row = { segment };
    for (const locale of locales) {
      row[locale] = gzipSync(JSON.stringify(pick(catalogues[locale], namespaces))).length;
    }
    rows.push(row);
  }
  const full = { segment: "(whole catalogue)" };
  for (const locale of locales) full[locale] = gzipSync(JSON.stringify(catalogues[locale])).length;
  return { rows, full };
}

function main(argv) {
  const map = routeNamespaces();
  if (argv.includes("--report")) {
    const index = argv.indexOf("--budget");
    const budget = index >= 0 ? Number(argv[index + 1]) * 1024 : Infinity;
    const { rows, full } = sizes(map);
    let over = 0;
    for (const row of [...rows, full]) {
      const kb = (n) => (n / 1024).toFixed(1).padStart(6);
      const flag = row !== full && (row["en-CA"] > budget || row["fr-CA"] > budget);
      if (flag) over += 1;
      console.log(
        `${row.segment.padEnd(28)} en-CA ${kb(row["en-CA"])} kB  fr-CA ${kb(row["fr-CA"])} kB${flag ? "  OVER BUDGET" : ""}`,
      );
    }
    return over ? 1 : 0;
  }
  const text = render(map);
  if (argv.includes("--check")) {
    const committed = existsSync(OUTPUT) ? readFileSync(OUTPUT, "utf8") : "";
    if (committed !== text) {
      console.error(
        "src/i18n/routeNamespaces.json is stale: run node scripts/i18n-route-namespaces.mjs",
      );
      return 1;
    }
    console.log("routeNamespaces.json is current");
    return 0;
  }
  writeFileSync(OUTPUT, text);
  console.log(`wrote ${relative(ROOT, OUTPUT)} (${Object.keys(map).length} segments)`);
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  process.exit(main(process.argv.slice(2)));
}
