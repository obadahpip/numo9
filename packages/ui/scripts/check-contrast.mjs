#!/usr/bin/env node
/**
 * check-contrast (A-10-T04): every token pair in tokens/contrast-pairs.json, and every text on a
 * product tone in tokens/note-contrast-pairs.json (Z-03), must reach the WCAG 2.1 AA ratio
 * (minRatio, 4.5:1). Exit code 1 if any pair fails. --pairs replaces both and may be repeated.
 *
 *   node scripts/check-contrast.mjs                     table of all pairs
 *   node scripts/check-contrast.mjs --markdown          the same table as Markdown (for docs)
 *   node scripts/check-contrast.mjs --tokens a.json --pairs b.json
 *   node scripts/check-contrast.mjs --with tokens/web-tokens.json --pairs tokens/web-contrast-pairs.json
 *                                                       website pairs (Q-01-T02): extra token files
 *                                                       are loaded on top of the core tokens
 *   node scripts/check-contrast.mjs --theme tokens/themes/dark.json --pairs tokens/contrast-pairs-dark.json --pairs tokens/note-contrast-pairs.json
 *                                                       dark appearance (Z-02-T01): theme overrides
 *                                                       replace the token values before checking
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { loadTokens } from "./build-tokens.mjs";
import { evaluatePairs } from "./contrast.mjs";
import { applyTheme, flatten } from "./tokens-lib.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const tokensFile = arg("--tokens", null);
const themeFile = arg("--theme", null);
const all = (name) => process.argv.filter((_, i) => process.argv[i - 1] === name);
const extraFiles = all("--with");
const pairsFiles = all("--pairs").length
  ? all("--pairs")
  : ["contrast-pairs.json", "note-contrast-pairs.json"].map((f) => join(ROOT, "tokens", f));

let results;
try {
  const read = (file) => flatten(JSON.parse(readFileSync(file, "utf8")));
  // Without --tokens: what the web apps use (tokens.json + note-tokens.json, light values, Z-03).
  const base = [...(tokensFile ? read(tokensFile) : loadTokens()), ...extraFiles.flatMap(read)];
  const tokens = themeFile
    ? applyTheme(base, flatten(JSON.parse(readFileSync(themeFile, "utf8"))))
    : base;
  results = pairsFiles.flatMap((file) =>
    evaluatePairs(tokens, JSON.parse(readFileSync(file, "utf8"))),
  );
} catch (error) {
  console.error(`check-contrast: ${error.message}`);
  process.exit(2);
}

const short = (path) => path.replace(/^semantic\./, "");
const ratio = (r) => `${r.ratio.toFixed(2)}:1`;
/** Raised per-pair minimum (website brand pairs), shown next to the ratio. */
const raisedMin = (r) => (r.min > 4.5 ? ` (min ${r.min}:1)` : "");
const failed = results.filter((r) => !r.pass);

if (process.argv.includes("--markdown")) {
  console.log("| Foreground | Background | Colours | Ratio | Use |");
  console.log("|---|---|---|---|---|");
  for (const r of results) {
    console.log(
      `| \`${short(r.foreground)}\` | \`${short(r.background)}\` | \`${r.fg}\` on \`${r.bg}\` | ${ratio(r)}${raisedMin(r)}${r.pass ? "" : " ✗"} | ${r.use} |`,
    );
  }
} else {
  for (const r of results) {
    const mark = r.pass ? "ok  " : "FAIL";
    console.log(
      `${mark} ${ratio(r).padStart(8)}  ${short(r.foreground)} on ${short(r.background)} (${r.fg} on ${r.bg})${raisedMin(r)}`,
    );
  }
}

const min = Math.min(...results.map((r) => r.min), 4.5);
if (failed.length) {
  console.error(
    `check-contrast: ${failed.length} of ${results.length} pairs below their minimum (${min}:1 or more)`,
  );
  process.exit(1);
}
const raised = results.filter((r) => r.min > min).length;
console.error(
  `check-contrast: all ${results.length} pairs ≥ ${min}:1` +
    (raised ? ` (${raised} brand pairs ≥ their raised minimum)` : ""),
);
