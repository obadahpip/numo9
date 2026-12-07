# Stripe webhook replay

Numo9 has two Stripe webhook endpoints: subscription billing (`/webhooks/stripe/`, secret
`STRIPE_WEBHOOK_SECRET`) and online payments through Connect (`/webhooks/stripe/connect/`, secret
`STRIPE_CONNECT_WEBHOOK_SECRET`). Every event is stored once by its id and processed once, so
**replaying is always safe**. Detailed incident sections:
[billing](../operations/runbook.md#stripe-billing-incidents-u-04-t17) and
[online payments](../operations/runbook.md#stripe-webhook-failures-online-payments-p-01-t20).

## Events failed at Stripe (never reached Numo9) { #resend }

1. Fix the cause first (signing secret mismatch → set the right secret and deploy; app down →
   restore service).
2. Stripe dashboard → Developers → Events, filter *failed* deliveries for the endpoint and the
   period → **Resend** each, or let Stripe's own retries (up to 3 days) deliver them.
3. Duplicates answer `duplicate` and run nothing.

## Events stored but not processed { #retry }

On the server (`docker compose exec backend python manage.py …`):

| Endpoint | List | Retry all | One event now |
|---|---|---|---|
| Billing | `billing_events` | `billing_events --retry` | `billing_events --event evt_…` |
| Connect | `connect_events` | `connect_events --retry` | `connect_events --event evt_…` |

Read the stored error before retrying; never mark an event processed by hand.

## After a replay { #verify }

Check the organisations concerned: subscription status (Console › Organisations), payments
posted, and for Connect `reconcile_stripe_clearing --check`.
