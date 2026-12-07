/**
 * screenshot_context — screenshot context for translators (X-01-T24, ADR-0021).
 *
 *   node --experimental-strip-types scripts/i18n/screenshot_context.ts [--upload] [--dry-run]
 *
 * 1. Playwright walks every app route in the pseudo-locale en-XA against the production build
 *    (frontend/e2e/i18n-screenshot-context.spec.ts: screenshot + the message keys each page shows,
 *    build/i18n/screenshots/manifest.json);
 * 2. with --upload, scripts/i18n/upload_screenshots.py uploads each screenshot to Weblate, attaches
 *    it to its keys' units and writes i18n/screenshots/index.json (key → screenshot) for the
 *    translator workbench. Prints the key coverage (target ≥ 90 %).
 * Needs: `pnpm --filter @numo9/frontend run build`, the Playwright Chromium, and for --upload
 * NUMO9_TMS_URL / NUMO9_TMS_TOKEN.
 */
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url));
const args = process.argv.slice(2);

function run(command: string, commandArgs: string[]): void {
  const result = spawnSync(command, commandArgs, { cwd: root, stdio: "inherit" });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

run("pnpm", [
  "--filter",
  "@numo9/frontend",
  "exec",
  "playwright",
  "test",
  "e2e/i18n-screenshot-context.spec.ts",
  "--grep",
  "@i18n-screenshots",
]);
if (args.includes("--upload") || args.includes("--dry-run")) {
  run("python3", [
    "scripts/i18n/upload_screenshots.py",
    ...(args.includes("--dry-run") ? ["--dry-run"] : []),
  ]);
}
