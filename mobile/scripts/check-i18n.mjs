#!/usr/bin/env node
/**
 * check-i18n (Y-01-T10) — CI gate for the bundled catalogues (mobile/locales).
 *
 *   node scripts/check-i18n.mjs [--dir locales] [--ratio 1.3] [--quiet]
 *
 * Fails (exit 1) when
 *   - a key exists in one locale and not the other (en-CA ↔ fr-CA),
 *   - a message is empty or not valid ICU MessageFormat,
 *   - the two locales use different ICU arguments ({amount} in EN, missing in FR).
 * Warns (exit 0) when a fr-CA message is more than 30 % longer than the en-CA one — French
 * overflowing buttons is a Phase 7 risk; those strings get a layout check at 200 % text size.
 */
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));

function args(argv) {
  const out = { dir: join(here, "..", "locales"), ratio: 1.3, quiet: false };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--dir") out.dir = resolve(argv[++i]);
    else if (argv[i] === "--ratio") out.ratio = Number(argv[++i]);
    else if (argv[i] === "--quiet") out.quiet = true;
  }
  return out;
}

/** `{ "a.b.c": "message" }` for a nested catalogue. */
export function leaves(tree, prefix = "") {
  const out = {};
  for (const [key, value] of Object.entries(tree)) {
    if (value && typeof value === "object") Object.assign(out, leaves(value, `${prefix}${key}.`));
    else out[`${prefix}${key}`] = value;
  }
  return out;
}

/** Argument names of an ICU message (`{n, plural, …}` → n), sorted; null if it doesn't parse. */
function icuArguments(parse, message) {
  let ast;
  try {
    ast = parse(message, { ignoreTag: true });
  } catch {
    return null;
  }
  const names = new Set();
  const walk = (nodes) => {
    for (const node of nodes) {
      if (node.value !== undefined && typeof node.value === "string" && node.type !== 0) {
        names.add(node.value);
      }
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
      if (node.children) walk(node.children);
    }
  };
  walk(ast);
  return [...names].sort();
}

/**
 * Visible length of a message: literal text, 3 characters per placeholder, the longest
 * plural/select branch. Without a parser: the raw length.
 */
export function visibleLength(message, parse) {
  if (!parse) return message.length;
  let ast;
  try {
    ast = parse(message, { ignoreTag: true });
  } catch {
    return message.length;
  }
  const measure = (nodes) =>
    nodes.reduce((sum, node) => {
      if (node.type === 0) return sum + node.value.length;
      if (node.options) {
        return sum + Math.max(0, ...Object.values(node.options).map((o) => measure(o.value)));
      }
      if (node.children) return sum + measure(node.children);
      return sum + 3;
    }, 0);
  return measure(ast);
}

export function checkCatalogues(en, fr, { ratio = 1.3, parse } = {}) {
  const errors = [];
  const warnings = [];
  const enLeaves = leaves(en);
  const frLeaves = leaves(fr);
  for (const key of Object.keys(enLeaves)) {
    if (!(key in frLeaves)) errors.push(`missing in fr-CA: ${key}`);
  }
  for (const key of Object.keys(frLeaves)) {
    if (!(key in enLeaves)) errors.push(`missing in en-CA: ${key}`);
  }
  for (const [locale, entries] of [
    ["en-CA", enLeaves],
    ["fr-CA", frLeaves],
  ]) {
    for (const [key, message] of Object.entries(entries)) {
      if (typeof message !== "string" || message.trim() === "") {
        errors.push(`empty message in ${locale}: ${key}`);
      } else if (parse && icuArguments(parse, message) === null) {
        errors.push(`invalid ICU message in ${locale}: ${key}`);
      }
    }
  }
  for (const [key, enMessage] of Object.entries(enLeaves)) {
    const frMessage = frLeaves[key];
    if (typeof enMessage !== "string" || typeof frMessage !== "string") continue;
    if (parse) {
      const a = icuArguments(parse, enMessage);
      const b = icuArguments(parse, frMessage);
      if (a && b && a.join(",") !== b.join(",")) {
        errors.push(
          `different ICU arguments in ${key}: en-CA {${a.join(", ")}} / fr-CA {${b.join(", ")}}`,
        );
      }
    }
    const enLength = visibleLength(enMessage, parse);
    const frLength = visibleLength(frMessage, parse);
    if (enLength > 0 && frLength > enLength * ratio) {
      const pct = Math.round((frLength / enLength - 1) * 100);
      warnings.push(`fr-CA ${pct} % longer than en-CA: ${key}`);
    }
  }
  return { errors, warnings, keys: Object.keys(enLeaves).length };
}

function loadParser() {
  // @formatjs/icu-messageformat-parser comes with intl-messageformat (a dependency of the app).
  try {
    const imf = require.resolve("intl-messageformat");
    const parser = require(require.resolve("@formatjs/icu-messageformat-parser", { paths: [imf] }));
    return parser.parse;
  } catch {
    return undefined;
  }
}

function main() {
  const options = args(process.argv.slice(2));
  const read = (locale) => JSON.parse(readFileSync(join(options.dir, `${locale}.json`), "utf8"));
  const parse = loadParser();
  const { errors, warnings, keys } = checkCatalogues(read("en-CA"), read("fr-CA"), {
    ratio: options.ratio,
    parse,
  });
  if (!options.quiet) for (const line of warnings) console.warn(`warning: ${line}`);
  for (const line of errors) console.error(`error: ${line}`);
  if (!parse) console.warn("warning: ICU parser not found — syntax and argument checks skipped");
  console.log(
    `check-i18n: ${keys} keys, ${errors.length} error(s), ${warnings.length} length warning(s) (> ${Math.round((options.ratio - 1) * 100)} %)`,
  );
  process.exitCode = errors.length ? 1 : 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
