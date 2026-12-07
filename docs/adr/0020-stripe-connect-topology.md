# ADR-0020: Organisations and practices accept their own customers' payments through Stripe Connect Express accounts with direct charges; Standard accounts by OAuth as the alternative; no application fee by default

| | |
|---|---|
| **Status** | proposed — becomes accepted when the P-01 pull request is merged |
| **Date** | 2026-12-06 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR); Profitex (product owner) confirms the application-fee default and the Stripe platform account (phase plan §1.5) |
| **Deliverable / task** | P-01-T01 (the phase plan calls it "ADR-005"; repository numbering is sequential and ADR-0005 is already the partitioning decision, so it is ADR-0017). Builds on U-04 (platform Stripe account for Numo9 subscriptions) and [ADR-0007](0007-bank-accounts-never-depend-on-a-feed.md) (bank and clearing accounts). |

## Context and problem statement

Until Phase 4 Numo9 talks to Stripe only as a **merchant**: the platform account bills
organisations for their Numo9 subscription (U-04). Phase 4 lets an **organisation** collect its own
customers' invoices online (P-02, D-08), PAD mandates and recurring charges (P-04), refunds and
disputes (P-05), and lets a **practice** sell its services to its client organisations (P-03).
The money in those flows belongs to the organisation (or practice), not to Numo9: it is the
merchant of record (phase plan §1.4 assumption 1, P-01 business rules). We must choose how a
tenant's Stripe account is connected to Numo9, who creates the charges, who pays Stripe's fees,
whether Numo9 takes a cut, and how the shape of those choices is hidden from the rest of the code.

## Decision drivers

1. **The organisation is the merchant of record** — the charge, the fee, refunds and disputes
   belong to its Stripe balance; its customers see its name on the statement; Numo9 never holds
   their money (no money-transmitter exposure, PCI SAQ-A only: card data stays in Stripe
   Elements / Checkout).
2. **Onboarding inside Numo9** — a small business must connect in minutes without leaving the
   app and without managing API keys (gap 5: the status is always visible and explained).
3. **One platform account** — the U-04 platform account (and its webhook) keeps doing
   subscriptions; Connect is enabled on the same account so there is one Stripe relationship for
   Profitex to operate.
4. **Exactly-once accounting** — every charge, payout, fee and refund posts once, from local
   records, and the Stripe clearing account reconciles to the Stripe balance after each payout.
5. **Replaceable** — the topology (or the provider) can change without touching invoices, the pay
   page or the ledger code.
6. **Cost owned by the client** — Stripe fees are the organisation's; Numo9 adds nothing unless
   the Platform Owner decides to (phase plan §1.4 assumption 2, open question).

## Considered options

1. **Connect Express accounts + direct charges** (Stripe-hosted identity verification, embedded
   onboarding components, the connected account is the merchant, fees debited from its balance).
