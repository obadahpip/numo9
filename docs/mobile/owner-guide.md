# Numo9 app for owners

Y-02-T54 · [Version française](owner-guide.fr.md)

The Numo9 app for iPhone and Android puts your business in your pocket: today's bank balances,
what needs you, invoices and their revisions, receipts to capture, bills and expense claims to
approve, and what you owe in taxes. It is the same Numo9 as the website — same organisations,
same numbers, same statuses — and it shows what your package includes and your role allows.
This guide is for **organisation owners, admins and the sales and purchasing roles**. Employees
have their own guide: [Numo9 app for employees](employee-guide.md).

!!! info "Screenshots"
    The boxes marked **Screenshot to capture** list the pictures to add before publishing (taken
    on an iPhone simulator, demo organisation, English and French). They are placeholders.

## The app needs a connection

Numo9 always shows your organisation's **latest** numbers, so the app works when your phone is
online. When the connection drops:

- each tab shows **You're offline** with the number of items waiting to send and **Try again**;
- the last figures you saw stay on screen with "Updated 10:42", so you know how fresh they are;
- receipt photos, uploads and drafts you already submitted are **kept on the phone** and sent
  once, by themselves, when the connection is back (Capture › Uploads › **See all** opens
  **Waiting to send**, where you can retry or delete an item);
- anything that changes your books — **approve, send, record a payment, save a revision** — waits
  for a connection: those buttons read **Needs connection** and nothing is queued.

A PDF you saved on the phone still opens without a connection.

!!! note "Screenshot to capture — O-01 You're offline"
    Home tab in Airplane mode: the "You're offline" screen with "2 items waiting to send" and
    **Try again**.

## Sign in and unlock

1. Open Numo9 and sign in with **the email and password you use on numo9.ca**.
2. If your account has two-factor authentication, enter the 6-digit code from your authenticator
   app (it fills in by itself when your phone offers it), or tap **Use a recovery code instead**.
3. The first time, Numo9 asks **Use Face ID next time?** (fingerprint or face unlock on
   Android). Choose **Use Face ID** to unlock the app with your face or finger, or **Not now**.

With biometric unlock on, Numo9 locks when you open it and after it has been in the background
for 5 minutes (change it to 1 or 15 minutes in More › Settings › **App lock**). To unlock, look at
the phone or touch the sensor; **Use your password** is always there. If you add or remove a face
or a finger on the phone, Numo9 asks for your Numo9 password once, then offers biometrics again.

Forgot your password? **Forgot your password?** opens numo9.ca in your browser.

!!! note "Screenshot to capture — O-02 Sign-in, O-03 Use Face ID next time?, O-04 Numo9 is locked"

## Your organisations

The name at the top of every tab is the organisation you are working in. Tap it to **Switch
organisation**: each one shows your role and a label when it applies — **Demo**, **Trial**,
**Founding**, **Payment due**, **Read-only**. With more than seven organisations a search box
appears. **Sign out** is at the bottom of the list.

Switching takes you to that organisation's Home. Nothing of the previous organisation stays on
screen. A link or notification for another organisation asks **Switch to <organisation>?** first.

If you are both an owner and an employee of the organisation, the header also has a **role
switcher**: **Owner view** (Home, Sales, Capture, Approvals, More) or **Employee view** (Home,
Pay, Requests, Time). Numo9 remembers your choice per organisation.

!!! note "Screenshot to capture — O-05 Switch organisation sheet (three organisations, one Read-only)"

## Home and Needs you

Home is your business at a glance:

| Card | What it shows |
|---|---|
| **Bank balances** | Every bank, cash and card account with today's balance and the total cash. An account below zero is marked **Negative** — tap it to see why |
| **Needs you** | The few things waiting for you now: bills and expense claims to approve, tax due soon, revised invoices, receipts to review. **See all** opens the full list |
| **Money in and out** | Six months of money in and money out; tap a month for its figures |
| **Invoices owed to you** | What customers owe, and how much is overdue |
| **Bills to pay** | What you owe suppliers, by due date |
| **Tax due** | The next GST/HST, QST, payroll or instalment payment and its countdown |
| **Loans** | Balances and the next payment |
| **Top items by margin** | Your best items this period (with Inventory) |

Pull down to refresh. A card your package doesn't include says which product it belongs to.

In **Needs you**, swipe a row **right** to act (for a bill or claim: open it to approve) and
**left** to **Snooze 1 day**. Screen-reader users find the same two choices in the row's actions.

!!! note "Screenshot to capture — O-06 Home (top), O-07 Needs you list with a swipe in progress"

## Banking: balances, spend and receive money

On Home, **All accounts** on the Bank balances card opens **Banking**: your accounts. Tap one for its
transactions, newest first; tap a transaction for its details (contact, tax, the journal it
posted, reconciliation).

To record money that left or reached an account without a bank feed:

