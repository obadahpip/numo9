# Mobile tenant-isolation sweep (Y-01-T36)

Proves that a person of **Org 1**, signed in exactly as the app signs in, cannot read or change
anything of **Org 2** through any endpoint the app uses.

## The manifest — the contract for every feature

`mobile/src/api/endpoints.manifest.json` lists every endpoint the app calls:

```json
{
  "method": "GET",
  "path": "/api/v1/o/{org}/invoices/{public_id}",
  "scope": "org",
  "ids": { "public_id": "invoice" }
}
```

- `scope`: `public` (no sign-in), `user` (signed in, no organisation), `header` (organisation
  from `X-Numo9-Org`: `/api/v1/me/employee/*`, `/api/v1/mobile/home`, upload sessions…), `org`
  (`/api/v1/o/{org}/…`).
- `ids` / `query`: each id parameter → the **resource kind** the sweep fills with Org 2's real
  id (`invoice`, `pay_stub`…); `"=1"` is a literal (revision / page number).
- `body`: only where the view validates the body before it looks the record up (so the sweep
  reaches the lookup).

**Rule for feature agents:** every endpoint a screen, hook or queue job calls must be in the
manifest (same method and path as the typed client call). `pnpm exec jest
src/api/__tests__/endpoints-manifest.test.ts` scans `src/` and `app/` for API path literals (string
or template literals starting with `/api/` or `/oauth/`; the method from `api.GET(…)`, `api.POST(…)`)
and fails on any path or method the manifest lacks; it also fails on a manifest entry the
internal OpenAPI schema does not have. A new resource kind also needs an Org 2 row in
`sweep_world()` (`backend/tests/mobile_sweep_helpers.py`) — the backend sweep fails otherwise.

## CI: the backend sweep (every PR)

`backend/tests/test_mobile_tenant_sweep.py` (marker `tenant_isolation`, so CI's
`tenant-sweep` job runs it; locally `python -m pytest --reuse-db tests/test_mobile_tenant_sweep.py`).
It signs in with the first-party OAuth client `numo9-mobile` (`POST /oauth/token/`, password
grant) and sends `Authorization: Bearer`, `X-Client: numo9-mobile/1.0.0 (ios)`, `X-Numo9-Org`,
`X-Request-ID` and `Idempotency-Key` like `src/api/transport.ts`. For every manifest entry, on its
verb:

| Check                     | Request                                                            | Expected                        |
| ------------------------- | ------------------------------------------------------------------ | ------------------------------- |
| `org2-path`               | `/api/v1/o/<Org 2>/…/<Org 2 id>`, `X-Numo9-Org: Org 2`             | 404                             |
| `org1-path+org2-ids`      | `/api/v1/o/<Org 1>/…/<Org 2 id>`                                   | 404                             |
| `org2-header`             | header-scoped endpoint, `X-Numo9-Org: Org 2`                       | 404                             |
| `org1-header+org2-ids`    | header Org 1, Org 2 ids                                            | 404                             |
| `org2-owned`              | user-level endpoint with another person's id (device)              | 404                             |
| `org1-list`               | Org 1's own lists and user-level reads                             | no Org 2 id or name in the body |
| `removed-practice-member` | an Org 2 practice accountant removed from the practice, same token | 404                             |
| control                   | Org 2's own owner / employee, same URLs                            | differs from a missing record   |

A refusal must be **identical** (status and error code) to the answer for a record that does not
exist, so it never tells that Org 2's record exists; 405 (verb not supported) also passes.

**Report:** `backend/reports/mobile-tenant-sweep.md` and `.json` (override the directory with
`NUMO9_MOBILE_SWEEP_REPORT_DIR`). CI uploads them as the `mobile-tenant-sweep-report` artifact —
attach the Markdown to the PR description.

## Employee isolation in the same organisation (Y-03-T26)

`test_mobile_employee_isolation_sweep_same_organisation` (same module and marker, so the same CI
job runs it) signs in **two employees of Org 2** like the app. Employee A (linked to his own
worker) requests employee B's records — pay stub, T4 slip, leave request, expense claim, time
entry and upload (`/o/{org}/me/uploads/…`; employees cannot open upload sessions) — on **every manifest entry whose ids
are all of these kinds** (`EMPLOYEE_KINDS` / `employee_entries()` in
`backend/tests/mobile_sweep_helpers.py`), on the entry's verb:

| Check | Request | Expected |
|---|---|---|
| `employee-b-id` | employee A, `X-Numo9-Org: Org 2`, employee B's id | 404 (or 405) with the **same status and body** as the same request for a random id (ids masked as `<id>`, `request_id` / `reference` dropped) |
| control | employee B, same URLs | differs from a missing record |
| `SIN never in a response` | every response body of the sweep, plus every `/me/employee` read of both employees | neither worker's SIN on file (`046454286`, `046 454 286`, `046-454-286`) |

A new self-service endpoint is covered as soon as it is in the manifest with one of these kinds;
a new employee-owned kind goes into `EMPLOYEE_KINDS` and gets a row of employee B in
`employee_sweep_world()`. **Report:** `backend/reports/mobile-employee-sweep.md` / `.json`, uploaded
with the tenant-sweep report.

## Staging: `mobile/scripts/tenant-sweep.ts`

The same checks through the app's **own** modules (`createAuthHttp` from `src/auth/http.ts` for
the sign-in, `createApiClient` from `src/api` for every request) against a running server:

```sh
cd mobile
node --experimental-strip-types scripts/tenant-sweep.ts --help
node --experimental-strip-types scripts/tenant-sweep.ts --fixture sweep.json --dry-run
SWEEP_ATTACKER_PASSWORD=… node --experimental-strip-types scripts/tenant-sweep.ts \
  --fixture sweep.json --out reports
```

`sweep.json` (no secrets in it — passwords come from the environment):

```json
{
  "baseUrl": "https://staging.numo9.ca",
  "attacker": {
    "email": "owner@org-one.example",
    "passwordEnv": "SWEEP_ATTACKER_PASSWORD",
    "org": "<Org 1 uuid>"
  },
  "victim": {
    "org": "<Org 2 uuid>",
    "ids": { "invoice": "<uuid>", "pay_stub": "<uuid>", "…": "…" },
    "secrets": ["Org 2's name"]
  },
  "removedMember": { "email": "removed@practice.example", "passwordEnv": "SWEEP_REMOVED_PASSWORD" }
}
```

`victim.ids` needs one id of every kind the manifest names (the script lists the missing ones;
the staging fixture loader of Y-01-T35 will produce this file). Exit code 0 = every isolation
request refused and no Org 2 data in Org 1's answers; 1 = leaks (listed, and in
`reports/mobile-tenant-sweep.md` / `.json`); 2 = usage or fixture error. Plain Node runs the app's
TypeScript through `scripts/tenant-sweep/loader.mjs` (the `@/` alias, extensionless imports, Node
shims of expo-crypto / expo-application / expo-constants / react-native). The script's checks are
unit-tested against an MSW server in `scripts/__tests__/tenant-sweep.test.ts`.
