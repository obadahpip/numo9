#!/usr/bin/env node
/**
 * build-engraving (Z-03): the guilloché rosettes printed behind the bands, notes and empty states —
 * one pattern per product, like the background of a banknote.
 *
 *   node scripts/build-engraving.mjs           write src/styles/engraving/<hue>.svg
 *   node scripts/build-engraving.mjs --check   exit 1 if a committed file differs
 *
 * The files are used as CSS masks (styles/craft.css), so the line takes the colour of the tone it
 * sits on, nothing is added to the page's HTML and the browser caches one small file per product.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "styles", "engraving");
const C = 150; // centre of the 300 x 300 drawing

/** One closed line through `count` points, written as relative moves (about half the bytes). */
function line(count, at) {
  let d = "";
  let px = 0;
  let py = 0;
  for (let i = 0; i <= count; i++) {
    const [x, y] = at(i / count).map((v) => Math.round((C + v) * 10));
    d += i
      ? `${x - px < 0 || i === 1 ? "" : " "}${(x - px) / 10}${y - py < 0 ? "" : " "}${(y - py) / 10}`
      : `M${x / 10} ${y / 10}l`;
    px = x;
    py = y;
  }
  return d;
}

/** Wavy rings: `copies` of a circle of radius `r` that swings by `swing`, `waves` times a turn. */
const rings = (defs) =>
  defs
    .flatMap(({ r, swing, waves, copies }) =>
      Array.from({ length: copies }, (_, j) => {
        const phase = (j * 2 * Math.PI) / copies;
        return line(waves * 14, (t) => {
          const a = t * 2 * Math.PI;
          const radius = r + swing * Math.sin(waves * a + phase);
          return [radius * Math.cos(a), radius * Math.sin(a)];
        });
      }),
    )
    .join("");

/** A hypotrochoid: a point on a small wheel rolling inside a large one. */
const spin = (big, small, arm, turns) =>
  line(turns * 56, (t) => {
    const a = t * turns * 2 * Math.PI;
    const b = ((big - small) / small) * a;
    return [
      (big - small) * Math.cos(a) + arm * Math.cos(b),
      (big - small) * Math.sin(a) - arm * Math.sin(b),
    ];
  });

const ROSETTES = {
  sun: rings([
    { r: 120, swing: 24, waves: 10, copies: 13 },
    { r: 64, swing: 28, waves: 6, copies: 13 },
  ]),
  green: rings([
    { r: 118, swing: 27, waves: 12, copies: 12 },
    { r: 66, swing: 22, waves: 8, copies: 11 },
  ]),
  violet: spin(140, 57, 64, 57),
  blue: rings([
    { r: 112, swing: 34, waves: 9, copies: 14 },
    { r: 52, swing: 22, waves: 9, copies: 9 },
  ]),
  gold: rings([
    { r: 128, swing: 15, waves: 18, copies: 8 },
    { r: 92, swing: 18, waves: 12, copies: 9 },
    { r: 50, swing: 20, waves: 8, copies: 9 },
  ]),
  rose: rings([{ r: 98, swing: 46, waves: 7, copies: 16 }]),
  slate: rings([
    { r: 124, swing: 20, waves: 8, copies: 10 },
    { r: 78, swing: 20, waves: 8, copies: 10 },
  ]),
};

const check = process.argv.includes("--check");
mkdirSync(OUT, { recursive: true });
let stale = 0;
for (const [hue, d] of Object.entries(ROSETTES)) {
  const file = join(OUT, `${hue}.svg`);
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300" fill="none" stroke="#000" ` +
    `stroke-width=".9"><path vector-effect="non-scaling-stroke" d="${d}"/></svg>\n`;
  let current = null;
  try {
    current = readFileSync(file, "utf8");
  } catch {
    current = null;
  }
  if (current === svg) continue;
  if (check) {
    stale += 1;
    console.error(`build-engraving: ${file} is out of date`);
  } else writeFileSync(file, svg);
}
if (stale) process.exit(1);
console.log(
  `build-engraving: ${Object.keys(ROSETTES).length} rosettes ${check ? "up to date" : "written"}`,
);
