# ADR-0022: Companion apps — a registry of Numo9-owned apps only, installed per organisation as OAuth clients bound to the installation, scopes fixed by the consented app version, the app as a U-01 product, uninstall revokes everything in one transaction and keeps the data

| | |
|---|---|
| **Status** | proposed — becomes accepted when the W-02 pull request is merged |
| **Date** | 2026-12-14 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | W-02-T01 (the Phase 8 plan calls it "ADR-006"; repository numbering is sequential and ADR-0006 is already the invoice-revision decision, so it is ADR-0022 — renumber on merge if another ADR takes the number first). Builds on [ADR-0019](0019-public-api-versioning-and-webhooks.md) (public API, OAuth, scopes = products, webhooks) and [ADR-0004](0004-entitlement-resolution-and-caching.md) (entitlement engine, the 402 contract). |

## Context and problem statement

Client decision 4 (Plan §1.6) replaces Xero's third-party marketplace — the App Store tile in the
app launcher, the "Connected apps" page that leaves the product for `apps.xero.com` (teardown §0,
§6.17) and the closed Xero-to-Xero network (§6.16) — with **Numo9's own apps**: Numo9 Bank
(statement lines through `BankStatementSource`, F-03 replacement), Numo9 Receipts (mobile capture,
delivered inside Phase 7) and, later, Numo9 Commerce (W-03 annex). Phase 8 (W-02) needs a way to
register those apps, install one for an organisation with exactly the access it declares, sell it
as a product, and uninstall it without leaving a token, a webhook or an entitlement behind. The
W-01 public API already has OAuth clients per organisation, a scope catalogue mapped to products
and signed webhooks; this ADR fixes how apps sit on top of it.

## Decision drivers

1. **First-party only** — no third-party publisher, listing, rating or advertising can exist
   (no marketplace surface; gap "no ads", risk 5 of the phase).
