# Engagements (accountant guide)

**Practice › Engagements** follows your work for each client from proposal to invoice. An
engagement links your practice, one client organisation and one or more services from your
catalogue ([Set up your services](practice-services.md)); its letter is signed by the client in
Numo9, and the invoice is made in your practice's books.

## Who can do what

| Role | Engagements |
|---|---|
| Practice admin | Everything, on every client; bills completed engagements (`practice.engagements.bill`) |
| Accountant | Creates and moves engagements of the clients they're assigned to (`practice.engagements.manage`) |
| Reviewer, payroll specialist, read-only staff | See the engagements of their clients (`practice.engagements.view`) |
| Client organisation's Owner | Signs the engagement letter |

A client you're not assigned to (directly or through a group) doesn't show — its engagements
answer "not found". If you're taken off a client mid-engagement, the engagements you own stay
readable, read-only.

## Statuses

`Proposed → Awaiting signature → Engaged → In progress → In review → Completed → Billed`, and
`Cancelled`. Only the allowed moves are offered (on the board, other columns dim while you drag):

- **Send for signature** moves a proposed engagement to *Awaiting signature*; the client's signature
  moves it to *Engaged*. Starting without a signed letter (*Proposed → Engaged*) needs a reason.
- Sending work back (*In review → In progress*, *Completed → In review*) needs a reason.
- *Billed* comes from **Bill** only.
- **Cancel** always needs a reason; a billed engagement first asks whether you'll issue a credit
  note for its invoice or keep it.

Every move is kept in the **Activity** tab with who, when and why, and in the audit log.

## Lines and prices

Each service on an engagement keeps a **snapshot**: name, billing type, unit, tax code and the
catalogue price **on the engagement date**. Later catalogue changes never touch it. A different
price is allowed with a reason, shown next to the catalogue price.

## The engagement letter and signature

**Send for signature** renders your letter template (English or French, the client's language),
makes the PDF and stores it with the client's documents. The client's Owner receives an email and a
task in Numo9, ticks the consent and signs. Numo9 records the signer, time, IP address, browser,
the letter's SHA-256 fingerprint and the consent text, and stores a signature certificate PDF
(see [ADR-0017](../adr/0017-engagement-esignature-evidence.md)). A signed letter never changes:
**Re-issue a new version** before signing withdraws the pending one; after signing, a change needs
a new engagement letter version and a new signature. You're emailed when the engagement is engaged.

## Tasks and document requests

When an engagement becomes *Engaged*, its services' checklists (tasks, reviews, documents from the
client) are queued with their due dates — the **Tasks** and **Requests** tabs list them; the task
board (O-06) and document requests (O-03) pick them up.

## Recurring services

Tick **recurs** on an engagement of a monthly, quarterly or annual service: every day Numo9 makes
the engagement of the current period (one per client, service and period — never twice), priced
at the catalogue price of the period's first day.

## Billing

**Bill** (practice admins, completed engagements) creates one **draft invoice** in your practice's
billing organisation: the client as customer, one line per engagement line at its snapshot price
and tax code. Approve and send it from Sales. An engagement is billed once.

## Board, list and keyboard

Switch **Board / List**. The list filters by client, status, your own engagements, due date and
text, and your **saved views** follow you to any browser (nobody else sees them). Keys: `g e`
opens Engagements from any practice page; on the board `j` / `k` move between cards, `→` moves the
focused card to its next allowed status, Enter opens it. Ctrl+K "engagements" also opens the page.
