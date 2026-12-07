# Get paid online

Once Stripe is connected ([Accept online payments](accept-online-payments.md)), any approved
invoice can be paid online. You send the customer a **pay link**, they pay by card, Apple Pay /
Google Pay or pre-authorized debit (PAD), and Numo9 records the payment against the invoice for
you. You don't type anything in and you don't match anything by hand. This page covers what you
do, what your customer sees and what lands in your books. Online payments are part of the
**Accounting** product.

!!! note "Pay links are added for you"
    Approved invoices already carry a pay link in their emails, reminders and PDF (with a QR
    code), and statements carry one that pays the open invoices oldest due first: see
    [Pay links on invoices, PDFs and statements](pay-links-on-invoices.md). Create a separate
    link here when you need an expiry or partial payments.

## 1. Create a pay link

1. Open the invoice (**Sales ▸ Invoices**, then pick the invoice). It must be approved. A draft is
   never payable.
2. In the **Online payments** section, select **Create pay link**. You can choose:
   - **Expires on (optional)**: leave it empty if the link should keep working until the invoice is paid.
   - **Allow partial payments**: the customer can pay less than the full balance, for example
     an instalment. If you don't tick it, they pay the whole balance.
3. Select **Copy** and paste the link into your email or message to the customer.

The link is shown **once**. Numo9 keeps only a fingerprint of it, so nobody (support included)
can display it again. If you lose it or sent it to the wrong person, use **Regenerate**: the old
link stops working and you get a new one with the same settings. **Revoke** turns a link off
without replacing it. Creating, revoking and regenerating links needs the permission to send
invoices, and each one is recorded in the audit log.

!!! tip "One link for every version of the invoice"
    A pay link belongs to the invoice, not to one version of it. If you
    [revise the invoice](revising-invoices.md) after sending the link (101 becomes 101-1),
    the same link pays **101-1**, at its new amount. The customer sees a note: "This invoice
    was updated to 101-1 on <date>". You never need to send a new link because of a revision.

## 2. What your customer sees

The pay page (`/pay/…`) works on a phone and on a computer. No account and no sign-in are needed.
It shows:

- your organisation's legal name;
- the invoice as it stands now: number, date, due date, lines, taxes, total, what's already
  paid and the **balance due**;
- Stripe's payment form (card, Apple Pay / Google Pay where the device supports it, and PAD for
  invoices in Canadian dollars, depending on the methods you turned on);
- a single **Pay $amount** button.

Card and bank details go **straight to Stripe**. They never pass through Numo9 and are never
stored by Numo9. The page shows nothing beyond the invoice itself: no address, email or other
invoices.

If you revise the invoice or record another payment **while the customer is on the page**, Numo9
checks again just before the charge. If the amount has changed, the payment is cancelled before
anything is charged and the page reloads with the new balance. A customer can't pay an amount
that is no longer right.

| The page says | Why |
|---|---|
| Paid in full | Nothing is left to pay on the current version. |
| This invoice was cancelled | The invoice was voided. |
| This payment link has expired | The link reached its expiry date or was revoked. Send a new one. |
| Online payment isn't available right now | Your Stripe account can't take payments at the moment (verification needed, disconnected). The invoice is still owed. See the *Online payments* card on the Sales overview. |
| Your bank payment of $… is processing | A PAD payment is on its way (see below). |

After paying, the customer sees **Payment received** with a receipt number and can select
**Download receipt (PDF)**.

## 3. What lands in your books

When Stripe confirms the payment, Numo9 posts it on its own, **once**. Stripe sometimes sends the
same notice several times, and duplicates are ignored.

- A **customer payment** dated the day it was paid, reference `Stripe pi_…`, with the method
  (for example "Visa •••• 4242"). It is posted to **Stripe Clearing**:
  Dr Stripe Clearing / Cr Accounts receivable.
- It is **allocated to the invoice's current version**. Accounts receivable goes down by exactly
  the amount paid, and the invoice becomes *Paid* (or *Partially paid*).
- If the invoice had already been covered some other way, for example a cheque you recorded the
  same day, the part not needed stays as the **customer's credit**. You can apply or refund it as
  usual ([Receiving payments](receiving-payments.md)).
- Later, Stripe's **payout** moves the money from Stripe Clearing to your chequing account and
  books Stripe's fee. See [Where the money goes](accept-online-payments.md#where-the-money-goes-in-your-books).

**Foreign-currency invoices.** A USD invoice is charged in USD. Stripe converts it to Canadian
dollars when it settles. Numo9 posts the payment in USD with the exact CAD Stripe credited, and
books the realised exchange gain or loss with it. Stripe Clearing then holds exactly what Stripe
holds, so the payout clears it to the cent.

## 4. Receipts

Each online payment gets a receipt numbered `R-<year>-<nnnn>` (one series per organisation and
year). The PDF, in the customer's language (English or French), is:

- emailed to the customer's billing contacts from your organisation's sender address;
- attached to the invoice and kept in your **Documents**;
- the same file the customer downloads from the pay page.

## 5. Pre-authorized debit (PAD)

A PAD payment takes a few business days to clear (usually 3 to 5). Until it does:

- the invoice shows **Payment pending** with the amount, and so does the pay page;
- the amount is **not** taken off the balance due, and Accounts receivable doesn't change.

When the debit clears, the payment posts as above. If the bank **returns** it, even after it
looked successful:

- any payment already posted is reversed (the customer owes the amount again);
- you and your organisation's admins get a notice (in the app and by email);
- the customer gets an email in their language with a **new pay link** for what's still due.

A declined card needs none of this. The customer sees the decline on the page right away, and
nothing is posted.

## 6. Following up on an invoice

The invoice's **Online payments** section lists:

- each online payment: date, method, amount, status (*Succeeded*, *Payment pending*, *Failed* with
  Stripe's reason, *Cancelled*), the version it paid and its receipt number;
- what is pending (PAD);
- its pay links: when each was created, its expiry, whether partial payments are allowed, how
  many times it was opened and when it was last opened.

Refunds and disputes are handled in your Stripe dashboard. You are the merchant of record.

## Questions

**Can the customer pay more than the balance?** No. The amount is never above the balance due
on the current version.

**The customer paid twice, in two tabs.** Both tabs use the same payment for the same balance,
so only one charge is made. If a second payment does go through (for example after you revised
the invoice), the extra becomes the customer's credit.

**Does Numo9 take a fee?** No. Only Stripe's fees apply, and they are booked with each payout.

**I disconnected Stripe.** Existing links show "Online payment isn't available right now" and the
invoices stay owed. Reconnect to accept payments again. Links you already sent keep working.
