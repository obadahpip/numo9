# Tax-payment providers — integration guide

How Numo9 sends tax payments (GST/HST, QST, payroll source deductions, corporate instalments) to
the CRA and Revenu Québec, and how to add a provider. Decision record:
[ADR-0017 — Tax-payment route](../adr/0017-tax-payment-route.md) (plan "ADR-003"). Operations:
[runbook — tax-payment providers](../operations/runbook.md#tax-payment-provider-incidents-p-06).

!!! warning "Not a live integration yet"
    No CRA-listed payment service provider is contracted (the Client's choice, ADR-0017). The
    sandbox stub, the HTTP stub and the bank-file route are complete and tested; the production
    adapter is a feature-flagged skeleton whose contract run is reported **"not executed — no
    provider"**. Tests that pass against the stubs are not proof of a real provider.

## The pieces

| Module (`backend/numo9/taxproviders/`) | What it does |
|---|---|
| `interface.py` | `TaxPaymentProvider` (quote / initiate / status / cancel / health), the int-cent dataclasses, `PaymentStatus`, errors, and the facade G-09 calls (`resolve_route`, `get_provider`, `parse_program_account`…). **The only module `numo9.taxpayments` may import** (import-linter contract). |
| `status.py` + `data/status_map.json` | Provider words → `initiated / submitted / confirmed / failed / cancelled / needs_review`; unknown → `needs_review`. |
| `registry.py` | Adapters by key, route `provider` or `bank_file`, optional platform feature flag; `resolve(organisation)` from `TaxPaymentRouteConfig`. |
| `calls.py` | Every adapter call logged as a `ProviderCall`: request redacted, response encrypted, outcome, latency. |
| `service.py` | The gateway: initiate (idempotent per key) and track (`TrackedPayment`), status, cancel, `apply_status` → `STATUS_LISTENERS` (G-09). |
| `poller.py` / `tasks.py` | Beat job every 5 min: payments due a check (5 min for 24 h, then hourly, none once final). |
| `webhooks.py` / `api.py` | Signed provider webhooks (HMAC-SHA256, 5-minute window, dedupe per event id). |
| `routes.py` / `api.py` | Settings ▸ Tax payment route API and "Test connection". |
| `program_accounts.py` + `data/program_accounts.json` | BN check digit, program identifiers (RT, RP, RC, TQ, RS) as data, remittance reference. |
| `secrets.py` + `ProviderAccount` | Platform-level credentials and webhook secret, encrypted; the one reader. |
| `adapters/stub.py`, `stub_engine.py` | The deterministic sandbox (controls: delay, forced outcome, fail-on-nth). |
| `adapters/http.py`, `stubserver.py` | The HTTP client base (10 s timeout, retries for idempotent calls only, mTLS, signing hook) and the `provider-stub` service. |
| `adapters/bank_file.py` | CPA 005 (shared `numo9.eft.service`) or bank CSV bill-payment file; submitted on download, confirmed by the person. |
| `adapters/production.py` | The Client's provider — skeleton behind `taxpayments.production_provider`. |

## Rules every adapter keeps

1. **Money is int cents** at the boundary (`to_cents` refuses a fraction of a cent).
2. **Idempotency** — `initiate(request, key)` with the same key returns the same payment; the
   same key with another request raises `IdempotencyConflict`. After a timeout, poll `status`;
   never initiate again with a new key.
3. **Statuses are normalised** through the mapping table; never invent a status. A word you don't
   know is `needs_review`.
4. **Cancel** may be refused (`CancelResult(cancelled=False, reason=…)`): set
   `supports_cancel_after_submit` truthfully.
5. **Typed errors** — `ProviderTimeout` (outcome unknown), `ProviderUnavailable` (down or not
   configured), `ProviderRefused`, `UnknownReference`, `IdempotencyConflict`; set `retryable`
   honestly.
6. **No secrets in logs or exceptions**; credentials come from `secrets.py` only (semgrep rules
   in `.semgrep/numo9-taxproviders.yml`).

## Adding an adapter

1. **Write the class** in `adapters/<name>.py`, subclassing `TaxPaymentProvider`; for an HTTP
   API build on `HttpProviderClient` (timeouts, retries, mTLS and signing are done):

    ```python
    class AcmePayProvider(TaxPaymentProvider):
        key = "acmepay"
        label = "AcmePay"
        supports_cancel_after_submit = False
        supports_webhooks = True

        def initiate(self, request, idempotency_key):
            _code, body = self.client.request(
                "POST", "/payments", operation="initiate",
                idempotency_key=idempotency_key, json={...},
            )
            raw = body["state"]
            return ProviderPayment(self.key, body["id"], normalise(self.key, raw), raw,
                                   request.amount_cents)
    ```

2. **Map its statuses** in `data/status_map.json` under its key.
3. **Register it** in `TaxProvidersConfig.ready`:
   `registry.register(AcmePayProvider, flag="taxpayments.acmepay")` (a flag lets you pilot it).
4. **Credentials**: a `ProviderAccount` row (Django admin, platform staff) with the base URL,
   credentials JSON and webhook secret — never in code or committed settings.
5. **Webhooks** (if it pushes): override `parse` in `webhooks.py` if its payload differs, and
   give it its signing secret; the endpoint is
   `/api/v1/taxpayments/providers/<key>/webhook`.
6. **Contract suite**: add a driver to `tests/test_taxproviders_contract.py` (how to settle a
   payment in its sandbox) and run it against the sandbox. It must pass idempotency, transitions,
   cancel semantics, amount rounding and unknown references. Record the run in ADR-0017.
7. **Import rule**: if you add a module to `numo9.taxproviders`, add it to the forbidden list of
   the import-linter contract (the contract test tells you).

Nothing in G-09 changes: the route settings list the new provider, and payments use it through
the interface.

## The bank-file route

- **CPA 005** — one credit per payment through the shared EFT service (N-06): the originator's
  next file creation number, character-set checks, the file re-validated against the layout,
  stored encrypted in the EFT file store. Payee = the agency's bill-payment account; cross
  reference = the 15-character program account; sundry = the period end (`P20260930`).
- **CSV** — `payee, payee_account, amount, payment_date, reference`, stored in Documents with the
  period and the `tax-payment` tag.
- Payee details per bank are **client input** (`data/payees.json`, `client_confirmed: false`):
  files are refused until confirmed, except with `NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES` in
  development and tests.

## Developing with the stubs

- In-process: route **Payment provider** → *Sandbox provider (stub)*. Force outcomes in the
  Django admin (Sandbox payments → actions) or `manage.py taxpayment_stub force <ref> confirm
  --org <org>`; set delays / outcomes with `manage.py taxpayment_stub settings --org <org>`.
- Over HTTP: `docker compose -f docker-compose.dev.yml up provider-stub` (or
  `python -m numo9.taxproviders.stubserver --port 8090`), route → *Sandbox provider over HTTP*;
  the backend reads `NUMO9_TAXPAY_STUB_URL` / `NUMO9_TAXPAY_STUB_TOKEN`.

## Settings

| Setting | Meaning |
|---|---|
| `NUMO9_TAXPAY_HTTP_TIMEOUT` | Provider HTTP timeout, seconds (10). |
| `NUMO9_TAXPAY_STUB_URL` / `_TOKEN` | The provider-stub service. |
| `NUMO9_TAXPAY_PROVIDER_URL` / `_TOKEN` / `_CLIENT_CERT` / `_CLIENT_KEY` | Production provider (until a `ProviderAccount` exists). |
| `NUMO9_TAXPAY_WEBHOOK_SECRET_<KEY>` | A provider's webhook secret (until a `ProviderAccount` exists). |
| `NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES` | Build bank files from placeholder payees (dev / tests only). |
