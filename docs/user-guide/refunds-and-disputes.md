# Refunds and disputes of online payments

Payments your customers make online (card, Apple Pay / Google Pay, pre-authorized debit — see
[Accept online payments](accept-online-payments.md)) can be refunded from Numo9, and card disputes
(chargebacks) are tracked and answered here. Every refund and every dispute outcome is posted in
your books; you never re-key what Stripe did.

**Sales ▸ Refunds & disputes** lists the disputes that need a response first — with the date
Stripe needs your evidence by and a countdown (red under 3 days, amber under 7) — then every
dispute and every refund, with the journal each one posted.

## Who can do what

| Action | Permission |
|---|---|
| See refunds, disputes and the refund dialog | `sales.invoices.view` |
| Refund an online payment | `payments.refund` — and, when your organisation set approval limits for **Online refunds** (Settings ▸ Users & roles ▸ Approval limits), an amount within your limit |
| Add evidence and submit it to Stripe | `payments.disputes.manage` |

Owners, admins and accountant delegates have both permissions; the Sales role can refund within
its limit once limits are set. Without any online-refund limit in the organisation, the permission
alone decides.

## Refund a payment

On the invoice, **Online payments** lists each payment; **Refund** opens the dialog:

1. **Amount** — the whole payment or part of it; the maximum ("Up to …") is what was paid less
   what was already refunded — refunds made in the Stripe dashboard included — and less what a
   lost dispute took back.
2. **Reason** (requested by the customer, duplicate, fraudulent, other) and an optional note.
3. **Posting preview** — before anything happens: the date, **Dr Accounts receivable** (the
   customer) / **Cr Stripe Clearing**, and what the invoice will owe afterwards.
4. **Refund $…** — Stripe refunds the payment and Numo9 posts the preview. Clicking twice
   refunds once.

What the posting means: the refund reverses the payment exactly. The amount comes back off the
invoice (it **owes it again** — issue a credit note if the customer owes nothing), so your
receivables stay right; money the payment had left as the customer's credit is refunded from that
credit first.

**Refused, with the reason:** a pre-authorized debit still processing (wait until it clears, or
fails), more than what's left, a payment under dispute, missing permission, or above your approval
limit — the message names who can approve it.

**Locked periods.** A refund is dated today. When the payment's own period is locked (Settings ▸
Lock dates) the journal carries a reference to the payment ("Refund of Stripe pi_… paid
2026-11-12 — that period is locked"); when today itself is on or before the lock date, the refund
posts on the first open day after it. Locked periods are never changed.

**Refunds made in the Stripe dashboard** appear in Numo9 once (made in: Stripe dashboard) and are
posted the same way. A refund Stripe later fails (the card was closed) is reversed and the invoice
is paid again.

## Responding to a dispute (runbook)

A customer's bank can dispute a card payment. Stripe takes the money (and holds it) until the
dispute closes; you have until the **response deadline** to send evidence.

1. **You are told.** Within 15 minutes of Stripe opening the dispute, the owners and admins get a
   notification and an email "Dispute needs a response by …", and the dashboard tile **Disputes
   needing a response** shows it. Nothing is posted yet.
2. **Open the dispute** (Respond). Check the reason Stripe gives (fraudulent, product not received,
   duplicate…) and the deadline.
3. **Review the evidence checklist.** Numo9 builds it from your records:
   - the invoice PDF as it stands (current revision),
   - the revision history (each revision, its date, total and reason),
   - the receipt sent to the customer,
   - the emails sent about the invoice,
   - for a service bought in the client portal, the signed engagement letter.
4. **Add what's missing** — delivery confirmations, signed work orders, screenshots (PDF, PNG,
   JPG, 5 MB each) — and write a short note: what was sold, when it was delivered, how the customer
   accepted it.
5. **Submit evidence to Stripe.** It is sent once; Stripe doesn't accept a second submission. The
   dispute moves to *Under review*. Card networks take from a few weeks to a few months.
6. **The outcome is posted for you:**
   - **Lost** — the payment is reversed (Dr Accounts receivable / Cr Stripe Clearing, the invoice
     owes it again) and Stripe's dispute fee is booked to *Payment processing fees* (Cr Stripe
     Clearing); you are told.
   - **Won** — the payment stands. If a loss had already been posted, it is reinstated.

Tips: answer early — late evidence counts as no evidence. Don't refund a disputed payment (Numo9
refuses it): the card network already holds the money. If you agree with the customer, accept the
dispute in Stripe; the loss posts when Stripe closes it.

## Reconciling Stripe Clearing

Refunds and lost disputes take money out of **Stripe Clearing**, payouts move what is left to your
bank (P-01). The Stripe balance reconciliation shows any difference between Stripe Clearing and the
balance Stripe reports — a dispute still open (money held) is the usual reason.
