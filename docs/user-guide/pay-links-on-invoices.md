# Pay links on invoices, PDFs and statements

When online payments are on ([Accept online payments](accept-online-payments.md)), Numo9 puts a
**Pay now** link on everything your customer already receives from you: the invoice email, the
reminders, the statement email and the invoice PDF (with a QR code). You don't create or paste
anything. This page explains where the link appears, how revisions affect it, how to turn it off
and how a statement link pays several invoices at once. The pay page itself is described in
[Get paid online](get-paid-online.md).

## 1. One link per invoice, created on approval

When you approve an invoice, and your Stripe account is active, Numo9 gives the invoice its
**pay link**. The same link is used everywhere:

| Where | What the customer sees |
|---|---|
| Invoice email | A **Pay online** block under the amount due with the button **Pay $1,130.00 CAD now**, plus the link in the plain-text part |
| Reminders (before due, due, overdue, final) | The same block with the amount still owing |
| Invoice PDF | A **Pay online** box under the totals, above the payment advice: a QR code, the link and the amount due |
| Statement email | A **Pay online** block that pays the open invoices, oldest due first (section 4) |

French-speaking customers get the French wording (**Payer en ligne**, **Payer 1 130,00 $ CAD
maintenant**), like the rest of the email.

The block and the PDF box are left out when the invoice is a draft, void or paid in full, when
online payments are not active (Stripe not connected or restricted), or when you turned the link
off (section 3). If you connect Stripe later, older open invoices get their link the next time
they are emailed or their PDF is printed.

## 2. Revisions keep the same link

A pay link belongs to the invoice, not to one version of it. If you
[revise the invoice](revising-invoices.md) (101 becomes 101-1), nothing changes on your side:

- the new PDF and the next emails carry the **same** link and QR code;
- the old PDF of 101 keeps its QR code. Its box says "This version was replaced. The link and code
  always pay the current version of the invoice." and shows no amount;
- whoever scans or opens the link lands on the pay page of **101-1** with the note "This invoice
  was updated to 101-1 on <date>", and pays its current balance.

## 3. Turn the link on or off

The link is on by default. You can change it at three levels; the most specific wins.

1. **Organisation**: **Settings ▸ Payments**, **Pay link** section, switch **Include a pay link on
   invoices, reminders and statements**. Needs the permission to manage online payments.
2. **Contact**: open the contact, **Statements** tab, **Pay link on this contact's invoices and
   statements**: *Use the organisation default*, *Always include* or *Never include*. Needs the
   permission to manage contacts.
3. **Invoice**: open the invoice, **Online payments** section, switch **Include the pay link on this
   invoice's emails and PDF**. The line under it says where the current choice comes from ("From the
   contact: included."); **Use the contact's setting** removes the invoice's own choice. Needs the
   permission to send invoices.

Every change is recorded in the audit log.

## 4. Statement links: several invoices, oldest due first

A statement email gets its own link (`/pay/statement/…`) when the customer owes something in your
Stripe settlement currency (CAD). The pay page lists the open invoices **oldest due first** with
their total. The customer can pay the total or a smaller amount: Numo9 records **one** payment and
allocates it oldest due first. With invoices due Jul 1 ($565.00), Jul 15 ($1,130.00) and Aug 14
($226.00), a payment of $1,500.00 pays the first in full, $935.00 of the second and nothing of the
third. The receipt lists the invoices paid and what is still owed.

If one of the invoices changes or is paid while the customer is on the page, nothing is charged:
the page shows the new amounts and the customer confirms again. The contact's setting (section 3)
also turns the statement link on or off.

## 5. The link on the invoice page

The **Online payments** section of the invoice shows **Pay link on emails and PDF** with:

- its status: *Active*, *Not included*, *Online payments off*, *Not approved*, *Paid* or *Revoked*;
- the link with **Copy link** ("Link copied." is announced), for a text message or a chat;
- a preview of the QR code printed on the PDF, and how many times the link was opened.

If you **Revoke** the link (in the links list below), every email and PDF already sent stops
working. The next email or PDF does not bring it back by itself: select **Issue a new link** first.

## 6. Security

- Only a fingerprint of each link is stored. The link itself is rebuilt from the server's secret key
  when an email or PDF is produced, so nobody with database access can read a usable link.
- Links work without sign-in, show only what is on the invoice (or, for statements, the open
  invoices' numbers, due dates and balances) and are rate-limited.
- Card and bank details never reach Numo9: Stripe collects them.