2. **No back doors** — apps use the same public, versioned API and OAuth server as any
   integration (gaps #48, #50): if an app can do it, the API documents it.
3. **Least privilege, provable** — an installation can call only the operations of the scopes
   its organisation consented to; a generated sweep proves it in CI.
4. **Revocable at once** — uninstall or a kill switch stops the app on the next request.
5. **Explicit gating** — whether the app is included, an add-on (with its price) or unavailable is
   always stated, never a silent redirect (gap #41).
6. **History is kept** — records an app created stay (append-only ledger, CRA retention).

## Considered options

1. **Generic marketplace model** (publishers, listings, reviews) restricted by policy to Numo9.
2. **Internal back-channel** — companion apps call internal services or the session API directly.
3. **Numo9-only registry on top of W-01** — apps are platform records whose publisher can only be
   Numo9; an installation is an organisation record that owns one W-01 OAuth client
   (client credentials) with the consented scopes (this ADR).

## Decision outcome

**Chosen option:** "Numo9-only registry on top of W-01" (3): it meets drivers 1–4 with code that
already exists and is tested (OAuth, scopes, 402/403, webhooks, request log); option 1 builds the
surface the client ruled out, option 2 breaks driver 2 and duplicates authorisation.

### Registry (platform records, `numo9.companion_apps`)

- **`CompanionApp`** — `key` (`bank`, immutable), names and descriptions EN/FR, `publisher`
  fixed to `numo9` (database check constraint + manifest schema + registration service — three
  layers), the U-01 product `app.<key>` (catalogue kind `companion`), `status`
  `draft → available | planned → retired` (`planned` apps show "Coming soon" and are never
  installable), `included_in_founding`, `addon_price_monthly` (CAD, may be 0; empty = not sold as an
  add-on), a platform kill switch (`disabled_at`, reason, who).
- **`AppVersion`** — `version` (semver), the **manifest snapshot** (JSON, validated by the JSON
  Schema `manifest.schema.json`), its scopes and webhook subscriptions, `status`
  `draft → approved → retired`, `approved_by` / `approved_at`, a retirement deadline (default 30
  days), a per-version kill switch. Approved manifests are immutable: a change is a new version.
- Both are platform-audited (`PlatformAudited`): every change is in the platform audit log.
- Registration: Console › Companion apps or `manage.py register_companion_app manifest.json`;
  both call one service, which validates the manifest (schema, publisher, scopes ⊆ W-01
  catalogue, write scopes need a write feature key of the app's product, feature keys exist, FR
  texts present) and refuses any other publisher with "Only Numo9-owned apps can be registered".

### Installation (organisation records)

- **`AppInstallation`** (`OrgOwnedModel`; no row-level security, like the W-01 `OAuthClient`:
  token checks and platform jobs find it across organisations, it holds no business data) — app, app version, `status`
  `installed | suspended | uninstalled`, `granted_scopes`, consent (`consent_by`, `consent_at`),
  the W-01 `OAuthClient` and its DOT `Application`, billing `included | addon`, `sandbox`
  (demo organisations), an optional `pending_version` (upgrade waiting for consent), health
  counters. **At most one non-uninstalled installation per organisation and app** (partial unique
  constraint): a concurrent double install fails in the database, a repeated install returns the
  existing one. Re-installing after an uninstall creates a **new row** (the old one stays for
  history).
- Install requires `organisation.settings.manage` (Owner/Admin), an available app with an approved,
  enabled version, explicit consent to the version's exact scopes, an organisation in full mode
  that is **not** in a payment grace period or read-only (install refused with an explicit
  message), and the app's product: included in the package (or founding, below) or sold as an
  add-on. It creates, in one transaction: the installation, a confidential **client-credentials
  OAuth client** (W-01 `oauth.register`) whose scopes are the granted scopes, the webhook
  endpoints of the manifest, the audit event, and — for an add-on — an outbox event for Stripe.

### OAuth model and scope binding

- Background work of an app (Numo9 Bank's import job) uses **client credentials bound to the
  installation**; the client secret is kept encrypted on the installation for Numo9's own app
  runtime and is never shown in the organisation's screens. UI apps that act for a person use the
  W-01 authorisation code + PKCE flow of the same client model; delegated tokens keep the person's
  own permissions as a limit (ADR-0019).
- Token scopes are capped at the client's scopes, which are always the **latest consented
  version's** scopes. Every call of an installation token passes an installation guard before the
  W-01 scope check: uninstalled → 401 (the client and its tokens are gone), suspended / app or
  version switched off / sandbox outside a demo → 403 `companion_apps.suspended`, app product no
  longer entitled → 402 `product_not_in_package`; then the operation's declared scope (403
  `scope_missing`), product (402) and read-only (402) rules of W-01 apply unchanged.
- The **endpoint scope map** (every public route and method → its declared scope) is generated from
  the URL configuration; the CI sweep calls every endpoint with installation tokens missing that
  endpoint's scope and expects 403.

### Entitlement model

- An app is a U-01 product (`app.<key>`), so the U-03 engine stays the only answer to "may this
  organisation use it": it is entitled when the package includes it, an override grants it, the
  organisation is founding and the app is `included_in_founding` (U-08 "all products" covers
  companion apps only when marked), or an **add-on installation** is active (the engine asks the
  registry through a provider hook — no import of the registry in the engine).
- A planned app's product stays `planned` in the catalogue and is never entitled; making an app
  available activates its product.
- Tiles state it explicitly: *Installed*, *Included in your package*, *Add-on — CAD x/month*,
  *Available*, *Coming soon*, or unavailable with the reason and the fix.
- Paid add-ons reach Stripe through the transactional outbox (`companion_app.addon.started` /
  `.ended`), processed after commit with proration; a price of CAD 0.00 never calls Stripe.

### Uninstall semantics

One request, one transaction: every access and refresh token of the installation's client is
revoked (RFC 7009 semantics, the same as `/oauth/revoke/`) and the client disabled, its webhook
endpoints removed and their pending deliveries abandoned (the delivery worker also checks the
installation at send time, so an in-flight delivery is dropped), an add-on ends (outbox for
Stripe), the status becomes `uninstalled` with who and when, and the audit log records it. **Data
the app created stays** — statement lines, invoices, journal entries are never deleted.

### Versions, kill switches and sandboxes

- A new approved version whose scopes are within the granted ones upgrades installations at once;
  one that adds scopes leaves them on the old version with `pending_version` until an Owner/Admin
  re-consents (the added scope is unusable before) or the old version's retirement deadline passes
  (the installation is then suspended with a notice).
- Kill switches: platform per app and per version, organisation per installation (suspend /
  resume). Suspended → tokens refused (403) and webhooks paused (kept, sent on resume).
- Installations on demo organisations (U-07) are `sandbox`: their tokens reach only the demo's
  data, they stop working if the organisation stops being a demo, and they are left out of
  platform metrics.

### Consequences

- Good: no new authentication or authorisation code path — the W-01 OAuth server, scope
  catalogue, 402/403 contract, rate limits, request log and webhook worker serve the apps; the
  activity tab is the W-01 request log and delivery log filtered to the installation.
- Good: the marketplace cannot appear by accident — a third-party publisher is refused by the
  schema, the service and the database, and a CI guard asserts it.
- Bad: one OAuth client per installation multiplies clients (one per organisation × app). They
  are small rows; acceptable for the expected volume.
- Bad: the client secret of first-party apps is stored (encrypted) besides DOT's hash so Numo9's
  app runtime can obtain tokens; mitigated by S-03 encryption at rest and by never exposing it in
  any API.

### Confirmation

- `tests/test_companion_apps_*.py`: manifest schema, scope validator, install / uninstall / upgrade
  / kill switches / sandbox services, the generated scope sweep, the Hypothesis property test
  (1,000 runs), the "no third-party marketplace" guard (CI), organisation and console API contract
  and role-matrix tests.
- Playwright specs of Settings › Numo9 apps and Console › Companion apps.

## Pros and cons of the options

### Option 1 — generic marketplace restricted by policy

- Good, because opening to partners later would be a policy change.
- Bad, because it builds the very surface decision 4 excludes; a policy is one setting away from
  a marketplace.

### Option 2 — internal back-channel

- Good, because it is quicker for the first app.
- Bad, because the apps would not prove the public API (gaps #48, #50), and every app would need
  its own authorisation rules.

### Option 3 — Numo9-only registry on W-01 (chosen)

- Good, because it reuses tested security and makes the apps the public API's first consumers.
- Bad, because the public API must grow the endpoints an app needs (Numo9 Bank adds bank accounts
  read and statement-line import) before the app can ship — which is the point.

## More information

- Phase 8 plan: [Phase_8_Companion-App_Roadmap.md](../phase_plans/Phase_8_Companion-App_Roadmap.md)
  (W-02); developer guide: [Building a Numo9 companion app](../guides/companion-apps.md).
- Revisit when Numo9 Commerce leaves the annex stage (W-03) or if the client reconsiders decision 4.
