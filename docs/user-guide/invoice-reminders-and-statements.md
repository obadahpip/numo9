# Invoice reminders and statements

Numo9 reminds customers **before and after** an invoice's due date, on a schedule you set, and
sends **statements** to many customers at once. Reminders are part of Accounting; the schedule is
at **Sales → Invoices → Reminders** (`/o/<org>/sales/reminders`) and the statement wizard at
**Sales → Invoices → Send statements** (`/o/<org>/sales/statement-runs`).

## The schedule

The first time you open **Reminders**, Numo9 sets up a standard schedule — **off**, so nothing
reaches a customer until you turn it on:

| Step                          | Message        | Also                 |
|-------------------------------|----------------|----------------------|
| 7 days before the due date    | Due soon       |                      |
| On the due date               | Due today      |                      |
| 7 days after the due date     | Overdue        |                      |
| 14 days after the due date    | Overdue        |                      |
| 30 days after the due date    | Final reminder | Notify the owner     |

Turn **Send reminders** on and **Save schedule**.

- **Send from / Send until** — reminders go out in that window, in the organisation's time zone
  (Settings → General). With **Business days only**, never on a Saturday, a Sunday or a federal
  statutory holiday: a step whose day falls on one goes out the next business day.
- **Reminders a day per customer, at most** — a customer with several invoices due the same day
  gets this many reminders that day (1 by default); the others wait for the next day.

### Editing the steps

The **timeline** shows each step on a line around the due date. Drag a step along the line — or
select it and press **←** / **→** (**Shift** moves a week) — to change its day. Below it, each step
has:

- **Message** — *Due soon*, *Due today*, *Overdue* or *Final reminder*. Each is written in English
  and French and sent in the customer's language (the contact's **Language**). A new step gets the
  message for its day;
- **Channel** — *Email*. *Text message* and *WhatsApp* are listed but **not connected** yet: a
  step on them records the text it would have sent (*Recorded (no provider connected)* in the
  log) and sends nothing;
- **Minimum owing** — the step runs only when at least this is still owing;
- **Also** — *Notify the owner*, *Notify who raised the invoice*, *Put the customer on credit
  hold* (see [Escalation](#escalation));
- **On** — turn one step off without removing it.

**Add a step**: the number of days and *before*, *on* or *after* the due date, then **Add step**
(for example 7, *before the due date*). Two steps can't be on the same day by the same channel.
**Remove** takes a step out. Nothing changes until **Save schedule**.

A step moved away and back, or removed and added again, is the **same step**: an invoice already
reminded at that step is not reminded twice.

### Preview

**Preview** on a step shows its message — subject and text — with the figures of a real open
invoice (the one most recently due), in English or French. Before you have an open invoice, the
preview uses sample figures and says so.

## Who is reminded

A reminder goes out for an invoice that is approved (or sent, or partly paid), has a due date and
still owes at least the step's minimum. It **never** goes out when:

| The screen says                                                   | Why                                                                         |
|-------------------------------------------------------------------|-----------------------------------------------------------------------------|
| the invoice is paid                                               | nothing is owing on its current revision                                    |
| the invoice is void                                               | voided invoices are never reminded                                          |
| the customer disputes the invoice                                 | **Mark as disputed** on the invoice                                         |
| the customer asked for no reminders                               | **No invoice reminders** on the contact                                     |
| reminders are paused for this invoice                             | **Pause reminders** on the invoice                                          |
| less than the step's minimum is owing                             | the step's **Minimum owing**                                                |
| the customer's unused credit covers it — apply the credit instead | prepayments, overpayments and credit notes not applied cover what is owing |

A partly paid invoice is reminded for **what is still owing**; a revised invoice with its
**current number** (`101-1`) and its current amount. The "View and pay" link opens the current
revision.

Each step runs **once per invoice**. When several steps of an invoice are due on the same day — the
schedule was turned on after its due date, for instance — only the latest is sent; the earlier
ones are logged *a later step was due the same day*. A step whose day is more than a week past is
logged *the step's day had long passed* rather than sent late.

## On the invoice

An approved invoice has a **Reminders** panel:

- whether reminders go out for it now, for how much — or why not;
- **Pause reminders** / **Resume reminders** — for this invoice only;
- **Mark as disputed** — say what the customer disputes; reminders and late fees stop.
  **Resolve dispute** lets them resume;
- **Schedule for this invoice** — each step with its day: *Sent*, *Skipped: …*, *Due*,
  *Upcoming*;
- **Reminder log** — every reminder: the step, its day, *Sent* (and to whom), *Recorded (no
  provider connected)*, *Skipped* with the reason (for example *nobody at the customer is marked
  for emails*), or *Failed*, the amount owing then and the escalation done.

Reminders go to the customer's people marked **Include in emails**. An address that bounced is
left out; a customer with nobody to email is logged *Skipped: nobody at the customer is marked for
emails* — add a person on the contact.

## Escalation

A step's **Also** actions run when its reminder goes out, or when it couldn't reach the customer
(nobody to email, no phone number, the customer opted out of reminders) — the invoice is still
owing either way. They don't run for an invoice that needs no chasing (disputed, paused, under
the minimum, covered by credit).

- **Notify the owner** — the organisation's owners get a notification (in the app; by email if
  they chose it in **Settings → Notifications**, category *Reminders*) linking to the invoice;
