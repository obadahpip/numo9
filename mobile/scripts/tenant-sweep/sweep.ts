// Y-01-T36: the cross-organisation sweep through the app's own API client, against a running
// server (staging / a local `manage.py runserver`). CLI: scripts/tenant-sweep.ts; the same checks
// run in CI on every PR as backend/tests/test_mobile_tenant_sweep.py.
//
// Signs in with the app's sign-in (src/auth/http.ts: OAuth password grant of `numo9-mobile`) and
// sends every request with the app's client (src/api: bearer token, X-Client, X-Numo9-Org,
// X-Request-ID, Idempotency-Key on writes) — as Org 1's user, with Org 2's ids:
//
//   org        /api/v1/o/<Org 2>/…/<Org 2 id> (active org Org 2)         → 404
//              /api/v1/o/<Org 1>/…/<Org 2 id> (active org Org 1)         → 404
//   header     X-Numo9-Org: Org 2                                         → 404
//              X-Numo9-Org: Org 1, Org 2 ids                              → 404
//   user       another person's id (device)                               → 404
//   lists      Org 1's own lists / user-level reads contain no Org 2 id or name
//   removed    a removed practice member of Org 2 (optional)              → 404 everywhere
import { createApiClient } from "@/api";
import { createAuthHttp } from "@/auth/http";

import { fillPath, kindsOf, type Manifest, type ManifestEntry, type Method } from "./manifest";

export interface SweepUser {
  email: string;
  password: string;
  /** TOTP code, when the account uses an authenticator app. */
  otp?: string;
}

export interface SweepFixture {
  /** e.g. https://staging.numo9.ca */
  baseUrl: string;
  /** Org 1's user and organisation (the one who must see nothing of Org 2). */
  attacker: SweepUser & { org: string };
  /** Org 2 and one real id of every resource kind the manifest names. */
  victim: { org: string; ids: Record<string, string>; secrets?: string[] };
  /** Optional: a practice member removed from Org 2's practice — must get 404 on all of Org 2. */
  removedMember?: SweepUser;
}

export interface SweepRow {
  who: string;
  check: string;
  method: Method;
  path: string;
  url: string;
  status: number;
  expected: string;
  ok: boolean;
  note?: string;
}

export interface SweepResult {
  rows: SweepRow[];
  failures: SweepRow[];
  /** Isolation requests (expected 404) and how many were refused. */
  isolation: { total: number; refused: number; percent: number };
}

export interface SweepOptions {
  fixture: SweepFixture;
  manifest: Manifest;
  fetch?: (request: Request) => Promise<Response>;
  /** Default `numo9-mobile/<version> (ios)` like the app. */
  clientHeader?: string;
  log?: (line: string) => void;
}

/** 404, or 405 (the view has no such verb): neither reveals anything. */
const REFUSED = new Set([404, 405]);

type Loose = (
  path: string,
  init: {
    params?: { path?: Record<string, string>; query?: Record<string, string> };
    body?: object;
  },
) => Promise<{ response: Response; data?: unknown; error?: unknown }>;

/** The app's client with a path known only at run time (the typed client wants literals). */
function looseCall(api: ReturnType<typeof createApiClient>, method: Method): Loose {
  return (api as unknown as Record<Method, Loose>)[method].bind(api);
}

interface Answer {
  status: number;
  /** The body as the client parsed it (openapi-fetch has read the stream already). */
  text: string;
}

interface Session {
  call(entry: ManifestEntry, org: string | null, ids: Record<string, string>): Promise<Answer>;
}

