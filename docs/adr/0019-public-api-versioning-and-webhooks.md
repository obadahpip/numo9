# ADR-0019: Public API v1 — URL-major versioning, org-scoped credentials (API keys + OAuth 2.0), problem+json errors, keyset pagination and signed at-least-once webhooks from the transactional outbox

| | |
|---|---|
| **Status** | proposed — becomes accepted when the W-01 pull request is merged |
| **Date** | 2026-12-06 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | W-01-T01 (the phase plan calls it "ADR-006"; repository numbering is sequential and ADR-0006 is already the invoice-revision decision, so it is ADR-0019 — renumber on merge if another Phase 4 ADR takes the number first). Builds on [ADR-0004](0004-entitlement-resolution-and-caching.md) (entitlements, the 402 contract) and [ADR-0006](0006-invoice-revisions.md) (invoice revisions). |

## Context and problem statement

Until Phase 4 the only API is the internal `/api/v1`, used by the web app with a session cookie
and an organisation in the URL. Phase 4 (W-01) opens Numo9 to integrations, Numo9's own companion
apps (Phase 7 mobile, Phase 8) and accountants' scripts: a **public, versioned, documented** API
with API keys and OAuth clients per organisation, scopes that are the products of the package
(U-01 feature keys), signed webhooks, rate limits and a full-ledger export (gaps #48 and #50 —
Xero has a closed network and no generic ledger export). The interface becomes a contract the
moment a third party codes against it, so its shape — versioning, authentication, tenancy,
errors, pagination, concurrency, idempotency, webhooks — has to be fixed before the first
resource ships.

## Decision drivers

1. **Same rules as the UI** — every write goes through the same services as the web app (no
   duplicate business logic); tenant isolation (A-01), entitlements (402, U-03), approval and
   lock rules (A-03, A-05), audit (A-04) and invoice revisions (D-03b) apply unchanged.
2. **No breaking change without warning** — integrators get at least 12 months.
3. **Least privilege, revocable at once** — a credential carries only the products it needs,
   is shown once, is never stored in clear and stops working the moment it is revoked.
4. **Machine-readable everything** — one OpenAPI 3.1 document generated from the code is the
   contract (docs, typed clients, contract tests); errors have stable codes.
5. **Reliable integration** — retries never duplicate (idempotency keys, ETags), lists don't skip
   or repeat rows while data changes, webhooks are delivered at least once and verifiable by any
   HTTP consumer.
6. **Operable on the planned hardware** — Redis and Celery already run (A-08, S-06); no new
   infrastructure service.

## Considered options

| Concern | Options considered | Chosen |
|---|---|---|
| Versioning | (a) major version in the URL, (b) media-type versioning, (c) date-based header versions (Stripe style) | (a) `/api/public/v1/`; additive changes only within v1 |
| Tenant | (a) organisation in the URL as in `/api/v1/o/<org>/`, (b) organisation **from the credential** | (b) — a credential belongs to one organisation; a URL can't point it elsewhere |
| Authentication | (a) API keys only, (b) OAuth 2.0 only, (c) both | (c) API keys for the organisation's own scripts; OAuth 2.0 (django-oauth-toolkit) for apps acting for a user (authorisation code + PKCE) and org-owned integrations (client credentials) |
| Key storage | (a) Argon2id hash, (b) keyed SHA-256 (HMAC with a server pepper) | (b) — keys are 256-bit random, so a slow hash adds no protection against guessing but costs ~50 ms per request; the pepper makes a stolen table useless without the server secret |
| Errors | (a) the internal `{detail, code}` body, (b) RFC 9457 (formerly 7807) `application/problem+json` | (b), keeping the internal `code` as an extension member |
| Pagination | (a) offset/limit, (b) keyset (cursor) | (b) — stable under inserts and deletes; offset pages skip or repeat rows when data changes |
| Concurrency | (a) last write wins, (b) ETag / If-Match | (b) — invoices use their revision-aware `version`; 412 on a stale tag |
| Webhook delivery | (a) send in the request that made the change, (b) transactional outbox + Celery relay | (b) — the D-03b `OutboxEvent` table, written in the business transaction |
| Webhook signature | (a) a shared secret in a header, (b) HMAC-SHA256 over timestamp + body | (b) `Numo9-Signature: t=<unix>,v1=<hex>` |

