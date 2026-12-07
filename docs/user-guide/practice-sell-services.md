# Sell your services through the portal (accountant guide)

Your clients can buy the services in your catalogue themselves, in their Numo9 portal, and pay by
card or pre-authorized debit. When a payment clears, Numo9 records everything on both sides — no
re-keying:

| Where | What is recorded |
|---|---|
| Your books (the practice's billing organisation) | An invoice to the client, paid, with the right sales tax; the online payment in **Stripe Clearing** |
| The client's books | A bill from your practice, paid, with the tax as input tax credits (when they have Accounting) |
| Your practice | An engagement for the service — engaged, or waiting for the client's signature on your engagement letter |

The client gets a receipt; you see the sale in **Practice › Service sales**.

## Before you start

1. **Choose your billing organisation** and register it for GST/HST (and QST if you sell to Quebec
   clients) — see [Set up your services](practice-services.md). Without a billing organisation the
   shop refuses checkout ("hasn't finished setting up its billing").
2. **Connect your practice's Stripe account** in **Practice › Settings › Payments** and finish
   Stripe's verification. Until the account can take payments, your clients see your services with
   **"Contact your accountant to buy"** instead of Buy — nothing is hidden or redirected.
3. **Turn on "Clients can buy it in the portal"** on each service you want to sell, with a price in
   force today. Internal (not portal-visible), archived and unpriced services are never offered.
4. Optional: **write your engagement letter template** (see [Engagements](practice-engagements.md)).
   When you have one,
   every portal purchase sends it to the client to sign; without one, the purchase itself is the
   acceptance.

## What your client sees

**Portal › Services** lists, per practice serving them, the services on the same card you preview
in the catalogue ("Client sees"): name, description, price with its billing period and "+ tax".
**Buy** opens the service: what's included (your deliverables checklist), the **quote for their
province** and the total, then **Buy — $total**.

Tax is worked out by place of supply (G-02), from **your** registrations and **their** province:

| Client in | Your practice registered for | Charged on $1,850.00 |
|---|---|---|
| Ontario | GST/HST | HST 13 % $240.50 — total $2,090.50 |
| Quebec | GST/HST and QST | GST 5 % $92.50 + QST 9.975 % $184.54 — total $2,127.04 |
| Quebec | GST/HST only | GST 5 % $92.50 — total $1,942.50 |
| Anywhere | not GST/HST-registered | no tax — total $1,850.00 |

The price is **fixed when checkout starts**. If you change a price while a client has the page
open, Numo9 shows them the new total and asks them to confirm — the price never changes under
their feet. A purchase already paid keeps the price paid.

Payment happens on **Stripe Checkout**, on your account (you are the merchant of record; Stripe's
fees are yours). Back in Numo9 the client sees:

- **Payment received** — amount, receipt by email, the bill recorded in their books, the
  engagement number;
- **Payment pending** — a pre-authorized debit takes 3–5 business days; nothing is recorded until
  it clears;
- **Payment didn't go through** or **Checkout expired** — nothing was charged and nothing was
  recorded; they are also told by email and in the app.

## What is recorded, step by step

When Stripe confirms the payment (`checkout.session.completed`, or
`checkout.session.async_payment_succeeded` for a debit), Numo9 fulfils the purchase **once** — a
re-sent or replayed event changes nothing:

1. **Your invoice** in the billing organisation: customer = the client (found by name or created),
   one line with the service, the price and the tax code charged, on your first revenue account;
   approved and posted.
2. **Your payment**: the online payment and a customer payment of the full amount into your
   **Stripe Clearing** account (Dr Stripe Clearing / Cr Accounts receivable). Stripe's payouts later
   clear it to your bank.
3. **The client's bill** (their setting **Record a bill for services bought in the portal**, on by
   default): supplier = your practice, supplier invoice number = your invoice number, the service on
   **Accounting and bookkeeping fees**, the matching purchase tax code (so the ITCs equal the tax
   paid), posted and **paid** from the account they chose for portal purchases, or their Stripe
   Clearing account. A client without the Accounting product gets no bill — the shop tells them.
4. **The engagement**: one engagement for the service at the price paid. Without an engagement
   letter it is **engaged** right away ("Bought and paid in the portal: the purchase is the
   acceptance"); with your letter it **waits for the owner's signature**. The engagement already
   points to the invoice, so it is never billed a second time.

## Practice › Service sales

One row per purchase: date, client, service, total, status (waiting for payment, payment pending,
paid, payment failed, checkout expired), your invoice, the engagement and the client's bill —
links only to what you may open (the client's bill only when you are assigned to that client).
Filter by status. The list reads Numo9's records; it never calls Stripe.

## Refunds and disputes

Refunds and disputes of portal purchases follow the online-payments refund and dispute flow
(P-05): a refund reverses the payment posting in your books; a disputed charge is tracked with
its response deadline.

## Questions

**Can a client buy a service I archive while their debit is clearing?** The purchase completes at
the price paid; archiving only stops new purchases.

**What if Stripe is down when the client clicks Buy?** Nothing is created; they are told Stripe
isn't responding and can try again.

**Does the shop work for clients without a Numo9 subscription with Accounting?** Yes — they buy and
pay; only the bill in their books is skipped.
