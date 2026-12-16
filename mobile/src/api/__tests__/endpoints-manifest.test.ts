// Y-01-T36: the endpoint manifest (src/api/endpoints.manifest.json) lists EVERY path the app
// calls — the tenant sweeps (backend/tests/test_mobile_tenant_sweep.py, scripts/tenant-sweep.ts)
// request exactly these. A new API path literal in src/ or app/ that is not in the manifest fails
// here: add it (method, path, scope, ids) in the same change.
import * as fs from "node:fs";
import * as path from "node:path";

import {
  kindsOf,
  normalizePath,
  parseManifest,
  type Manifest,
} from "../../../scripts/tenant-sweep/manifest";
import { scanSource, scanTree, type FoundPath } from "../../../scripts/tenant-sweep/scan";

const MOBILE = path.resolve(__dirname, "../../..");
const MANIFEST_FILE = path.join(MOBILE, "src/api/endpoints.manifest.json");
const OPENAPI_FILE = path.join(MOBILE, "../docs/api/openapi-internal-v1.json");

function load(): Manifest {
  return parseManifest(JSON.parse(fs.readFileSync(MANIFEST_FILE, "utf8")));
}

/** Paths the manifest does not cover (by method when the call site names one). */
function uncovered(manifest: Manifest, found: readonly FoundPath[]): FoundPath[] {
  const paths = new Set(manifest.endpoints.map((e) => normalizePath(e.path)));
  const calls = new Set(manifest.endpoints.map((e) => `${e.method} ${normalizePath(e.path)}`));
  return found.filter((f) =>
    f.method === null ? !paths.has(f.path) : !calls.has(`${f.method} ${f.path}`),
  );
}

describe("endpoint manifest", () => {
  const manifest = load();

  it("is valid: methods, scopes, an id kind for every path parameter, no duplicates", () => {
    expect(manifest.endpoints.length).toBeGreaterThanOrEqual(100);
    for (const e of manifest.endpoints) {
      if (e.scope === "header") expect(e.path).toMatch(/^\/api\/v1\/(me|mobile|documents)\//);
      if (e.scope === "public") expect(e.path).toMatch(/^\/oauth\//);
    }
  });

  it("names only endpoints of the internal OpenAPI schema (docs/api/openapi-internal-v1.json)", () => {
    const openapi = JSON.parse(fs.readFileSync(OPENAPI_FILE, "utf8")) as {
      paths: Record<string, Record<string, unknown>>;
    };
    const unknown = manifest.endpoints
      .filter((e) => e.scope !== "public")
      .filter((e) => openapi.paths[e.path]?.[e.method.toLowerCase()] === undefined)
      .map((e) => `${e.method} ${e.path}`);
    expect(unknown).toEqual([]);
  });

  it("uses a small set of resource kinds, each a snake_case name the sweeps fill", () => {
    const kinds = new Set(manifest.endpoints.flatMap(kindsOf));
    for (const kind of kinds) expect(kind).toMatch(/^[a-z][a-z_]*$/);
    for (const kind of ["invoice", "bill", "pay_stub", "slip", "document", "loan", "item"]) {
      expect(kinds.has(kind)).toBe(true);
    }
  });

  it("covers every API path the app's source calls (src/ and app/)", () => {
    const found = scanTree([path.join(MOBILE, "src"), path.join(MOBILE, "app")], MOBILE);
    // the app's sign-in and remote config are found (proves the scan reads the source)
    expect(found.map((f) => f.path)).toEqual(
      expect.arrayContaining(["/oauth/token/", "/api/v1/mobile/config"]),
    );
    const missing = uncovered(manifest, found).map(
      (f) => `${f.file}:${f.line} ${f.method ?? "*"} ${f.path}`,
    );
    expect(missing).toEqual([]);
  });

  it("fails for a call the manifest lacks — by path, and by method on the typed client", () => {
    const source = [
      "// api.GET('/api/v1/o/{org}/in-a-comment') is ignored",
      'const a = api.GET("/api/v1/o/{org}/invoices/{public_id}", { params });',
      'const b = api.DELETE("/api/v1/o/{org}/invoices/{public_id}", { params });',
      "const c = `/api/v1/o/${org}/brand-new-endpoint`;",
      'const d = api.POST("/api/v1/o/{org}/expense-claims?draft=1", {});',
    ].join("\n");
    const found = scanSource(source, "src/features/example/Screen.tsx");
    expect(found.map((f) => `${f.method ?? "*"} ${f.path}`)).toEqual([
      "GET /api/v1/o/{}/invoices/{}",
      "DELETE /api/v1/o/{}/invoices/{}",
      "* /api/v1/o/{}/brand-new-endpoint",
      "POST /api/v1/o/{}/expense-claims",
    ]);
    expect(uncovered(manifest, found).map((f) => `${f.line} ${f.method ?? "*"} ${f.path}`)).toEqual(
      ["3 DELETE /api/v1/o/{}/invoices/{}", "4 * /api/v1/o/{}/brand-new-endpoint"],
    );
  });

  it("rejects a malformed manifest", () => {
    const entry = { method: "GET", path: "/api/v1/o/{org}/x/{public_id}", scope: "org" };
    expect(() => parseManifest({ endpoints: [entry] })).toThrow(/no ids for public_id/);
    expect(() =>
      parseManifest({ endpoints: [{ ...entry, scope: "user", ids: { public_id: "x" } }] }),
    ).toThrow(/scope "org"/);
    const ok = { ...entry, ids: { public_id: "x" } };
    expect(() => parseManifest({ endpoints: [ok, ok] })).toThrow(/duplicate/);
    expect(() => parseManifest({ endpoints: [{ ...ok, method: "HEAD" }] })).toThrow(/method/);
  });
});