## Decision outcome

### Versioning and deprecation

- Base path **`/api/public/v1/`** (URL namespace `public_api`). Every response carries
  `Numo9-Api-Version: 1`.
- Within v1 only **additive** changes: new resources, new optional parameters, new response fields,
  new enum values documented as open sets, new webhook event types. Integrators must ignore
  unknown fields.
- A breaking change ships as **v2** beside v1. From the day v2 is released every v1 response
  carries `Deprecation: @<unix time>` (RFC 9745) and `Sunset: <HTTP date>` (RFC 8594) at least
  **12 months** later, plus `Link: <…/developers/changelog>; rel="deprecation"`. After the sunset
  date v1 answers `410 Gone` (problem `api_version_sunset`).
- The OpenAPI document is generated from the code (drf-spectacular) and contract-tested
  (Schemathesis) in CI; a removed field or operation fails the contract job.

### Tenancy

The organisation is **never** in the URL: it is the credential's organisation, put into the
tenant context (`org_context`) for the whole request after authentication — managers,
row-level security and audit see exactly what they see for a web request in that organisation.
A foreign object id answers `404` (same as an unknown id). The tenant sweep (A-01-T09) gets a
public-API variant that calls every public route with a credential of Org 2 and Org 1's ids.

### Credentials

| | API key | OAuth 2.0 — authorisation code + PKCE | OAuth 2.0 — client credentials |
|---|---|---|---|
| For | the organisation's own scripts and integrations | an app acting for a signed-in Numo9 user (companion apps, partner apps) | an org-owned server integration |
| Format | `n9_live_<8>_<secret>` / `n9_test_<8>_<secret>` (prefix public, secret 43 chars base64url = 256 bits) | opaque bearer access token (1 h) + rotating refresh token | opaque bearer access token (1 h) |
| Owner | organisation (`ApiKey`) | OAuth client (`OAuthClient` → DOT `Application`) owned by the organisation | same |
| Acts as | the integration, limited by its scopes; `created_by` user recorded on records it creates | the user, limited by the token's scopes **and** the user's own permissions | the integration, limited by its scopes |

- Shown **once**; stored as `HMAC-SHA256(pepper, secret)`; looked up by prefix and compared in
  constant time. Revocation is immediate (no cache of positive lookups). Test-mode keys only work
  on sandbox organisations (W-01-T29).
- Every audit event written by an API call carries `meta.api_client = {"kind", "id", "name"}`
  (`api_client_id` in the plan).

### Scopes = products

Scopes are a fixed catalogue (`numo9.public_api.scopes`), each mapped to a U-01 **product** and
its feature keys: `accounting:read`, `accounting:write`, `tax:read`, `payroll:read`,
`inventory:read`, `inventory:write`, `finance:read`, `files:write`, `webhooks:manage`. On every
call:

1. the operation's scope is not granted to the credential → **403** `scope_missing`
   (naming the scope);
2. the scope's product is not in the organisation's package (U-03 engine, same cache) →
   **402** `product_not_in_package` (naming the product and the packages that include it) —
   checked on every request, so a package downgrade takes effect on the next call;
3. the operation's own feature key (e.g. `accounting.contacts.read`) is checked like the UI does.

### Errors — `application/problem+json` (RFC 9457)

```json
{"type": "https://numo9.ca/problems/product_not_in_package", "title": "Product not in package",
 "status": 402, "detail": "This organisation's package does not include Payroll.",
 "instance": "urn:numo9:request:5f0c…", "code": "product_not_in_package",
 "product": "payroll", "packages": [{"code": "complete", "name": "Complete"}]}
```

`code` is stable; validation errors add `errors: {"field": [{"code", "message"}]}`; 429 adds
`retry_after`; the internal codes of the services the API reuses (`sales.revision.conflict`, …) are
kept in `internal_code`.

### Requests and responses

- **Lists**: keyset pagination — `?limit=` (1–200, default 50) and `?cursor=` (opaque, from
  `next_cursor`); body `{"data": [...], "has_more": bool, "next_cursor": str|null}`. Order is the
  row's id (insertion order) or, with `updated_since`, (`updated_at`, id). Shared filters:
  `updated_since`, `status`, `contact_id`.
