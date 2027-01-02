#!/usr/bin/env node
/**
 * build-tokens (A-10-T03): tokens/tokens.json (W3C DTCG) → CSS.
 *
 *   node scripts/build-tokens.mjs           write src/styles/tokens.css and src/styles/theme.css
 *   node scripts/build-tokens.mjs --check   exit 1 if the committed files differ from tokens.json
 *
 * tokens.css  `:root` custom properties `--n9-*`. Semantic tokens reference the primitives with
 *             `var()`, so a theme (dark mode later) overrides the semantic layer only.
 * theme.css   Tailwind v4 `@theme inline` block mapping Tailwind's namespaces (colours, fonts, text
 *             sizes, radius, shadows, spacing, breakpoints) to the `--n9-*` properties. Tailwind's
 *             default colour palette and breakpoints are removed, so only token values exist.
 * web.css     the public website's tokens (Q-01-T02, tokens/web-tokens.json, aliases of the core
 *             tokens): `--n9-web-*` properties and their Tailwind entries (bg-web-ink,
 *             text-web-display-xl …). Imported by the website layout only (`@numo9/ui/web.css`).
 * appearance.css  light / dark / system appearance (Z-02-T01, tokens/themes/dark.json): the dark
 *             overrides under `:root[data-theme="dark"]` and, for `data-theme="system"`, inside
 *             `@media (prefers-color-scheme: dark)`.
 *
 * Z-03: the web apps add tokens of their own (tokens/note-tokens.json) and override shared ones for
 * the light appearance (tokens/themes/light.json). tokens.json itself stays as the mobile apps read
 * it (`pnpm --filter @numo9/mobile tokens`), so a web restyle never moves a mobile screen.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  applyTheme,
  flatten,
  renderAppearanceCss,
  renderThemeCss,
  renderTokensCss,
  renderWebCss,
} from "./tokens-lib.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
export const TOKENS_FILE = join(ROOT, "tokens", "tokens.json");
export const TOKENS_CSS = join(ROOT, "src", "styles", "tokens.css");
export const THEME_CSS = join(ROOT, "src", "styles", "theme.css");
export const NOTE_TOKENS_FILE = join(ROOT, "tokens", "note-tokens.json");
export const LIGHT_TOKENS_FILE = join(ROOT, "tokens", "themes", "light.json");
export const WEB_TOKENS_FILE = join(ROOT, "tokens", "web-tokens.json");
export const WEB_CSS = join(ROOT, "src", "styles", "web.css");
export const DARK_TOKENS_FILE = join(ROOT, "tokens", "themes", "dark.json");
export const APPEARANCE_CSS = join(ROOT, "src", "styles", "appearance.css");

const read = (file) => flatten(JSON.parse(readFileSync(file, "utf8")));

/** The tokens of one file, or — without a file — everything the web apps use, light values. */
export function loadTokens(file) {
  if (file) return read(file);
  return applyTheme([...read(TOKENS_FILE), ...read(NOTE_TOKENS_FILE)], read(LIGHT_TOKENS_FILE));
}

export function build({ check = false } = {}) {
  const tokens = loadTokens();
  const web = loadTokens(WEB_TOKENS_FILE);
  const dark = loadTokens(DARK_TOKENS_FILE);
  const outputs = [
    [TOKENS_CSS, renderTokensCss(tokens)],
    [THEME_CSS, renderThemeCss(tokens)],
    [WEB_CSS, renderWebCss([...tokens, ...web], web)],
    [APPEARANCE_CSS, renderAppearanceCss(tokens, dark)],
  ];
  const stale = [];
  for (const [file, content] of outputs) {
    let current = null;
    try {
      current = readFileSync(file, "utf8");
    } catch {
      current = null;
    }
    if (current === content) continue;
    if (check) stale.push(file);
    else writeFileSync(file, content);
  }
  return { tokens: tokens.length, stale };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const check = process.argv.includes("--check");
  const { tokens, stale } = build({ check });
  if (stale.length) {
    console.error(
      `build-tokens: generated CSS is out of date with tokens.json:\n  ${stale.join("\n  ")}\n` +
        "Run: pnpm --filter @numo9/ui run tokens",
    );
    process.exit(1);
  }
  console.log(`build-tokens: ${tokens} tokens ${check ? "— generated CSS up to date" : "written"}`);
}