async function signIn(options: SweepOptions, user: SweepUser): Promise<Session> {
  const clientHeader = options.clientHeader ?? "numo9-mobile/1.0.0 (ios)";
  const auth = createAuthHttp({
    baseUrl: options.fixture.baseUrl,
    clientHeader,
    locale: () => "en-CA",
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  const token = await auth.passwordGrant({
    email: user.email,
    password: user.password,
    ...(user.otp ? { otp: user.otp } : {}),
  });
  let active: string | null = null;
  const api = createApiClient({
    baseUrl: options.fixture.baseUrl,
    clientHeader,
    tokens: {
      getAccessToken: async () => token.access_token,
      refresh: async () => null,
      onAuthFailure: () => undefined,
    },
    activeOrg: () => active,
    rateLimitRetries: 3,
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  return {
    async call(entry, org, ids) {
      active = org;
      const path: Record<string, string> = {};
      for (const [name, spec] of Object.entries(entry.ids)) {
        path[name] = spec.startsWith("=") ? spec.slice(1) : (ids[spec] ?? "");
      }
      if (entry.scope === "org" && org !== null) path.org = org;
      const query: Record<string, string> = {};
      for (const [name, spec] of Object.entries(entry.query)) {
        query[name] = spec.startsWith("=") ? spec.slice(1) : (ids[spec] ?? "");
      }
      const init = {
        params: { path, query },
        ...(entry.method === "GET" ? {} : { body: {} }),
      };
      const { response, data, error } = await looseCall(api, entry.method)(entry.path, init);
      const body = data ?? error;
      return {
        status: response.status,
        text: typeof body === "string" ? body : (JSON.stringify(body) ?? ""),
      };
    },
  };
}

function secretsOf(fixture: SweepFixture): string[] {
  return [
    fixture.victim.org,
    ...Object.values(fixture.victim.ids),
    ...(fixture.victim.secrets ?? []),
  ].filter((s) => s.length > 0);
}

function leakedIn(answer: Answer, secrets: readonly string[]): string[] {
  return secrets.filter((s) => answer.text.includes(s));
}

/** Every kind the manifest needs that the fixture has no id for. */
export function missingKinds(manifest: Manifest, fixture: SweepFixture): string[] {
  const kinds = new Set(manifest.endpoints.flatMap(kindsOf));
  return [...kinds].filter((k) => fixture.victim.ids[k] === undefined).sort();
}

/** The requests the sweep will send (dry run): who, check, method, URL. */
export function plan(manifest: Manifest, fixture: SweepFixture): Omit<SweepRow, "status" | "ok">[] {
  const { attacker, victim } = fixture;
  // a dry run may lack ids: show the kind instead (":invoice")
  const placeholders = Object.fromEntries(
    manifest.endpoints.flatMap(kindsOf).map((kind) => [kind, `:${kind}`]),
  );
  const ids = { ...placeholders, ...victim.ids };
  const rows: Omit<SweepRow, "status" | "ok">[] = [];
  const add = (check: string, e: ManifestEntry, org: string | null, expected: string) =>
    rows.push({
      who: "attacker",
      check,
      method: e.method,
      path: e.path,
      url: fillPath(e, e.scope === "org" ? org : null, ids),
      expected,
    });
  for (const e of manifest.endpoints) {
    const hasIds = kindsOf(e).length > 0;
    if (e.scope === "public") continue;
    if (e.scope === "org") {
      add("org2-path", e, victim.org, "404");
      if (hasIds) add("org1-path+org2-ids", e, attacker.org, "404");
      else if (e.method === "GET") add("org1-list", e, attacker.org, "no Org 2 data");
    } else if (e.scope === "header") {
      add("org2-header", e, victim.org, "404");
      if (hasIds) add("org1-header+org2-ids", e, attacker.org, "404");
      else if (e.method === "GET") add("org1-list", e, attacker.org, "no Org 2 data");
    } else if (hasIds) {
      add("org2-owned", e, null, "404");
    } else if (e.method === "GET") {
      add("org1-list", e, attacker.org, "no Org 2 data");
    }
  }
  if (fixture.removedMember) {
    for (const e of manifest.endpoints) {
      if (e.scope !== "org" && e.scope !== "header") continue;
      if (e.path.startsWith("/api/v1/me/employee")) continue;
      rows.push({
        who: "removed member",
        check: "removed-practice-member",
        method: e.method,
        path: e.path,
        url: fillPath(e, e.scope === "org" ? victim.org : null, ids),
        expected: "404",
      });
    }
  }
  return rows;
}

/** Run the sweep. Never throws for a leak: the result lists the failures. */
export async function runTenantSweep(options: SweepOptions): Promise<SweepResult> {
  const { fixture, manifest } = options;
  const missing = missingKinds(manifest, fixture);
  if (missing.length > 0) throw new Error(`the fixture has no Org 2 id for: ${missing.join(", ")}`);
  const log = options.log ?? (() => undefined);
  const secrets = secretsOf(fixture);
  const byEntry = new Map(manifest.endpoints.map((e) => [`${e.method} ${e.path}`, e]));
  const sessions = new Map<string, Session>();
  sessions.set("attacker", await signIn(options, fixture.attacker));
  if (fixture.removedMember) {
    sessions.set("removed member", await signIn(options, fixture.removedMember));
  }

  const rows: SweepRow[] = [];
  for (const step of plan(manifest, fixture)) {
    const entry = byEntry.get(`${step.method} ${step.path}`);
    const session = sessions.get(step.who);
    if (!entry || !session) continue;
    const victimSide = step.check.startsWith("org2") || step.who === "removed member";
    let org: string | null = victimSide ? fixture.victim.org : fixture.attacker.org;
    if (step.check === "org2-owned") org = null;
    const response = await session.call(entry, org, fixture.victim.ids);
    let ok: boolean;
    let note: string | undefined;
    if (step.expected === "404") {
      ok = REFUSED.has(response.status);
    } else {
      const leaked = leakedIn(response, secrets);
      ok = response.status < 500 && leaked.length === 0;
      if (leaked.length > 0) note = `leaked: ${leaked.join(", ")}`;
    }
    const row: SweepRow = { ...step, status: response.status, ok, ...(note ? { note } : {}) };
    rows.push(row);
    log(`${ok ? "PASS" : "FAIL"} ${row.who} ${row.check} ${row.method} ${row.url} → ${row.status}`);
  }
  const isolation = rows.filter((r) => r.expected === "404");
  const refused = isolation.filter((r) => r.ok).length;
  return {
    rows,
    failures: rows.filter((r) => !r.ok),
    isolation: {
      total: isolation.length,
      refused,
      percent: isolation.length ? Math.round((10000 * refused) / isolation.length) / 100 : 0,
    },
  };
}

/** The sweep report as Markdown (attach to the PR description). */
export function renderMarkdown(result: SweepResult, baseUrl: string): string {
  const lines = [
    "# Mobile tenant-isolation sweep (staging, Y-01-T36)",
    "",
    `- Server: ${baseUrl}`,
    `- Requests: ${result.rows.length} — isolation checks: ${result.isolation.total}, ` +
      `answered 404/405: ${result.isolation.refused} (**${result.isolation.percent} %**)`,
    `- Failures: **${result.failures.length}**`,
    "",
    "| | Who | Check | Method | Path | Status | Expected |",
    "|---|---|---|---|---|---|---|",
    ...result.rows.map(
      (r) =>
        `| ${r.ok ? "PASS" : "FAIL"} | ${r.who} | ${r.check} | ${r.method} | \`${r.path}\` | ` +
        `${r.status} | ${r.expected}${r.note ? ` — ${r.note}` : ""} |`,
    ),
  ];
  return `${lines.join("\n")}\n`;
}
