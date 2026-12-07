#!/usr/bin/env node
/**
 * web-catalogue-snapshot (Q-01-T07): refresh the website's static fallback snapshot at build.
 *
 *   NUMO9_PUBLIC_API_URL=https://api.staging.example node scripts/web-catalogue-snapshot.mjs
 *
 * Fetches `GET /api/public/v1/catalogue/` in English and French from the backend and writes
 * `src/web/catalogue/snapshot.json` ({snapshot_version, generated_at, en, fr}) — the prices the
 * website shows, with "Prices as of <date>", when the live API can't be reached. `pnpm build` runs
 * it first. Without NUMO9_PUBLIC_API_URL (local builds), or when the API doesn't answer with a
 * catalogue, the committed snapshot is kept and the build goes on (exit code 0): a build never
 * fails because the API is down. `--check` only validates the committed file (exit 1 if invalid).
 * The backend can write the same file from its database: `manage.py export_public_catalogue`.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
export const SNAPSHOT_FILE = join(ROOT, "src", "web", "catalogue", "snapshot.json");
const PATH = "/api/public/v1/catalogue/";
const LANGUAGES = { en: "en-CA", fr: "fr-CA" };

export function validCatalogue(body) {
  return (
    body !== null &&
    typeof body === "object" &&
    body.version === 1 &&
    typeof body.as_of === "string" &&
    Array.isArray(body.packages) &&
    Array.isArray(body.products) &&
    Array.isArray(body.feature_matrix?.features) &&
    typeof body.founding?.remaining === "number"
  );
}

export function validSnapshot(file) {
  return (
    file?.snapshot_version === 1 &&
    typeof file.generated_at === "string" &&
    Object.keys(LANGUAGES).every((segment) => validCatalogue(file[segment]))
  );
}

export async function fetchSnapshot(base, fetcher = fetch, timeoutMs = 10_000) {
  const snapshot = { snapshot_version: 1, generated_at: new Date().toISOString() };
  for (const [segment, language] of Object.entries(LANGUAGES)) {
    const response = await fetcher(`${base.replace(/\/+$/, "")}${PATH}`, {
      headers: { Accept: "application/json", "Accept-Language": language },
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!response.ok) throw new Error(`${PATH} (${language}) answered ${response.status}`);
    const body = await response.json();
    if (!validCatalogue(body)) throw new Error(`${PATH} (${language}) is not a catalogue`);
    snapshot[segment] = body;
  }
  return snapshot;
}

async function main() {
  if (process.argv.includes("--check")) {
    const ok = validSnapshot(JSON.parse(readFileSync(SNAPSHOT_FILE, "utf8")));
    console.log(`web-catalogue-snapshot: committed snapshot ${ok ? "valid" : "INVALID"}`);
    process.exit(ok ? 0 : 1);
  }
  const base = process.env.NUMO9_PUBLIC_API_URL?.trim();
  if (!base) {
    console.log(
      "web-catalogue-snapshot: NUMO9_PUBLIC_API_URL not set — keeping the committed snapshot",
    );
    return;
  }
  try {
    const snapshot = await fetchSnapshot(base);
    writeFileSync(SNAPSHOT_FILE, `${JSON.stringify(snapshot, null, 2)}\n`);
    console.log(
      `web-catalogue-snapshot: wrote ${SNAPSHOT_FILE} (prices as of ${snapshot.en.as_of})`,
    );
  } catch (error) {
    console.warn(`web-catalogue-snapshot: ${error.message} — keeping the committed snapshot`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  await main();
}