1. Capture tab › **Spend money** or **Receive money** (also on the Banking screen).
2. Choose the **bank or cash account**, the **account** it is for (expense or revenue), the
   contact, and enter the **amount, tax included**.
3. Numo9 suggests the **tax** for this account and contact — change it if it doesn't apply.
4. Add receipt photos if you have them, then **Record** and confirm. It posts to the books at
   once; you can void it later on the website.

If the payment takes an account below zero, Numo9 says so before you record it. Cash on hand can't
be negative: record who funded it, or choose another account. For other accounts you may be asked
for a reason, kept with the transaction. See [Why Numo9 stops negative cash](../user-guide/negative-cash.md).

!!! note "Screenshot to capture — O-08 Bank accounts with a Negative account, O-09 Spend money form with the suggested tax"

## Sales: invoices, quotes and customers

The **Sales** tab has three parts: **Invoices**, **Quotes** and **Customers**.

### The invoice list

Filters **All, Draft, Awaiting payment, Overdue, Paid, Revised** show the same counts as the
website. Search by number (101 or 101-1), customer, reference or amount. A revised invoice shows
**Revised · 101-1**.

### An invoice

The invoice shows its number, status, customer, dates, lines, taxes, total, amount due, payments
and activity. The actions at the bottom are **Send**, **Edit** and **More** (View PDF, Share pay
link, Send reminder).

- **Revisions.** Changing an approved invoice never overwrites it: **Edit** creates the next
  revision (101-1, 101-2…). Enter the **reason for the change**; Numo9 shows what changes in
  accounts receivable and tax before you **Save 101-1**. The original stays viewable, marked
  superseded. **Revision history** lists every revision and what changed. A link or notification
  for an older revision opens the current one with "Updated to 101-2". See
  [Revising an invoice](../user-guide/revising-invoices.md).
- **Send.** For a draft, **Approve and send invoice** approves it (it gets its number) and emails
  the current revision's PDF with a link to view and pay. Choose the language of the email.
- **Pay link.** **Share pay link** shows the link and its QR code; it always opens the current
  revision. Online payments must be set up on the website first. See
  [Pay links on invoices](../user-guide/pay-links-on-invoices.md).
- **Reminder.** **Send reminder** previews the email first; Numo9 says why when a reminder can't
  go out (paused, disputed, nothing owing).
- **PDF.** **View PDF** › **Save to this phone**, then **Open PDF** or **Share PDF**. A saved PDF
  opens without a connection. A superseded revision's PDF is watermarked "Superseded".

### New invoice

**New invoice**: choose the customer (or add one — its province sets the GST/HST), add lines
(description or item, quantity, price, tax), and watch the totals update from the server. **Save
draft** saves it; with no connection the draft is kept on the phone and sent when you are back
online.

### Quotes and customers

**Quotes** lists your quotes with the website's statuses (read-only on the phone). **Customers**:
search by name, number, email or business number; a customer's card shows the balance owing and
overdue (the same as the aged receivables report), contact details, **New invoice** and **Share
statement**.

!!! note "Screenshot to capture — O-10 Invoice list (Revised filter), O-11 Invoice 101-1 with Revision history sheet, O-12 Revise invoice with reason, O-13 Pay link with QR code, O-14 New invoice totals"

## Capture: receipts and bills

The **Capture** tab is in the middle of the tab bar, one tap away from anywhere:

- **Photo** — the camera finds the edges of the receipt; **Take photo**, then use or retake it.
- **Import PDF or image** — from Files, an email attachment or your photos (PDFs and images up to
  25 MB). You can also share a file to Numo9 from another app.
- **Spend money** / **Receive money** — see Banking above.

Uploads show their progress: **Uploading**, **Uploaded — reading**, **Couldn't upload** with the
reason and **Try again**. Numo9 reads the supplier, date, total and tax. Open a capture to
**review** it: fields Numo9 is less sure of are highlighted with their confidence — check each one
against the receipt, correct it or confirm it with **Looks right**. Then **Create draft bill**,
**Create draft expense claim**, or **Attach receipt** to an existing bill. Nothing is posted: Numo9
makes a draft with the receipt attached. If the receipt looks like one you already sent, Numo9
says so before creating anything. See [Receipt and bill capture](../user-guide/receipt-and-bill-capture.md).

!!! note "Screenshot to capture — O-15 Capture hub with an upload in progress, O-16 Camera with edges detected, O-17 Review with two low-confidence fields"

## Approvals

The **Approvals** tab lists **Bills** and **Expense claims** waiting for you, each with its
amount, due date and chips: **Within your limit of $5,000.00**, **Over your limit**, **PO 1042:
matches / variance**, **Possible duplicate**, number of receipts.

Open one to see its lines, accounts, tax, the purchase order match, attachments (photos open full
screen and zoom) and history. Then:

- **Approve** — the confirmation repeats the supplier (or employee) and amount. Approving a bill
  posts it and it becomes awaiting payment; approving a claim creates the reimbursement owed.
