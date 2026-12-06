# Public API v1 — engineering guide

The public API (`/api/public/v1/`, Django app `numo9.public_api`, deliverable W-01) opens an
organisation's books to integrations, Numo9's own apps and accountants' scripts. Decisions and
their reasons: [ADR-0019](../adr/0019-public-api-versioning-and-webhooks.md). Integrators read the
developer portal (`/developers` in the web app); this page is for the engineers who change the
API. Consumers of webhooks: [Webhooks — receiving Numo9 events](webhooks.md). Operations:
[Webhook backlog runbook](../operations/webhook-backlog.md).

## Map of the code

| Concern | Where | Notes |
|---|---|---|
| Base view, tenant context, headers | `public_api/views.py` (`PublicAPIView`) | organisation from the credential, never the URL; rate-limit, idempotency, request-log and version hooks |
| Errors | `public_api/errors.py` | RFC 9457 problem+json, stable `code`, internal codes kept in `internal_code` |
| API keys | `models.ApiKey`, `keys.py`, `auth.py` | `n9_live_<8>_<43>` / `n9_test_…`; HMAC-SHA256 with a pepper; shown once; revocation immediate |
| OAuth 2.0 | `models.OAuthClient`, `oauth.py` | django-oauth-toolkit: authorisation code + PKCE, client credentials, rotating refresh tokens |
| Scopes = products | `scopes.py`, `permissions_drf.py` | 403 `scope_missing`, 402 `product_not_in_package` (every call), 402 `organisation_read_only` |
| Rate limits | `ratelimit.py` | Redis token buckets per credential and organisation; `RateLimit-*` headers |
| Idempotency | `idempotency.py`, `models.IdempotencyRecord` | `Idempotency-Key` on POST, 24 h, replay / 409 / 422 |
| Pagination | `pagination.py` | keyset `cursor` / `next_cursor`, filters `updated_since`, `status`, `contact_id` |
| Resources | `resources/*.py` | call the same services as the web app — never duplicate a business rule |
| Webhook events | `events.py` | catalogue + `publish()` on the transactional outbox |
| Webhook delivery | `webhooks.py`, `delivery.py`, `health.py` | endpoints, signing, retries, auto-disable, rotation, test event, redelivery |
| Request log | `requestlog.py`, `models.ApiRequestLog` | one row per call, no bodies, 30 days |
| Sandboxes | `sandbox.py`, `models.ApiSandbox` | demo-seeded organisation per developer, test-mode key |
| Versioning | `versioning.py` | `Numo9-Api-Version`, `Deprecation` / `Sunset`, 410 after the sunset |
| OpenAPI | `openapi.py`, `schema_ext.py` | generated document with problem examples and the `webhooks` section |
| Settings › Developers API | `settings_api.py` (`/api/v1/o/<org>/developers/…`) | keys, OAuth apps, webhooks, deliveries, request log, sandbox |
| Web app | `frontend/src/developers/` | Settings › Developers screen and the `/developers` portal |

## Adding or changing an endpoint (checklist)

1. Subclass `PublicAPIView`; declare `required_scope` (per method), `@requires_permission(...)`
   (delegated OAuth tokens) and `@requires_feature(...)` (the feature key the UI uses).
   `tests/test_public_api_scopes.py` fails on an undeclared scope; `permission_check` and
   `check_feature_keys` fail on missing declarations.
2. Call the service the web app uses. Business errors become problems through
   `resources/documents.refusal()` (codes and params kept).
3. Lists: `paginate()` with the shared filters; details: `one()` (a foreign id is a 404) and an
   `ETag`; changes: `check_if_match()`.
4. Describe it with `extend_schema` (operation id, summary, request / response serializers, tag).
5. Regenerate the committed document and the typed client — a test fails until you do:

        cd backend && python manage.py public_api_schema --out ../docs/api/openapi-public-v1.json
        pnpm --filter @numo9/frontend run api:types

6. Run the gates: the public tenant sweep (`tests/test_public_api_sweep.py`), the contract tests
   (`tests/test_public_api_contract*.py`, Schemathesis), the Spectral lint (`.spectral.yaml`, in
   CI) and the Bruno collection (`tools/bruno/numo9-public-api`).
7. Only additive changes within v1 (new fields, optional parameters, enum values, resources,
   events). A breaking change is v2 — see versioning below.

## Webhook events

A business service publishes inside its own transaction:

