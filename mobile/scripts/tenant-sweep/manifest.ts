// Y-01-T36: the endpoint manifest (src/api/endpoints.manifest.json) — every path the app calls,
// with its method. Read by the backend sweep (backend/tests/test_mobile_tenant_sweep.py), the
// staging sweep (scripts/tenant-sweep.ts) and the Jest check that the app calls nothing else
// (src/api/__tests__/endpoints-manifest.test.ts). No React Native imports: runs under plain Node.

export const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"] as const;
export type Method = (typeof METHODS)[number];

/**
 * public  no sign-in (token endpoint)
 * user    signed in, no organisation (/api/v1/me, devices…)
 * header  organisation from X-Numo9-Org (/api/v1/me/employee/*, /api/v1/mobile/home…)
 * org     organisation in the path (/api/v1/o/{org}/…)
 */
export const SCOPES = ["public", "user", "header", "org"] as const;
export type Scope = (typeof SCOPES)[number];

export interface ManifestEntry {
  method: Method;
  /** OpenAPI-style template: `/api/v1/o/{org}/invoices/{public_id}`. */
  path: string;
  scope: Scope;
  /** Path parameter → resource kind (`invoice`), or `=literal` (`=1`). */
  ids: Readonly<Record<string, string>>;
  /** Query parameter → resource kind or `=literal`. */
  query: Readonly<Record<string, string>>;
  note?: string;
}

export interface Manifest {
  version: number;
  endpoints: readonly ManifestEntry[];
}

const PARAM = /\{([a-z_]+)\}/g;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function stringMap(value: unknown, where: string): Record<string, string> {
  if (value === undefined) return {};
  if (!isRecord(value)) throw new Error(`${where}: expected an object`);
  const out: Record<string, string> = {};
  for (const [key, entry] of Object.entries(value)) {
    if (typeof entry !== "string" || entry === "") throw new Error(`${where}.${key}: not a string`);
    out[key] = entry;
  }
  return out;
}

/** The manifest, validated: methods, scopes, parameters and duplicates. Throws on any error. */
export function parseManifest(json: unknown): Manifest {
  if (!isRecord(json) || !Array.isArray(json.endpoints)) {
    throw new Error("manifest: expected { version, endpoints: [...] }");
  }
  const seen = new Set<string>();
  const endpoints = json.endpoints.map((raw, index): ManifestEntry => {
    const where = `endpoints[${index}]`;
    if (!isRecord(raw)) throw new Error(`${where}: expected an object`);
    const { method, path, scope, note } = raw;
    if (typeof method !== "string" || !(METHODS as readonly string[]).includes(method)) {
      throw new Error(`${where}: bad method ${String(method)}`);
    }
    if (typeof path !== "string" || !path.startsWith("/")) throw new Error(`${where}: bad path`);
    if (typeof scope !== "string" || !(SCOPES as readonly string[]).includes(scope)) {
      throw new Error(`${where}: bad scope ${String(scope)}`);
    }
    const ids = stringMap(raw.ids, `${where}.ids`);
    const query = stringMap(raw.query, `${where}.query`);
    const params = [...path.matchAll(PARAM)].map((m) => m[1]).filter((p) => p !== "org");
    const missing = params.filter((p) => p !== undefined && !(p in ids));
    if (missing.length > 0) throw new Error(`${where} ${path}: no ids for ${missing.join(", ")}`);
    if ((scope === "org") !== path.startsWith("/api/v1/o/{org}/")) {
      throw new Error(`${where} ${path}: scope "org" ⇔ the path starts with /api/v1/o/{org}/`);
    }
    const key = `${method} ${path}`;
    if (seen.has(key)) throw new Error(`${where}: duplicate ${key}`);
    seen.add(key);
    return {
      method: method as Method,
      path,
      scope: scope as Scope,
      ids,
      query,
      ...(typeof note === "string" ? { note } : {}),
    };
  });
  return { version: typeof json.version === "number" ? json.version : 1, endpoints };
}

/** Comparable form of a path: query dropped, every `{param}` / `${expr}` → `{}`. */
export function normalizePath(path: string): string {
  return (path.split("?")[0] ?? "").replace(/\$\{[^}]*\}|\{[^}]*\}/g, "{}");
}

/** Resource kinds an entry needs (literal `=values` excluded). */
export function kindsOf(entry: ManifestEntry): string[] {
  return [...Object.values(entry.ids), ...Object.values(entry.query)].filter(
    (kind) => !kind.startsWith("="),
  );
}

/** The URL path of an entry with `{org}` and the ids filled in (query appended). */
export function fillPath(
  entry: ManifestEntry,
  org: string | null,
  ids: Readonly<Record<string, string>>,
): string {
  const value = (spec: string): string => {
    if (spec.startsWith("=")) return spec.slice(1);
    const id = ids[spec];
    if (id === undefined) throw new Error(`no id for "${spec}" (${entry.method} ${entry.path})`);
    return id;
  };
  const path = entry.path.replace(PARAM, (_, name: string) => {
    if (name === "org") {
      if (org === null) throw new Error(`no organisation for ${entry.path}`);
      return encodeURIComponent(org);
    }
    return encodeURIComponent(value(entry.ids[name] ?? ""));
  });
  const query = Object.entries(entry.query);
  if (query.length === 0) return path;
  return `${path}?${new URLSearchParams(query.map(([k, v]) => [k, value(v)])).toString()}`;
}