- **Money** as decimal strings (`"1017.00"`), currency ISO 4217; dates ISO 8601; ids are the
  records' public UUIDs; invoices also expose `number_display` (`101-1`).
- **Idempotency**: `POST` accepts `Idempotency-Key` (≤ 255 chars). The first response (status +
  body) is stored for 24 h per credential and key with a hash of the request; a repeat returns it
  with `Idempotent-Replayed: true`; the same key with a different body → **422**
  `idempotency_key_reused`; while the first is still running → **409** `idempotency_in_progress`.
- **Concurrency**: resources return `ETag`; `PATCH`/`PUT` and invoice revisions honour
  `If-Match` — stale → **412** `precondition_failed`; invoice revisions without one → **428**.
  A change to a posted invoice through the API creates a revision (101 → 101-1, ADR-0006); it
  never edits the posted record.
- **Rate limits**: Redis token buckets per credential and per organisation (S-06 limiter);
  every response has `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (IETF
  draft-ietf-httpapi-ratelimit-headers); an empty bucket answers **429** with `Retry-After`.
- **Request log**: one row per call (credential, method, path, status, latency, request id; no
  bodies), kept 30 days.

### Webhooks

- **Events** come from the transactional outbox (`numo9.jobs.outbox`, D-03b-T17): a service
  calls `numo9.public_api.events.publish(...)` inside its transaction; a rolled-back change
  leaves no event. Catalogue v1: `invoice.posted`, `invoice.revised`, `invoice.voided`,
  `payment.received`, `payment.refunded`, `bill.approved`, `stock.moved`, `payrun.posted`,
  `tax_payment.confirmed`, `contact.updated` (+ `webhook.test`).
- **Envelope**: `{"id": "<event uuid>", "type", "created", "api_version": "1", "organisation":
  {"id"}, "data": {...}}`. Payloads carry ids, numbers, amounts and statuses — never SIN, bank
  account numbers or personal addresses.
- **Signature**: `Numo9-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<raw body>")>`
  plus `Numo9-Event-Id`, `Numo9-Event-Type`. Consumers reject timestamps older than **5 minutes**
  (replay protection) and deduplicate on the event id (redelivery keeps it). During a secret
  rotation both secrets sign for 24 h (two `v1=` values).
- **Delivery**: at least once; POST with a **10 s** timeout; 2xx = delivered; anything else
  retries with exponential backoff (1 min, 5 min, 30 min, 2 h, 6 h, 12 h, then every 12 h) up to
  **72 h** after the event; oldest first per endpoint, at most one request in flight per
  endpoint. Every attempt is logged (status, latency, response excerpt ≤ 2 kB).
- **Endpoint health**: HTTPS only (private and loopback addresses refused outside dev); an
  endpoint failing continuously for **3 days** is disabled and the organisation's owners and
  admins are notified (A-07); re-enabling resends the last 72 h.

### Consequences

- Good: one contract for third parties, Numo9's own apps and docs; no business rule is
  duplicated; tenant isolation and entitlements are enforced exactly as in the UI; the outbox
  makes "event iff commit" true by construction.
- Good: keyset pagination and idempotency keys make naïve client retries safe.
- Bad: two auth mechanisms to maintain → both end in the same `Principal` object and the same
  permission class; DOT is a mature, maintained library.
- Bad: webhook delivery is at-least-once, never exactly-once → documented consumer contract
  (dedupe by event id), and our redelivery keeps the id.
- Bad: no per-field sparse responses or expansions in v1 → additive later.

### Confirmation

- Unit / integration tests per task (`tests/test_public_api_*.py`), the public tenant sweep,
  Schemathesis contract tests against the generated spec (W-01-T31), the OpenAPI lint
  (W-01-T30), semgrep and gitleaks rules for key leakage (W-01-T35).
- Code review of every new public endpoint against this ADR (checklist in `docs/api/`).

## More information

- Phase plan: `docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md` § W-01.
- Developer docs: `docs/api/` (W-01-T37), developer portal `/developers` (W-01-T32).
- Revisit when v2 is planned, or if a partner needs fine-grained (per-resource) scopes.
