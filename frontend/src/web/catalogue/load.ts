/**
 * Server-side loader of the public catalogue for website pages (Q-01-T06/T07).
 *
 * `loadCatalogue("fr")` fetches `GET /api/public/v1/catalogue/` from the backend
 * (`NUMO9_PUBLIC_API_URL`, else `NUMO9_BACKEND_URL`) in the page's language, through the Next.js
 * data cache with a **60-second revalidation** (tag `catalogue`) — the same 60 s as the API's own
 * cache — so prices, packages and the founding counter shown are never more than about a minute
 * old. When the API can't be reached (no URL configured, network error, timeout, non-200, or an
 * answer that isn't a catalogue), the page renders the **static snapshot** generated at build
 * (`snapshot.json`, `scripts/web-catalogue-snapshot.mjs` / `manage.py export_public_catalogue`)
 * and says so with "Prices as of <date>" (`source: "snapshot"`). Never throws.
 */
import type { WebSegment } from "@/web/locale";

import snapshotFile from "./snapshot.json";
import type { Catalogue, CatalogueResult } from "./types";

export const CATALOGUE_PATH = "/api/public/v1/catalogue/";
export const CATALOGUE_REVALIDATE_SECONDS = 60;
export const CATALOGUE_TAG = "catalogue";
export const CATALOGUE_TIMEOUT_MS = 3000;
export const CATALOGUE_VERSION = 1;

const ACCEPT_LANGUAGE: Record<WebSegment, string> = { en: "en-CA", fr: "fr-CA" };

interface SnapshotFile {
  snapshot_version: number;
  generated_at: string;
  en: Catalogue;
  fr: Catalogue;
}

/** Base URL of the backend for server-side fetches, or null when none is configured. */
export function publicApiBase(
  env: Record<string, string | undefined> = process.env,
): string | null {
  const raw = (env.NUMO9_PUBLIC_API_URL ?? env.NUMO9_BACKEND_URL ?? "").trim().replace(/\/+$/, "");
  if (!raw) return null;
  try {
    const url = new URL(raw);
    return url.protocol === "http:" || url.protocol === "https:" ? raw : null;
  } catch {
    return null;
  }
}

/** True for an answer with the catalogue's shape (the version the website understands). */
export function isCatalogue(value: unknown): value is Catalogue {
  if (typeof value !== "object" || value === null) return false;
  const body = value as Partial<Catalogue>;
  return (
    body.version === CATALOGUE_VERSION &&
    typeof body.as_of === "string" &&
    Array.isArray(body.packages) &&
    Array.isArray(body.products) &&
    typeof body.feature_matrix === "object" &&
    body.feature_matrix !== null &&
    Array.isArray(body.feature_matrix.features) &&
    typeof body.founding === "object" &&
    body.founding !== null &&
    typeof body.founding.remaining === "number"
  );
}

/** The build-time snapshot for a language. */
export function snapshotCatalogue(segment: WebSegment, file: unknown = snapshotFile): Catalogue {
  return (file as SnapshotFile)[segment];
}

export interface LoadOptions {
  fetcher?: typeof fetch;
  env?: Record<string, string | undefined>;
  timeoutMs?: number;
  snapshot?: unknown;
}

export async function loadCatalogue(
  segment: WebSegment,
  {
    fetcher = fetch,
    env = process.env,
    timeoutMs = CATALOGUE_TIMEOUT_MS,
    snapshot,
  }: LoadOptions = {},
): Promise<CatalogueResult> {
  const fallback = (): CatalogueResult => ({
    catalogue: snapshotCatalogue(segment, snapshot ?? snapshotFile),
    source: "snapshot",
  });
  const base = publicApiBase(env);
  if (base === null) return fallback();
  try {
    const response = await fetcher(`${base}${CATALOGUE_PATH}`, {
      headers: { Accept: "application/json", "Accept-Language": ACCEPT_LANGUAGE[segment] },
      signal: AbortSignal.timeout(timeoutMs),
      next: { revalidate: CATALOGUE_REVALIDATE_SECONDS, tags: [CATALOGUE_TAG] },
    } as RequestInit);
    if (!response.ok) return fallback();
    const body: unknown = await response.json();
    return isCatalogue(body) ? { catalogue: body, source: "live" } : fallback();
  } catch {
    return fallback();
  }
}