- **Notify who raised the invoice** — the person who created it, or the owners when that person
  has left;
- **Put the customer on credit hold** — the contact shows **On credit hold** with the invoice and
  step as the reason. While on hold, a new invoice for the customer:
  - in **Block** credit mode can only be approved with an **approved override** (the same
    request and approval as going over a credit limit);
  - in **Warn** mode is approved with a warning.

  Release the hold on the contact (untick **On credit hold**).

## Statements

**Send statements** emails a PDF statement to many customers in three steps:

1. **Choose** — *Outstanding* (the open items as at a date) or *Activity* (everything between two
   dates); **every customer with a balance who gets statements by email**, or the customers you
   tick (search the list, **Select all shown**); optionally **include customers who owe
   nothing**.
2. **Preview** — each customer with the amount due and the addresses it goes to, or why not:
   *doesn't get statements by email* (the contact's **Statements** preference), *owes nothing on
   the date*, *nobody is marked for emails*. Nothing is sent yet.
3. **Send** — up to 20 statements go at once; more are sent in the background (the job tray
   follows it) while the page shows the progress, then the result per customer.

Each statement's amount due is the customer's aged receivables total on the date, and each one
sent is kept in the contact's statement history.

## Permissions

| To                                                   | Permission                                |
|------------------------------------------------------|-------------------------------------------|
| See the schedule, previews, the log                  | *See invoices, their PDF and emails*      |
| Change the schedule (it emails customers)            | *Email invoices to customers*             |
| Pause an invoice's reminders, flag a dispute         | *Create and edit draft invoices*          |
| Preview and send statements                          | *See contacts* / *Manage contacts*        |
| Approve a credit-hold override                       | *Approve credit limit overrides*          |

## For developers

- Engine: `numo9.sales.reminders` (eligibility, the reasons in order), `reminder_runs` (the hourly
  job `numo9.sales.invoice_reminders`, beat at minute 14; one `ReminderLog` row per invoice and
  step, enforced by the database), `reminder_escalation`, `reminder_channels` (email; SMS and
  WhatsApp stubs — a real adapter registers under the same name).
- Credit hold: `Contact.credit_hold` / `credit_hold_since` / `credit_hold_reason`;
  `contacts.credit.set_credit_hold`; `check_credit` treats a contact on hold as over its limit
  (`409 contact.credit_hold_blocked` in block mode).
- API (`/api/v1/o/<org>/`): `reminders/schedules` (list, create), `reminders/schedules/<id>`
  (get, patch with `steps`, delete), `reminders/preview`, `reminders/log`,
  `invoices/<id>/reminders`, `invoices/<id>/reminders/pause`, `invoices/<id>/dispute`; feature
  keys `accounting.invoice_reminders.read` / `.write`. `statement-runs` (list, create),
  `statement-runs/<id>`, `statement-runs/<id>/send`; feature keys `accounting.contacts.read` /
  `.write`.
