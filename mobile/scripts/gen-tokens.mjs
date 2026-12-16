#!/usr/bin/env node
/**
 * gen-tokens (Y-01-T04) — packages/ui/tokens/tokens.json (A-10, W3C DTCG) → src/theme/tokens.ts.
 *
 *   node scripts/gen-tokens.mjs            # write src/theme/tokens.ts
 *   node scripts/gen-tokens.mjs --check    # CI: exit 1 when tokens.ts is stale
 *   [--tokens <tokens.json>] [--dark <tokens.dark.json>] [--out <tokens.ts>]
 *
 * Why Style Dictionary 5 (and not packages/ui/scripts/tokens-lib.mjs): tokens-lib only renders
 * CSS custom properties (its aliases become `var(--n9-…)`), while React Native needs every alias
 * resolved to a literal value and dimensions as unitless numbers. Style Dictionary resolves DTCG
 * aliases (incl. the dark overrides that alias the shared palette), validates broken references
 * and lets this script emit one typed TS module; the web keeps its own CSS build.
 *
 * Output: palette, light/dark semantic colours (dark = src/theme/tokens.dark.json overriding the
 * `semantic` group only), font sizes/line heights/weights, spacing, radius, elevation (RN
 * `boxShadow`), sizes, motion. Formatted with the repo's Prettier config so `--check` is exact.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import * as prettier from "prettier";
import StyleDictionary from "style-dictionary";

const here = dirname(fileURLToPath(import.meta.url));
const mobile = join(here, "..");
const repo = join(mobile, "..");

function parseArgs(argv) {
  const out = {
    check: false,
    tokens: join(repo, "packages", "ui", "tokens", "tokens.json"),
    dark: join(mobile, "src", "theme", "tokens.dark.json"),
    out: join(mobile, "src", "theme", "tokens.ts"),
  };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--check") out.check = true;
    else if (arg === "--tokens") out.tokens = resolve(argv[++i]);
    else if (arg === "--dark") out.dark = resolve(argv[++i]);
    else if (arg === "--out") out.out = resolve(argv[++i]);
    else throw new Error(`unknown argument ${arg}`);
  }
  return out;
}

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

/** Dark overrides: only existing `semantic` tokens, value replaced (description kept). */
export function applyDark(base, dark) {
  const merged = structuredClone(base);
  const walk = (override, target, path) => {
    for (const [key, value] of Object.entries(override)) {
      if (key.startsWith("$")) continue;
      const next = [...path, key];
      if (!isObject(target) || !(key in target)) {
        throw new Error(`dark override ${next.join(".")} is not a token of tokens.json`);
      }
      if (isObject(value) && "$value" in value) {
        if (!("$value" in target[key]))
          throw new Error(`${next.join(".")} is a group, not a token`);
        target[key].$value = value.$value;
      } else if (isObject(value)) {
        walk(value, target[key], next);
      }
    }
  };
  for (const key of Object.keys(dark)) {
    if (key.startsWith("$")) continue;
    if (key !== "semantic")
      throw new Error(`dark theme may only override "semantic", not "${key}"`);
  }
  walk({ semantic: dark.semantic ?? {} }, merged, []);
  return merged;
}

async function resolveTokens(tokens) {
  const sd = new StyleDictionary({
    tokens,
    usesDtcg: true,
    log: { verbosity: "silent", warnings: "disabled", errors: { brokenReferences: "throw" } },
    platforms: { rn: { transforms: ["name/camel"], files: [] } },
  });
  const { allTokens } = await sd.getPlatformTokens("rn");
  return allTokens;
}

const px = (value) => {
  const match = /^(-?\d+(?:\.\d+)?)(px|rem)?$/.exec(String(value).trim());
  if (!match) throw new Error(`not a dimension: ${value}`);
  return Number(match[1]) * (match[2] === "rem" ? 16 : 1);
};
const ms = (value) => {
  const match = /^(\d+(?:\.\d+)?)(ms|s)$/.exec(String(value).trim());
  if (!match) throw new Error(`not a duration: ${value}`);
  return Number(match[1]) * (match[2] === "s" ? 1000 : 1);
};
const colour = (value) => String(value).toLowerCase();

