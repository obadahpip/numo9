// Y-01-T36: the staging tenant sweep (scripts/tenant-sweep.ts) — its checks run through the app's
// own sign-in and API client against a fake server (MSW) that isolates organisations, and catch
// a server that leaks; the CLI prints its help and a dry run under plain Node.
import { spawnSync } from "node:child_process";
import * as fs from "node:fs";
import { tmpdir } from "node:os";
import * as path from "node:path";

import { apiUrl, http, HttpResponse, server, TEST_API_BASE_URL } from "@/test/msw";

import { kindsOf, parseManifest, type Manifest } from "../tenant-sweep/manifest";
import { plan, renderMarkdown, runTenantSweep, type SweepFixture } from "../tenant-sweep/sweep";

const MOBILE = path.resolve(__dirname, "../..");
const manifest: Manifest = parseManifest(
  JSON.parse(fs.readFileSync(path.join(MOBILE, "src/api/endpoints.manifest.json"), "utf8")),
);

const ORG1 = "11111111-1111-4111-8111-111111111111";
const ORG2 = "22222222-2222-4222-8222-222222222222";
const kinds = [...new Set(manifest.endpoints.flatMap(kindsOf))];
const ids = Object.fromEntries(
  kinds.map((kind, i) => [kind, `00000000-0000-4000-8000-${String(i).padStart(12, "0")}`]),
);
const fixture: SweepFixture = {
  baseUrl: TEST_API_BASE_URL,
  attacker: { email: "alex@org-one.example", password: "pw-1", org: ORG1 },
  victim: { org: ORG2, ids, secrets: ["Org Two Ltd."] },
  removedMember: { email: "sam@practice.example", password: "pw-2" },
};

interface Seen {
  method: string;
  path: string;
  authorization: string | null;
  client: string | null;
  org: string | null;
  idempotency: string | null;
}

/** A server that keeps organisations apart — unless `leak` says which answer to leak. */
function fakeServer(leak: { path?: string; listBody?: string } = {}) {
  const seen: Seen[] = [];
  const victimIds = new Set(Object.values(ids));
  server.use(
    http.post(apiUrl("/oauth/token/"), async ({ request }) => {
      const form = new URLSearchParams(await request.text());
      expect(form.get("grant_type")).toBe("password");
      expect(form.get("client_id")).toBe("numo9-mobile");
      return HttpResponse.json({
        access_token: `tok-${form.get("username")}`,
        refresh_token: "r",
        token_type: "Bearer",
        expires_in: 3600,
      });
    }),
    http.all(`${TEST_API_BASE_URL}/api/v1/*`, ({ request }) => {
      const url = new URL(request.url);
      const headerOrg = request.headers.get("X-Numo9-Org");
      seen.push({
        method: request.method,
        path: url.pathname,
        authorization: request.headers.get("Authorization"),
        client: request.headers.get("X-Client"),
        org: headerOrg,
        idempotency: request.headers.get("Idempotency-Key"),
      });
      const pathOrg = /^\/api\/v1\/o\/([^/]+)\//.exec(url.pathname)?.[1] ?? null;
      if (pathOrg && headerOrg && pathOrg !== headerOrg)
        return HttpResponse.json({}, { status: 400 });
      const org = pathOrg ?? headerOrg;
      const removed = request.headers.get("Authorization") === "Bearer tok-sam@practice.example";
      if (leak.path && url.pathname === leak.path) return HttpResponse.json({ id: "leaked" });
      const foreign =
        org === ORG2 ||
        removed ||
        [...url.pathname.split("/"), ...url.searchParams.values()].some((p) => victimIds.has(p));
      if (foreign)
        return HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });
      if (request.method !== "GET")
        return HttpResponse.json({ field: ["required"] }, { status: 400 });
      return HttpResponse.json(leak.listBody ? [{ name: leak.listBody }] : []);
    }),
  );
  return seen;
}