```python
from numo9.public_api.events import publish  # or a producer helper below

publish(organisation, "invoice.posted", key=f"invoice.posted:{invoice.public_id}",
        aggregate=("sales.invoice", str(invoice.public_id)), payload={...})
```

`publish` refuses unknown types and calls outside a transaction; one event per key. Producers:

| Event | Producer | Status |
|---|---|---|
| `invoice.posted` / `invoice.voided` | `sales.posting.approve` / `void` | wired |
| `invoice.revised` | `sales.revise.emit_revised` (D-03b) | wired |
| `payment.received` | `sales.receipts.receive_payment` | wired; **P-02** calls `payment_received(payment, allocations, source="online")` |
| `payment.refunded` | `sales.receipts.refund_credit` | wired; **P-05** card refunds call `publish("payment.refunded", …)` |
| `bill.approved` | `purchases.bill_posting.approve` | wired |
| `stock.moved` | inventory `MovementService.record` / `reverse` | wired |
| `payrun.posted` | `payroll.posting.post` (totals only) | wired |
| `tax_payment.confirmed` | **G-09** confirm service → `tax_payment_confirmed(...)` | seam |
| `contact.updated` | contacts API (internal `_save`, public merge / upsert) | wired |

Adding an event: an `EventType` in `EVENT_TYPES` (fields documented — they generate the OpenAPI
schema and the portal), a producer helper, a test that the event exists iff the change commits.
Payloads hold ids, numbers, amounts and statuses only — never a SIN, bank details or a personal
address.

Delivery: the beat job `numo9.public_api.webhooks` (every minute) fans out committed events and
sends due deliveries — HMAC `Numo9-Signature: t=…,v1=…`, 10 s timeout, retries 1 min → 12 h until
72 h after the event, at most one request in flight per endpoint, auto-disable after 3 days of
failures with an owner / admin notification, re-enable resends 72 h, rotation keeps the old secret
24 h, redelivery keeps the event id.

## Versioning and deprecation

Every response carries `Numo9-Api-Version: 1`. To deprecate v1 once v2 exists, set
`NUMO9_PUBLIC_API_DEPRECATION = {"1": {"deprecated_at": "...", "sunset": "..."}}` (sunset at least
12 months later — enforced): responses then carry `Deprecation`, `Sunset` and
`Link: </developers/changelog>; rel="deprecation"`, and after the sunset v1 answers 410
`api_version_sunset` (the root and the OpenAPI document stay readable). Announce it in the portal
changelog.

## Security

- Keys and secrets: never logged — semgrep rules `.semgrep/numo9-api-keys.yml` and the AST test
  `tests/test_public_api_key_leakage.py`; gitleaks rules `numo9-api-key`,
  `numo9-webhook-signing-secret` (`.gitleaks.toml`).
- Webhook URLs: HTTPS only (database check), private / loopback / link-local addresses refused at
  save and again after DNS resolution at delivery (SSRF).
- Audit: every audit event written by an API call carries `meta.api_client = {kind, id, name}`.
- DAST: `tools/zap/public-api-plan.yaml` (OWASP ZAP automation plan; gate: no High / Medium).

## Performance

Targets (plan): 50 requests/s per organisation of mixed reads at p95 < 300 ms; 100 webhook
events/s. Tools: `tools/loadtest/public_api.k6.js` (staging, k6), `tools/loadtest/public_api_load.py`
(the same scenario without k6) and `tools/loadtest/webhook_throughput.py` (fan-out + delivery with
the production worker code). The runs recorded in W-01-T36 were on a shared 2-CPU development box
and did not reach the targets; a staging-sized run is still owed before the targets can be
claimed.

## Developer experience

- Settings › Developers (`/o/<org>/settings/developers`): API keys (scope picker by product,
  reveal once with a curl quick start, typed-confirmation revoke), OAuth apps, webhooks (events,
  secret reveal / rotate, test event, delivery log with details and redeliver, re-enable), request
  log; sandbox via `POST /api/v1/o/<org>/developers/sandbox`.
- Developer portal `/developers`: quick start, authentication, webhooks, reference (rendered from
  the served OpenAPI document), changelog and deprecation policy.
- Typed client: `frontend/src/api/publicClient.ts` over `public-v1.d.ts` (openapi-typescript).
- Collection: `bru run --env local --env-var apiKey=…` in `tools/bruno/numo9-public-api`.