function set(tree, path, value) {
  let node = tree;
  path.slice(0, -1).forEach((key) => {
    node[key] ??= {};
    node = node[key];
  });
  node[path.at(-1)] = value;
}

function group(tokens, prefix, map) {
  const out = {};
  for (const token of tokens) {
    if (prefix.every((part, i) => token.path[i] === part)) {
      set(out, token.path.slice(prefix.length), map(token.$value, token));
    }
  }
  return out;
}

function shadow(value) {
  const layers = Array.isArray(value) ? value : [value];
  return layers
    .map(
      (s) =>
        `${px(s.offsetX)}px ${px(s.offsetY)}px ${px(s.blur)}px ${px(s.spread)}px ${colour(s.color)}`,
    )
    .join(", ");
}

export async function generate({ tokens: tokensPath, dark: darkPath }) {
  const base = JSON.parse(readFileSync(tokensPath, "utf8"));
  const darkDoc = JSON.parse(readFileSync(darkPath, "utf8"));
  const light = await resolveTokens(base);
  const dark = await resolveTokens(applyDark(base, darkDoc));

  const fontWeight = group(light, ["font", "weight"], (v) => String(v));
  const fontSize = group(light, ["font", "size"], px);
  const lineHeight = group(light, ["font", "lineHeight"], px);
  const typeScale = Object.fromEntries(
    Object.keys(fontSize).map((key) => [
      key,
      { fontSize: fontSize[key], lineHeight: lineHeight[key] },
    ]),
  );
  const data = {
    palette: group(light, ["color"], colour),
    colors: {
      light: group(light, ["semantic"], colour),
      dark: group(dark, ["semantic"], colour),
    },
    fontFamily: group(light, ["font", "family"], (v) => (Array.isArray(v) ? v : [v])),
    fontWeight,
    fontSize,
    lineHeight,
    typeScale,
    space: group(light, ["space"], px),
    radius: group(light, ["radius"], px),
    elevation: {
      0: {},
      ...group(light, ["elevation"], (v) => ({ boxShadow: shadow(v) })),
    },
    size: group(light, ["size"], px),
    breakpoint: group(light, ["breakpoint"], px),
    duration: group(light, ["motion", "duration"], ms),
    easing: group(light, ["motion", "easing"], (v) => v),
  };

  const source = relative(repo, tokensPath).split("\\").join("/");
  const darkSource = relative(repo, darkPath).split("\\").join("/");
  const body = Object.entries(data)
    .map(([name, value]) => `export const ${name} = ${JSON.stringify(value)} as const;`)
    .join("\n\n");
  const text = `/* Generated by mobile/scripts/gen-tokens.mjs from ${source} and ${darkSource} — do not edit. Run \`pnpm --filter @numo9/mobile tokens\`. */

${body}

export type ColorScheme = keyof typeof colors;
/** The semantic colours of one scheme (light and dark have the same shape). */
export type SemanticColors = {
  [G in keyof (typeof colors)["light"]]: { [K in keyof (typeof colors)["light"][G]]: string };
};
export type TypeScaleKey = keyof typeof typeScale;
export type SpaceKey = keyof typeof space;
export type RadiusKey = keyof typeof radius;
export type ElevationKey = keyof typeof elevation;
`;
  const config = (await prettier.resolveConfig(join(mobile, "src", "theme", "tokens.ts"))) ?? {};
  return prettier.format(text, { ...config, parser: "typescript" });
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  const text = await generate(options);
  let current = null;
  try {
    current = readFileSync(options.out, "utf8");
  } catch {
    current = null;
  }
  if (options.check) {
    if (current !== text) {
      console.error(
        `${relative(process.cwd(), options.out)} is stale: run pnpm --filter @numo9/mobile tokens`,
      );
      process.exitCode = 1;
      return;
    }
    console.log("tokens.ts: current");
    return;
  }
  writeFileSync(options.out, text);
  console.log(`wrote ${relative(process.cwd(), options.out)}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(`gen-tokens: ${error.message}`);
    process.exitCode = 1;
  });
}