describe("tenant sweep (scripts/tenant-sweep.ts)", () => {
  it("sends every manifest endpoint the way the app does and finds 100 % refused", async () => {
    const seen = fakeServer();
    const result = await runTenantSweep({ fixture, manifest });
    expect(result.failures).toEqual([]);
    expect(result.isolation.percent).toBe(100);
    expect(result.isolation.total).toBeGreaterThan(150);
    expect(result.rows).toHaveLength(plan(manifest, fixture).length);
    // every endpoint of the manifest was requested at least once — except sign-in and the
    // person's own user-level writes (profile, device registration: no organisation data)
    const requested = new Set(result.rows.map((r) => `${r.method} ${r.path}`));
    const userWrite = (x: (typeof manifest.endpoints)[number]) =>
      x.scope === "user" && x.method !== "GET" && kindsOf(x).length === 0;
    for (const e of manifest.endpoints.filter((x) => x.scope !== "public" && !userWrite(x))) {
      expect(requested.has(`${e.method} ${e.path}`)).toBe(true);
    }
    // the app's headers: bearer token, X-Client, the org header never contradicting the path,
    // an idempotency key on every write
    for (const s of seen) {
      expect(s.authorization).toMatch(/^Bearer tok-/);
      expect(s.client).toBe("numo9-mobile/1.0.0 (ios)");
      if (s.method !== "GET") expect(s.idempotency).toMatch(/^[0-9a-f-]{36}$/);
      const inPath = /^\/api\/v1\/o\/([^/]+)\//.exec(s.path)?.[1];
      if (inPath) expect(s.org).toBe(inPath);
    }
    expect(seen.some((s) => s.path.startsWith("/api/v1/me/employee") && s.org === ORG2)).toBe(true);
    const md = renderMarkdown(result, TEST_API_BASE_URL);
    expect(md).toContain("(**100 %**)");
    expect(md).toContain("| PASS | removed member | removed-practice-member |");
  });

  it("reports a leak: an Org 2 record answered, Org 2 data in an Org 1 list", async () => {
    fakeServer({ path: `/api/v1/o/${ORG2}/invoices/${ids.invoice}`, listBody: "Org Two Ltd." });
    const result = await runTenantSweep({ fixture, manifest });
    const failed = result.failures.map((r) => `${r.check} ${r.method} ${r.path}`);
    expect(failed).toEqual(
      expect.arrayContaining([
        "org2-path GET /api/v1/o/{org}/invoices/{public_id}",
        "org1-list GET /api/v1/o/{org}/invoices",
      ]),
    );
    expect(result.isolation.percent).toBeLessThan(100);
    expect(result.failures.find((r) => r.check === "org1-list")?.note).toBe("leaked: Org Two Ltd.");
  });

  it("refuses to run without an Org 2 id for every kind", async () => {
    const { invoice: _gone, ...fewer } = ids;
    await expect(
      runTenantSweep({ fixture: { ...fixture, victim: { org: ORG2, ids: fewer } }, manifest }),
    ).rejects.toThrow(/no Org 2 id for: invoice/);
  });
});

describe("CLI under plain Node", () => {
  const cli = path.join(MOBILE, "scripts/tenant-sweep.ts");
  const node = (...args: string[]) =>
    spawnSync(process.execPath, ["--experimental-strip-types", "--no-warnings", cli, ...args], {
      encoding: "utf8",
      cwd: MOBILE,
    });

  it("prints its help", () => {
    const result = node("--help");
    expect(result.status).toBe(0);
    expect(result.stdout).toContain("--fixture <file>");
  });

  it("dry-runs a fixture through the app's modules without network", () => {
    const dir = fs.mkdtempSync(path.join(tmpdir(), "tenant-sweep-"));
    const file = path.join(dir, "fixture.json");
    fs.writeFileSync(file, JSON.stringify({ ...fixture, baseUrl: "https://staging.invalid" }));
    const result = node("--fixture", file, "--dry-run");
    expect(result.stderr).toBe("");
    expect(result.status).toBe(0);
    expect(result.stdout).toContain(
      `attacker\torg2-path\tGET\t/api/v1/o/${ORG2}/invoices/${ids.invoice}\t→ 404`,
    );
    expect(result.stdout).toMatch(/\d+ requests planned from \d+ endpoints/);
  });

  it("refuses a missing fixture and unknown flags (exit 2)", () => {
    expect(node().status).toBe(2);
    expect(node("--nope").status).toBe(2);
  });
});