- **Reject** — say why; a bill goes back to draft for whoever entered it, an employee sees your
  reason and can correct and resubmit the claim.

Numo9 tells you when you can't approve: over your approval limit (who can), your own bill or
claim (someone else must), routed to other approvers. Approving needs a connection so everyone
sees the same numbers.

!!! note "Screenshot to capture — O-18 Approvals tab (Bills), O-19 Bill with PO match and Approve sheet"

## Taxes

More › **Tax payments** shows what you owe by registration (GST/HST, QST, payroll source
deductions, corporate instalments), each with its period, amount and **Due in 5 days** or **3 days
overdue**. Tabs: **Owing**, **Scheduled**, **In progress**, **Paid**. A payment shows its status,
confirmation number and history.

Paying is done on the website: **Pay on web** opens the payment review on numo9.ca, where payments
are confirmed. See [Pay your taxes from Numo9](../user-guide/pay-your-taxes.md).

!!! note "Screenshot to capture — O-20 Tax payments (Owing), O-21 A confirmed payment with its confirmation number"

## Subscription

More › **Subscription** shows your package, its products, the renewal date (or trial end), a
pending change, and the **Founding member** badge when it applies. **What's in my package** lists
every feature product by product, with a mark where your package includes it; search it by word
("reminder", "approve", "payroll").

Your subscription is managed by your organisation's owner **on the Numo9 website**; the app does
not sell or change packages. When a feature isn't in your package, the app names the product that
includes it.

If a payment failed, a banner shows how many days are left before the organisation becomes
read-only. A **read-only** organisation can still be viewed in full; buttons that would change it
are turned off.

!!! note "Screenshot to capture — O-22 Subscription, O-23 What's in my package"

## Loans

More › **Loans**: each loan with its balance (the same as the loan account in your books), rate,
next payment, interest this year and how much of the principal is repaid. Open a loan for its
**amortization schedule** — every payment split into principal and interest, with the balance
after — and the total interest over the term. A line of credit has no schedule. See
[Loans](../user-guide/loans.md).

!!! note "Screenshot to capture — O-24 Loan card and schedule"

## Inventory

With the Inventory product:

- More › **Best sellers** ranks your items by **quantity, revenue or margin** for a period (this
  month, this quarter, last 12 months…), with the movement since the previous period and a
  12-month trend. See [Which products make money?](../user-guide/which-products-make-money.md)
- More › **Reorder suggestions** lists items at or below their reorder point by supplier, with the
  quantity to order. **Create PO draft** creates a draft purchase order per supplier; nothing is
  sent to the supplier — review and send it on the website. See
  [Reorder points and suggestions](../user-guide/reorder-and-stock-takes.md).

!!! note "Screenshot to capture — O-25 Best sellers by margin, O-26 Reorder suggestions"

## Notifications

The bell at the top shows how many notifications are unread. Tap one to open what it is about —
in the app when the app has that screen, otherwise on the website. **Mark all as read** clears the
count.

Numo9 asks to send notifications after your first approval or capture, never at first launch.
More › Settings › **Notification types** turns push notifications on or off by type on this phone
(security notifications always stay on). **Show amounts on the lock screen** is off by default:
notifications on a locked phone show ••• instead of amounts.

!!! note "Screenshot to capture — O-27 Notifications list, O-28 Notification types"

## Search

The magnifier at the top searches the whole organisation: journals by narration, accounts by
code, contacts, invoices (101 or 101-1), bills, settings. Results are grouped; recent searches are
kept on this phone for you. A result your package doesn't include says so. Search needs a
connection.

!!! note "Screenshot to capture — O-29 Search results for "cedar""

## Settings

More › **Settings**:

| Setting | What it does |
|---|---|
| **Language** | English or French; also used for your emails and on the website |
| **App lock** | Biometric unlock on or off, and after how long Numo9 asks again (1, 5 or 15 minutes) |
| **Privacy mode** | Hides amounts on every screen; touch and hold an amount to show it for a few seconds |
| **Show amounts on the lock screen** | Amounts in notifications on a locked phone |
| **Notification types** | Push notifications by type |
| **Contact support**, **Privacy policy** | Open in your browser |
| **Sign out** | Signs this phone out and removes Numo9's data from it |
| **Sign out of all devices** | Ends your Numo9 app sessions on every phone and tablet |
| **Delete my account** | Asks Numo9 support to delete your account; records an organisation must keep by law stay with it |

Numo9 hides its screen in the app switcher, and blocks screenshots of sensitive screens.

!!! note "Screenshot to capture — O-30 Settings"

## Accessibility

Numo9 works with VoiceOver and TalkBack, follows your phone's text size up to 200 %, reads amounts
in words, and stops animations when your phone asks for reduced motion. Every swipe has a button
or screen-reader action that does the same thing.
