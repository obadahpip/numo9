# Pay your taxes from Numo9 — accountant and owner guide

**Tax payments** lists every tax amount your organisation owes the Canada Revenue Agency (CRA) or
Revenu Québec — GST/HST, QST, payroll source deductions, corporate tax instalments and balances,
and provincial payroll taxes you turned on — and lets you pay each one from Numo9, schedule it for
its due date, or record a payment you made on the agency's own site. Every payment is posted to
your books once it is confirmed, with a receipt filed in **Documents**. Open it from
**Tax → Tax payments** (`/o/<org>/tax/payments`).

!!! warning "Software, not tax advice"
    Numo9 supplies accounting software; it does not give tax advice and it never files a return
    for you. The amounts come from your own returns, pay runs and corporate tax computation —
    check them, or have your accountant check them, before you pay. The agency's statement of
    account is the official record of what it received.

Tax payments are part of the **Tax** product (features `tax.payments.read` / `.write`); payroll
remittances also need **Payroll**. Without a product the screen says so and names the packages
that include it — nothing is hidden silently. Permissions:

| Permission | Who has it by default | What it allows |
|---|---|---|
| **See tax amounts owing…** (`tax.payments.view`) | owners, admins, accountants, accountant delegates, reviewers | the list, payments, receipts |
| **Pay or record tax payments…** (`tax.payments.initiate`) | owners, admins, accountant delegates | pay, schedule, record, cancel — within your approval limit |
| **Approve tax payments…** (`tax.payments.approve`) | owners, admins | approve a payment over the preparer's limit (never your own) |

## Terms (English / French)

| Term | French | What it is |
|---|---|---|
| GST/HST | TPS/TVH | Goods and services tax / harmonized sales tax (CRA) |
| QST | TVQ | Québec sales tax (Revenu Québec) |
| Payroll source deductions remittance | Versement des retenues à la source | CPP, CPP2, EI and income tax withheld plus the employer's share |
| Corporate tax instalment | Acompte provisionnel d'impôt des sociétés | Payments on account of the coming year's corporate tax |
| Program account | Compte de programme | Your BN plus the program (RT GST/HST, RP payroll, RC corporate) and number, e.g. `123456782 RT 0001` |
| Refund expected | Remboursement prévu | A negative net tax: the agency owes you — nothing to pay |

## Where the amounts come from

| Type | Source | Due date |
|---|---|---|
| GST/HST | the period's return, line 113 C (a negative amount is a refund expected) | the period's payment due date (one month after a monthly or quarterly period, three months after an annual one), moved to the next business day |
| GST/HST instalments (annual filers) | a quarter of last year's net tax (line 109), when it was $3,000 or more | one month after each fiscal quarter |
| QST | the QST return, line 213 | as for GST/HST |
| Payroll remittance | the remittance of your posted pay runs (Payroll ▸ Remittances) | your remitter type's date (15th of the next month for regular remitters; the 25th and the 10th for accelerated ones) |
| Corporate instalments and balance | the confirmed corporate tax computation | the schedule's dates; the balance two or three months after the year end |

The list updates when a return is filed or changed, a pay run is posted or a computation is
confirmed, and every night. What you already paid is never changed by an update.

## The screen

- The **route chip** says how payments are sent — through a payment provider, as a bank
  bill-payment file, or on the agency's site (assisted). Change it in **Settings ▸ Tax payment
  route**. Paying on the agency's site and recording it here is **always** possible.
- Tabs **Owing**, **Scheduled**, **In progress** and **Paid** with their counts; filters by type,
  program account and status; the **total owing** of what is shown.
- Cards are grouped by due date. A grey **Return not marked filed** chip is a reminder, not a
  block. A **refund expected** card has no pay button.
- Tick several cards and choose **Schedule for their due dates** to plan them in one go. With one
  card ticked, press **P** to pay it.

## Pay a tax amount (about a minute)

1. Choose **Pay $1,234.56** on the card. The review opens beside the list.
2. Read **Before you pay**: the program account is valid, the return is filed, the period is
   open, the bank account's balance in your books covers the payment, whether it needs approval,
   and the provider's health. Warnings never stop you; an item marked *Must be fixed* does (for
   example a locked period).
3. Check the review: who is paid, the program account and period, the amount (you can pay part of
   it — the rest stays owing; you can't pay more than the balance), the bank account, and **Pay
   today** or **Schedule for the due date**. **How this payment is sent** explains the route; the
   posting preview shows the journal that will be posted.
4. Choose **Pay $1,234.56 to CRA**. The button disables at once: a double click never pays twice —
   if a payment is already under way, Numo9 shows that one instead. The status line follows the
   payment: *Submitted*, then *Payment confirmed. Confirmation number …*.
5. A payment of **$10,000 or more** asks for the 6-digit code from your authenticator app.
   A payment **over your approval limit** waits for an approver; nothing is sent until someone
   else approves it.

When it is confirmed, Numo9 posts **Dr the liability** (GST/HST payable, QST payable, the payroll
liabilities, income tax payable or EHT payable) / **Cr the bank account**, dated the payment date,
in both books; marks the period or remittance paid; and files a Letter-size receipt in
**Documents**, tagged with the tax period.

## Pay on the CRA or Revenu Québec site and record it

1. In the review, use the copy buttons for the Business Number, program account, period end and
   amount, then **Pay on CRA My Payment** (or **Pay on Revenu Québec**) — it opens in a new tab.
2. Pay there and keep the confirmation number.
3. Back in Numo9, fill **I've paid — record it**: the payment date, the confirmation number and
   the bank account it left from. Numo9 posts the same journal as a payment sent from here.

If you already recorded the same amount for the same obligation within seven days, Numo9 asks
*Did you already record this payment?* — tick **This is another payment** only if it really is.

## The payment's page

Open a payment from its card or the notification. It shows the status, confirmation number,
payment date, account, route, the **status history** (every step with who or what made it), the
**receipt** and the **journal**. Actions depend on the status:

- **Cancel** a scheduled, waiting or not-yet-sent payment; a submitted one only when the provider
  allows it. Nothing was posted, so nothing is reversed.
- **Approve and send** (approvers, never the person who prepared it).
- **Try again** after a failure — the tax is still owing; or pay on the agency's site and record it.
- On the bank-file route: **Download bill-payment file**, upload it to your online banking, then
  **Confirm the bank processed it** with the bank's reference.

## Notifications

Numo9 tells the owners, admins and accountant delegates (in their language, from your verified
sending domain when you have one): three business days before and on a due date; when a payment
waits for approval (to the approvers); when it is confirmed; when it fails (always). Due-date and
confirmation emails are in the **Reminders** group — turn email on for it in your notification
preferences; approvals email by default.

## Dashboard and portal

The **Taxes due** tile on the dashboard shows the same total as the Owing tab, what is overdue,
the next amounts and the refunds expected. In the client portal, owners see the payments waiting
for their approval first (**Approve & pay**) and the taxes due.
