# Operations runbook

Incidents the on-call engineer handles, by area: what you see, what to check, what to do. Keep
each section short and executable. Secrets (keys, rotation) are in the
[secrets runbook](../security/secrets-runbook.md). Outgoing webhooks of the public API waiting
too long: [webhook backlog runbook](webhook-backlog.md). Every monitoring alert links to its
entry in the [alert runbook](alerts.md) (RB-01 … RB-26, S-04); backups, restores, key rotation and
scale degradation: [backup and restore runbook](backup-runbook.md) (S-05).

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
## Stripe webhook failures — online payments (P-01-T20)

Design: [ADR-0020](../adr/0020-stripe-connect-topology.md). Organisations' and practices' Stripe
accounts send their events to a **separate Connect endpoint** `https://<host>/webhooks/stripe/connect/`
with its own signing secret `STRIPE_CONNECT_WEBHOOK_SECRET` (subscription billing keeps
`/webhooks/stripe/`, above). Tools: Stripe dashboard (Developers → Webhooks → the *Connect*
endpoint / Events), the Grafana dashboard *Numo9 — Online payments*
(`infra/monitoring/grafana/dashboards/payments.json`, metrics at `/metrics/payments`), Sentry
(tags `payments.event_type`, `payments.account`, `payments.gateway`), and on the server
`docker compose exec backend python manage.py …`:

- `connect_events` — unprocessed events with attempts and the last error; `--retry` queues them
  again; `--event evt_…` processes one now. Always idempotent: an event id is stored once and its
  handler runs once (`payments.ConnectEvent`).
- `reconcile_stripe_clearing [--org <uuid>] [--check]` — Stripe Clearing vs the Stripe balance
  per organisation.
- `rotate_payment_keys` — a Standard account's own key (from stdin, verified with Stripe).

### 1. The Connect endpoint fails at Stripe (4xx / 5xx)

- **See:** Stripe → Webhooks → Connect endpoint: failed deliveries; logs
  `payments.webhook.refused` with a reason; Grafana: `payments_webhook_lag_seconds{stage="delivery"}`
  climbing, no new events.
