# Building a Numo9 companion app

Internal guide for the Numo9 product team (W-02-T31). The decision behind it is
[ADR-0022 — Companion apps](../adr/0022-companion-apps.md).

A **companion app** is an app Numo9 builds and runs itself — Numo9 Bank, Numo9 Receipts, later
Numo9 Commerce — that an organisation installs from Settings › *Numo9 apps*. There is **no
third-party marketplace**: only the publisher `numo9` can be registered (manifest schema,
registration service, database constraint and a CI guard all refuse anything else). An app uses
the same [public API](../api/reference.md) and [webhooks](../api/webhooks.md) as any
integration — if your app needs something the public API doesn't offer, add it to the public API
first.

## 1. Write the manifest { #manifest }

One JSON file per app version, validated by
`backend/numo9/companion_apps/manifest.schema.json` (JSON Schema 2020-12). The shipped manifests
are in `backend/numo9/companion_apps/manifests/`.

```json
{
  "schema_version": 1,
  "key": "bank",
  "version": "1.0.0",
  "name": { "en": "Numo9 Bank", "fr": "Numo9 Banque" },
  "description": { "en": "…", "fr": "…" },
  "publisher": "numo9",
  "scopes": ["accounting:read", "bank_statements:write"],
  "webhooks": [],
  "product_key": "app.bank",
  "feature_keys": ["app.bank.statements.read", "app.bank.statements.write"],
  "redirect_uris": [],
  "icon": "bank",
  "status": "available",
  "included_in_founding": true,
  "addon_price_monthly": "0.00",
  "platforms": ["background"]
}
```

| Field | Rule |
|---|---|
| `key` | Lower-case, 2–30 characters, never changes. The product is `app.<key>`. |
| `version` | Semantic version. An approved manifest never changes: a change is a new version. |
| `name`, `description` | English **and real French** (blank or copied French fails the lint). Brand names may be identical. |
| `publisher` | Always `numo9`. |
| `scopes` | Scopes of the public API catalogue (`numo9/public_api/scopes.py`). Each must have its French consent text. A write scope needs a `*.write` feature key in `feature_keys`. |
| `webhooks` | `[{ "url": "https://…", "events": ["invoice.posted"] }]` — subscribable W-01 events only. Created as webhook endpoints of the organisation on install. |
| `product_key`, `feature_keys` | The U-01 product (`app.<key>`, kind companion) and its feature keys `app.<key>.<area>.<read|write|approve>`; created on approval. |
| `status` | `draft`, `available` (installable), `planned` ("Coming soon", never installable) or `retired`. |
| `included_in_founding` | The founding-1,000 "all products" rule (U-08) covers the app (default `true`). |
| `addon_price_monthly` | CAD a month as an add-on (`"0.00"` allowed); `null`: only organisations whose package includes the product can install it. |

Lint it before registering: Console › *Companion apps* checks it as you type, or
`python manage.py shell -c "from numo9.companion_apps.registry import lint; print(lint(open('m.json').read()))"`.

## 2. Register and approve { #register }

```bash
python manage.py register_companion_app path/to/manifest.json          # registers and approves
python manage.py register_companion_app path/to/manifest.json --draft  # leaves a draft
python manage.py seed_companion_apps                                   # Bank, Receipts, Commerce
```

Approving a version links the product and its feature keys, applies the manifest's texts, status,
founding flag and price to the app, and **retires the previous version with a 30-day deadline**:

- installations whose granted scopes already cover the new version's are upgraded at once;
- installations that would get **new** scopes keep the old version until an owner or admin accepts
  the new permissions (re-consent); after the deadline they are suspended until they accept.

## 3. Scopes and tokens { #scopes }

Installing creates a confidential **client-credentials OAuth client** for the installation with
exactly the consented scopes. Your app's background job gets a token with the installation's
client id and secret (kept encrypted on the installation, never shown in any screen):

```bash
curl -s -X POST https://app.numo9.ca/oauth/token/ \
  -d grant_type=client_credentials -d client_id=… -d client_secret=…
```

Every call with that token passes the **installation guard** first, then the W-01 rules:

| Answer | When |
|---|---|
| 401 | The installation was uninstalled (its client and tokens are gone). |
| 403 `companion_apps.suspended` | Switched off by the organisation, or the app / version switched off by Numo9, or a demo sandbox used outside its demo organisation. |
| 402 `product_not_in_package` | The app's own product is no longer entitled (package, add-on, founding flag). |
| 403 `scope_missing` | The operation's scope isn't among the installation's scopes. |
| 402 `product_not_in_package` / `organisation_read_only` | W-01 rules of the operation's product and read-only organisations. |

The generated **scope sweep** (`tests/test_companion_apps_enforcement.py`) calls every public
endpoint with installation tokens missing that endpoint's scope and expects 403 — a new endpoint
is covered automatically (`public_api.guards.endpoint_scope_map`).

## 4. Webhooks { #webhooks }

The manifest's webhooks become W-01 endpoints of the organisation (signed, retried, logged). The
delivery worker asks the installation's state **at send time**: suspended → deliveries wait and go
out on resume; uninstalled → due deliveries are dropped, so nothing is sent after an uninstall.
Verify signatures exactly as the [webhooks guide](../api/webhooks.md) says.

## 5. Uninstall, data and billing { #uninstall }

Uninstall is one transaction: tokens revoked (RFC 7009 semantics), client disabled, webhook
endpoints removed with their pending deliveries, an add-on ended, status `uninstalled`, audit
entry. **Everything the app created stays** (statement lines, invoices — the ledger is
append-only). Re-installing creates a new installation with a fresh consent; the old row stays
for history. Add-on starts and ends go to Stripe through the outbox
(`companion_app.addon.started` / `.ended`, job `numo9.companion_apps.addon_billing`); a CAD 0.00
add-on needs no Stripe call. Incident: `python manage.py revoke_installation <id> --reason "…"`.

## 6. Test your app { #testing }

- The reference app is **Numo9 Bank's stub** (`numo9/companion_apps/bank_stub.py`): token →
  `GET /api/public/v1/bank-accounts` → `POST /api/public/v1/bank-accounts/<id>/statement-lines`
  (lines go through `BankStatementSource`; a rerun imports 0 duplicates). Run it against a server
  with `NUMO9_BANK_STUB_ENABLED=1 python manage.py run_bank_stub <installation id> --base-url …`.
- Install your app on a **demo organisation** to try it safely: the installation is a sandbox
  (demo data only, left out of platform metrics).
- Tests to copy: `tests/companion_app_helpers.py` (`registered`, `install_app`, `app_token`,
  `call`), the property test (`tests/test_companion_apps_property.py`, 1,000 random
  install / uninstall / upgrade sequences) and the marketplace guard
  (`tests/test_companion_apps_no_marketplace.py`, a CI step).
- Health: three consecutive failed calls or webhook deliveries turn the installation's health red
  in its Activity tab and notify the organisation's owners and admins once.
