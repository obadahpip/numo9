/**
 * Per-route catalogues (X-01-T10): the browser receives only the message units its route
 * segment uses (`sales.invoice`, `common.brand`, …) instead of the whole catalogue (~170 kB gzip in
 * English, ~190 kB in French); every segment stays under 60 kB gzip per locale.
 *
 * `routeNamespaces.json` is generated from the source (scripts/i18n-route-namespaces.mjs; `pnpm
 * build` regenerates it first, so a production build is never stale). A path outside every
 * segment, or a request without the path header, gets the whole catalogue — never a missing
 * message. Server components always read the whole catalogue (next-intl `getMessages`).
 */
import routeFile from "./routeNamespaces.json";

type Catalogue = Record<string, unknown>;

export interface RouteFile {
  version: number;
  units: string[];
  segments: Record<string, string>;
}

/** Request header the middleware sets to the page's path (client-sent values are dropped). */
export const PATH_HEADER = "x-numo9-path";

function decodeBits(encoded: string): Uint8Array {
  const binary = atob(encoded);
  const bits = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bits[i] = binary.charCodeAt(i);
  return bits;
}

/** Longest segment containing `pathname`: `/o/<id>/sales/invoices/9` → `o/sales/invoices`. */
export function segmentForPath(pathname: string, file: RouteFile = routeFile): string | null {
  const parts = pathname.split("/").filter(Boolean);
  const fixed = parts[0] === "o" ? ["o", ...parts.slice(2)] : parts;
  for (let depth = Math.min(3, fixed.length); depth > 0; depth -= 1) {
    const key = fixed.slice(0, depth).join("/");
    if (key in file.segments) return key;
  }
  return null;
}

/** The units of a segment (decoded bitset over `file.units`). */
export function unitsOf(segment: string, file: RouteFile = routeFile): string[] {
  const encoded = file.segments[segment];
  if (encoded === undefined) return [];
  const bits = decodeBits(encoded);
  return file.units.filter((_, i) => ((bits[i >> 3] ?? 0) >> (i & 7)) & 1);
}

/** The parts of a nested catalogue named by `units` (`"sales.invoice"` → catalogue.sales.invoice). */
export function pickUnits(catalogue: Catalogue, units: readonly string[]): Catalogue {
  const out: Record<string, Record<string, unknown>> = {};
  for (const unit of units) {
    const [ns = "", sub = ""] = unit.split(".");
    const group = catalogue[ns];
    if (group === null || typeof group !== "object") continue;
    const value = (group as Record<string, unknown>)[sub];
    if (value === undefined) continue;
    (out[ns] ??= {})[sub] = value;
  }
  return out;
}

/** Whether to split: production builds, or NUMO9_I18N_SPLIT=1 (dev keeps the whole catalogue so a
 * message added during a dev session shows without regenerating the map). */
export function routeSplitEnabled(env: Record<string, string | undefined> = process.env): boolean {
  if (env.NUMO9_I18N_SPLIT !== undefined) return env.NUMO9_I18N_SPLIT === "1";
  return env.NODE_ENV === "production";
}

/** The client catalogue of a page path, or the whole catalogue when the path is unknown. */
export function messagesForPath(
  all: Catalogue,
  pathname: string | null,
  file: RouteFile = routeFile,
): Catalogue {
  if (!pathname) return all;
  const segment = segmentForPath(pathname, file);
  return segment === null ? all : pickUnits(all, unitsOf(segment, file));
}