- **`not_configured` / `bad_signature`:** `STRIPE_CONNECT_WEBHOOK_SECRET` is empty or isn't this
  endpoint's secret (rolled, or the platform endpoint's secret pasted by mistake — they differ).
  Set it (`secrets.sh set <env> STRIPE_CONNECT_WEBHOOK_SECRET`), deploy (system check
  `payments.E002` refuses a value that isn't `whsec_…`), then resend the failed events from the
  dashboard — duplicates answer `duplicate` and run nothing.
- **`bad_signature` on old requests only:** signatures older than 5 minutes are refused on purpose
  (replay protection). Resend from the dashboard; never widen the tolerance.
- **5xx / timeouts:** the app or the database is down — fix that first. Stripe retries for 3 days;
  deliveries resume by themselves.

### 2. Events stored but not processed

- **See:** `connect_events` lists rows; Grafana `stripe_events_unprocessed` > 0 or
  `stripe_events_failed_total` rising; Sentry errors tagged with the event type.
- **Worker:** the `high` Celery queue isn't consuming → check the worker, restart, then
  `connect_events --retry`.
- **`unknown` (processed, nothing changed):** the event's account matches no gateway account — a
  Stripe account not connected through Numo9. Nothing to do unless the organisation says it is
  theirs (then connect it properly; events from before are not replayed).
- **Payout errors** (`payout.paid`): typical causes — the bank lock date covers the arrival date
  (move the lock or post after unlocking; then `connect_events --event evt_…`), the mapping lost
  its clearing or fee account (Settings ▸ Online payments ▸ Accounts). A payout without a payouts
  bank account isn't an error: it waits (`StripePayout.problem = payout_account_missing`) and posts
  when the owner chooses the account.
- Never mark an event processed by hand; fix the cause and retry.

### 3. An organisation says its status is wrong

1. `Refresh status` in Settings ▸ Online payments (or wait for the 5-minute background check
   `numo9.payments.ping_gateways`) reads Stripe directly.
2. Still wrong: Stripe → Connect → the account → its requirements. Numo9 shows them in plain
   language; an unknown requirement code shows as "Other information Stripe asked for (code)" —
   add a sentence for it in `numo9/payments/presentation.py`.
3. Restricted but nobody was told: the email goes once per restriction to owners and admins
   (`payments.gateway_restricted`, mandatory); check the email log.

### 4. "Stripe unreachable" on the status card

- The background check couldn't reach Stripe (status.stripe.com?). The card keeps Numo9's figures
  with "since hh:mm" and an incident reference `INC-XXXX` (quote it in support tickets). Nothing
  is lost: webhooks queue at Stripe and arrive when it recovers. The mark clears at the first
  successful check.

### 5. Stripe Clearing doesn't reconcile

- `reconcile_stripe_clearing --org <uuid>`: difference = clearing − (Stripe balance + fees not yet
  booked). Common causes: a payout waiting for its bank account (listed), a payment recorded by
  hand into Stripe Clearing, a payout event not processed (section 2). Fix the cause; never post a
  balancing journal without finding it.

## Provider outage on a tax due date (G-09)

Guide for people: [Pay your taxes from Numo9](../user-guide/pay-your-taxes.md). Design:
[accounting rules](../specs/tax-payments-accounting-rules.md), [ADR-0017](../adr/0017-tax-payment-route.md).
Use with "Tax-payment provider incidents" above.

1. **Confirm the outage.** Settings ▸ Tax payment route → **Test connection** in an affected
   organisation; `ProviderCall` rows with `timeout` / `error`; the provider's status page. Note
   the time it started.
2. **Know what is at risk.** Obligations due today or tomorrow with a balance owing and payments
   still `initiated` / `submitted` / `scheduled`:

       python manage.py shell -c "from numo9.taxpayments.models import TaxObligation as O; import datetime as d; print(O._base_manager.filter(due_date__lte=d.date.today()+d.timedelta(days=1), balance__gt=0).values_list('organisation__name','label','balance','due_date'))"

   Scheduled payments due today stay `initiated` with a send error when the provider refuses
   them (the hourly job logs it); nothing is charged.
3. **Tell the organisations to use the assisted route** before the agency's cut-off: the review's
   *Pay on CRA My Payment / Revenu Québec* panel (copy buttons, deep link), then **I've paid —
   record it**. It posts the same journal. The status page / in-app banner says: "The payment
   provider isn't responding. Nothing was charged. Pay on the CRA or Revenu Québec site and record
   it in Tax payments."
4. **Avoid paying twice.** A payment that timed out after it was sent may still go through:
   do **not** cancel or re-initiate it by hand; the poller resolves it with the same idempotency
   key. If the person also paid on the agency's site, record it only after cancelling the
   in-flight payment (record refuses while one is in flight) — and if both went through, the
   later confirmation is a real overpayment: the agency applies it as a credit; record nothing
   twice in Numo9 (the 7-day duplicate check warns).
5. **After the outage.** The poller confirms or fails the pending payments on its own (5 min, then
   hourly); failed ones notify the people and suggest the assisted route. Check that no payment is
   left `submitted` for more than 3 business days (section 4 above).
6. **Penalties.** The CRA treats a payment as on time when the agency receives it by the due date;
   a provider outage is not a defence. Late-remittance penalties and interest are the
   organisation's decision to dispute with the agency — Numo9 gives no tax advice; give them the
   provider call log times if they ask the provider for a letter.

## DNS, certificates, mail authentication and SEO (Q-04)

See the [DNS & SEO runbook](dns-seo-runbook.md): go-live checklist, DMARC to `p=reject`, HSTS
preload, routine checks, changes (new subdomain, email provider, DKIM rotation, new page),
troubleshooting (staging in search results, noindex in production, certificates, mail in spam,
analytics goals) and rollback.