2. **Connect Standard accounts connected by OAuth** (the organisation owns a full Stripe
   dashboard; Numo9 acts on its account with the platform key and the `Stripe-Account` header;
   or, historically, with the organisation's own API keys).
3. **Connect Custom accounts + destination charges** (Numo9 owns the whole experience and the
   account; charges are created on the platform and transferred).
4. **No Connect: each organisation pastes its own secret key** into Numo9.

## Decision outcome

**Chosen option:** 1 — **Express accounts with direct charges** as the default, with
**option 2 (Standard by OAuth) supported behind the same interface** for organisations that already
run their own Stripe account. Application fee **0 by default**, a platform setting.

- The connected account is created by Numo9 (`type=express`, `country=CA`, capabilities
  `card_payments`, `transfers`, `acss_debit_payments`; `business_profile` pre-filled from the
  organisation) and onboarded with the **embedded onboarding component** (an *Account Session*);
  a hosted *Account Link* is the fallback when the component cannot load.
- Every charge is a **direct charge on the connected account** (`Stripe-Account: acct_…` on
  PaymentIntents, Checkout sessions, SetupIntents, Refunds). Stripe's processing fee is debited
  from the connected account's balance — the organisation pays it and Numo9 books it as an
  expense (P-01-T09).
- `application_fee_amount` is sent only when the platform setting
  `NUMO9_CONNECT_APPLICATION_FEE_BPS` is above 0 (default **0**). Practices are free on Numo9
  and keep 100 % of their service sales (P-03) unless the Platform Owner changes the setting.
- Code never calls Stripe Connect directly: it goes through `numo9.payments.gateway`
  (`OrgPaymentGateway` protocol, `StripeConnectGateway` implementation, a fake in tests), keyed by
  one `PaymentGatewayAccount` per owner (organisation **or** practice; one active per owner,
  enforced by the database).
- **Webhooks**: a separate Connect endpoint `/webhooks/stripe/connect/` with its own signing
  secret (`STRIPE_CONNECT_WEBHOOK_SECRET`) receives the connected accounts' events; events are
  stored once by event id and processed by Celery (same pattern as U-04's `/webhooks/stripe/`,
  separate table and handler registry so a connected account's `checkout.session.completed`
  never reaches the subscription handlers).
- **Modes**: test and live keys are separate settings; live keys are refused outside
  production (`NUMO9_ENVIRONMENT=production`). A gateway account remembers the mode it was
  created in; a test account is never used with live keys and vice versa.
- **Standard (OAuth) alternative**: the OAuth `code` is exchanged with the platform key for the
  account id; Numo9 then uses the same `Stripe-Account` header. Should an organisation's own key
  ever be needed (legacy Standard set-ups), it is stored only in the encrypted field of its
  gateway account (S-03 field encryption, rotation command), never logged, never returned by the
  API.
- **Accounting**: on connect Numo9 creates (once) a *Stripe Clearing* bank account of type
  Clearing (F-01) and maps the template's *Payment processing fees* expense (C-01 row 6040).
  Payments post Dr Stripe Clearing / Cr AR (P-02); a payout posts Dr bank / Dr fees /
  Cr Stripe Clearing from its balance transactions (P-01-T09), so the clearing account returns to
  the Stripe balance after each payout (P-01-T11).

### Consequences

- Good: the organisation is unambiguously the merchant of record; fees, refunds and disputes
  are on its balance and in its books; Numo9 stays in PCI SAQ-A scope and never touches funds.
- Good: onboarding is embedded and Stripe performs KYC; Numo9 only translates Stripe's
  requirement codes into plain language (P-01-T07, T14).
- Good: one interface hides the topology — moving an organisation from Express to Standard (or
  adding a second provider) changes the gateway, not P-02…P-05.
- Bad: Express accounts have a limited Stripe dashboard (payout schedule, disputes evidence are
  handled through Numo9 and the Express dashboard login link). Mitigation: P-05 builds the
  dispute evidence flow; the status panel links to the Express dashboard.
- Bad: direct charges mean the platform cannot see customer objects across organisations (by
  design) and every API call needs the account header. Mitigation: the gateway adds the header in
  one place; tests assert it.
- Bad: Stripe can restrict an account later (requirements due). Mitigation: `account.updated`
  handling, a banner and an email to the organisation's admins (P-01-T07), and the pay page shows
  "online payment unavailable" instead of failing silently.

### Confirmation

- `tests/test_payments_gateway.py` asserts the SDK requests (account type, capabilities, the
  `Stripe-Account` header on direct charges, no `application_fee_amount` at 0 bps) against mocked
  Stripe HTTP; `tests/test_payments_models.py` asserts one active gateway per owner in the database.
- `tests/test_payments_secrets.py` asserts live keys are refused outside production and per-org
  keys are encrypted and never logged.
- Code review: no module outside `numo9.payments.gateway` imports `stripe` for Connect calls.

## Pros and cons of the options

### Option 1 — Express + direct charges

- Good, because the organisation is the merchant and pays its own fees (drivers 1, 6).
- Good, because Stripe hosts KYC and offers embedded onboarding (driver 2).
- Neutral, because the Express dashboard is lighter than a full Stripe dashboard.

### Option 2 — Standard by OAuth

- Good, because organisations that already have Stripe keep their account, history and
  dashboard.
- Bad, because onboarding leaves Numo9 (OAuth redirect) and the organisation can change settings
  Numo9 relies on (payout schedule, webhooks). Kept as the alternative, not the default.

### Option 3 — Custom + destination charges

- Good, because the experience is fully white-labelled.
- Bad, because Numo9 (the platform) becomes the merchant of record for destination charges,
  carries the fees, refunds and dispute liability, and takes on KYC UI and compliance — against
  drivers 1 and 6.

### Option 4 — Organisations paste secret keys

- Good, because it needs no Connect application.
- Bad, because Numo9 would store high-privilege secrets for every tenant (breach impact), cannot
  onboard anyone who has no Stripe account yet, and keys get rotated or revoked outside Numo9
  (silent failures — the gap-5 problem).

## More information

- Phase plan P-01 card (Phase 4 §6.2), §1.4 assumptions 1 and 2, §4 tools (no dj-stripe: thin
  own models + the SDK, like U-04).
- Follow-ups: P-02 (invoice payment, PaymentIntents), P-03 (practice Checkout on the practice's
  account), P-04 (ACSS Debit mandates), P-05 (refunds, disputes).
- Revisit when Profitex decides on an application fee, or if Stripe changes Express pricing for
  Canadian accounts.
