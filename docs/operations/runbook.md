# Operations runbook

Incidents the on-call engineer handles, by area: what you see, what to check, what to do. Keep
each section short and executable. Secrets (keys, rotation) are in the
[secrets runbook](../security/secrets-runbook.md).

## Stripe billing incidents (U-04-T17)

Design: [Subscription billing](../architecture/billing.md). Tools: the Stripe dashboard
(Developers → Webhooks / Events / Logs), the platform console's job dashboard (A-08), and on the
server `docker compose exec backend python manage.py billing_events` (list unprocessed events;
`--retry` queues them again; `--event evt_…` processes one now — always idempotent).

### 1. Webhooks fail at Stripe (endpoint shows 4xx/5xx)

- **See:** Stripe dashboard → Webhooks → endpoint: failed deliveries; logs `billing.webhook.refused`
  with a reason.
- **`bad_signature` / `not_configured`:** `STRIPE_WEBHOOK_SECRET` doesn't match the endpoint's
  signing secret (after a roll, or a new endpoint). Copy the endpoint's secret into the secrets
  file (`secrets.sh set <env> STRIPE_WEBHOOK_SECRET`), deploy. Then resend the failed events from
  the dashboard (Events → Resend) — duplicates are ignored, nothing runs twice.
- **5xx / timeouts:** the app or database is down — fix that first. Stripe retries for up to 3
  days with backoff; once the endpoint answers, deliveries resume by themselves.

### 2. Events stored but not processed

- **See:** `billing_events` lists events with `attempts` and an `error`; the billing page or the
  organisation's status didn't change after a payment.
- **Celery `high` queue not consuming:** check the worker (`docker compose ps`, worker logs);
  restart it. Then `billing_events --retry`.
- **`UnknownSubscription`:** the event's customer matches no organisation — a customer created
  by hand in the dashboard, or an organisation deleted. Find the organisation (customer metadata
  `numo9_org`), set its subscription's `stripe_customer_id` (Django admin), then
  `billing_events --event evt_…`.
- **Any other error:** read it, fix the cause (data or code), then retry. Never mark an event
  processed by hand.

### 3. Paid, but the organisation is still read-only / past due

1. Stripe dashboard → Customer → the invoice is **paid**? If not, it isn't an incident (PAD
   debits take 3–5 business days; the organisation keeps access while `processing`).
2. `billing_events` — the `invoice.paid` event is there and processed? If unprocessed → section 2.
   If missing → resend it from the dashboard.
3. Processed but the state didn't move: an older event can't overwrite a newer one (U-04-T15) —
   compare the events' `created` times. Resend the subscription's latest
   `customer.subscription.updated` event; the entitlement cache is bumped on every event.

### 4. Dunning reminders not sent / read-only too early or late

- The beat job `numo9.billing.run_dunning` runs every 15 minutes (job dashboard). Not running →
  check `beat` and the worker.
- Each step is recorded once (`billing.DunningReminder`); emails are in the email log
  (`kind` `dunning.day0` … `dunning.day7`). An email that failed to send is retried by the email
  task; see the notifications runbook in [Notifications and email](../architecture/notifications.md).
- Read-only is exact at `grace_until` even if the job is late (the entitlement engine reads the
  grace end). To give an organisation more time, Numo9 staff extend `grace_until` on its
  subscription (Django admin, audited) — never edit the status by hand.

### 5. Checkout or the billing page answers 503 "Billing isn't available"

`STRIPE_SECRET_KEY` is empty or wrong (also look for Stripe API errors in the logs), or Stripe is
down (status.stripe.com). Fix the key (secrets runbook) or wait; nothing is lost — no session was
created.

### 6. Refunds, disputes, invoices voided at Stripe

Done in the Stripe dashboard only. The `invoice.*` events update the Numo9 invoice mirror; a
dispute doesn't change access. A refund doesn't cancel the subscription — cancel it from the
organisation's billing page (or the dashboard: the `customer.subscription.deleted` event makes it
*cancelled*).

### 7. A subscription was deleted in the Stripe dashboard by mistake

The organisation is now *cancelled* (read and export only). Stripe can't undo a deletion: the
owner subscribes again from the billing page (Checkout), which links the new subscription to the
same customer and organisation. Data is never deleted by billing.

### 8. Downgrade didn't happen at the period end

The beat job `numo9.billing.apply_changes` moves scheduled downgrades in the period's last hour.
Check the job dashboard; a `billing.ScheduledChange` with `applied_at` empty past its
`effective_at` → run the job again from the console (idempotent). If the renewal already went
out at the old price, refund the difference in the dashboard and apply the change now.

## Tax-payment provider incidents (P-06)

Design: [Tax-payment providers](../payments/tax-payment-providers.md),
[ADR-0017](../adr/0017-tax-payment-route.md). Tools: the Django admin (Provider accounts, Sandbox
payments), the job dashboard (`numo9.taxproviders.poll`), the provider call log
(`ProviderCall`: operation, outcome, error code, latency — requests are redacted, responses
encrypted) and Settings ▸ Tax payment route → **Test connection** in the organisation.

**The assisted route is always the fallback**: a person can pay on CRA My Payment or Revenu
Québec and record the payment in Numo9; nothing in an outage blocks that.

### 1. Provider down or timing out

- **See:** Test connection says "isn't responding"; `ProviderCall` rows with outcome `timeout` /
  `error` and codes `taxproviders.timeout`, `taxproviders.http.server`,
  `taxproviders.http.unreachable`; the poller's `errors` count rises.
- **Do:** check the provider's status page; nothing to replay — initiates are idempotent and the
  poller asks again on its own (5 min, then hourly after 24 h). Payments whose initiate timed out
  are resolved by status polls with the **same** key, never by a new initiate. If a due date is
  at risk, tell the organisations to use the assisted route (pay on the agency's site, record it).

### 2. Webhooks refused (403)

- **See:** the provider reports failed deliveries; responses `taxproviders.webhook.signature`.
- **Do:** the webhook secret doesn't match — update the `ProviderAccount` webhook secret (admin)
  or `NUMO9_TAXPAY_WEBHOOK_SECRET_<KEY>`; check the server clock (5-minute window). Ask the
  provider to resend: replays are deduplicated by event id, nothing is applied twice. Payments
  still move on through the poller meanwhile.

### 3. A payment stuck in "needs review"

- **See:** a tracked payment with status `needs_review` — the provider sent a status word Numo9
  doesn't know.
- **Do:** read the raw status in the payment's latest `ProviderCall`; ask the provider what it
  means; add the word to `data/status_map.json` (release) — the next poll applies it. Never edit
  a status in the database by hand.

### 4. Payment pending for days

- **See:** `submitted` for more than 3 business days.
- **Do:** compare with the provider's dashboard by reference. If the provider confirms, the next
  poll / webhook applies it; if it lost the payment, cancel it with the provider (when allowed)
  and let the organisation pay by the assisted route — the cancelled payment posted nothing.

### 5. Bank-file route problems

- **"Payee details aren't confirmed"** (`taxproviders.bank_file.payee_unconfirmed`): the CRA / RQ
  payee details per bank are client input — get them from the bank, update
  `data/payees.json` with `client_confirmed: true` (release).
- **File rejected by the bank:** the person records the rejection (failed); check the EFT
  originator (N-06 runbook) and the file with `manage.py validate_cpa005`.

### 6. Rotate provider credentials

Edit the `ProviderAccount` in the Django admin (values are encrypted; the audit log shows that it
changed, never the value), then **Test connection** from an organisation using the provider.
