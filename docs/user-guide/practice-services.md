# Set up your services (accountant guide)

**Practice › Services** is your practice's catalogue: what you sell to the organisations you
serve — monthly bookkeeping, GST/HST returns, a T2 year-end package, payroll runs, T4 / T4A slips…
Each service has a price, a billing type, a sales tax code and a **deliverables checklist** that
later drives your engagements (O-02), document requests (O-03) and staff tasks (O-06). The
catalogue is part of the free Practice set: no subscription is ever needed (gap 51).

!!! note "What is in place today"
    The catalogue, its prices, the "Client sees" preview and the starter set are built (O-01).
    Engagements that use services arrive with O-02, the client portal shop where organisations
    buy portal-visible services with P-03 / O-05.

## Who can do what

| Role | Services |
|---|---|
| Practice admin | Add, change, price, archive and delete services (`practice.services.manage`) |
| Accountant, reviewer, payroll specialist, read-only staff | See the catalogue, prices and history (`practice.services.view`) |

## 1. Choose your billing organisation

Services take their sales tax codes from the organisation whose books are the **practice's own**
— your billing organisation (the practice keeps its books in Numo9 as one of the organisations it
serves; engagements are invoiced there). When that organisation has a **GST/HST registration (RT
program account) in force**, the tax code picker offers its sales codes in force today (for an
Ontario practice: HST 13 %, zero-rated, exempt, out of scope…). Purchase codes are never
offered.

When it isn't registered — a small supplier under the $30,000 threshold — or no billing
organisation is set yet, every service is **out of scope** (no GST/HST is charged) and the editor
says so: "Not GST/HST-registered". Once you register, edit the service and pick the sales code.

## 2. Start from the starter set (optional)

An empty catalogue offers **Add the starter set (5)**: Monthly bookkeeping, GST/HST return, T2
year-end package, Payroll run (per employee) and T4 / T4A slips (per slip), with sample prices,
categories and checklists — written in your language, then yours to edit. Adding the set again
adds only what you don't have; a starter service you deleted or archived isn't brought back. The
same is available to administrators from the command line:
`manage.py seed_practice_services --starter --practice <public id>`.

## 3. Add or edit a service

**New service** (or `N`) opens the editor; click a row (or press Enter on it) to edit:

- **Name** and **code** — leave the code empty for the next `SVC-###`; codes are unique in the
  practice. A second service with the same name is allowed (you're warned).
- **Description** — your clients read it on the service card.
- **Category** and **billing** — one-off, monthly, quarterly, annual or **per unit**, which
  needs the unit ("employee", "slip", "hour").
- **Tax code** — see §1.
- **Price** — the first price of a new service starts today; amounts like `1,234.50` are
  understood.
- **Deliverables checklist** — ordered items, each a **task** (work for your staff), a
  **document** (something the client provides) or a **review** (a reviewer's sign-off), with the
  number of days after the engagement starts it is due.
- **Clients can buy it in the portal** — off means internal only (never offered to clients).

Beside the form, **Client sees** shows the service card exactly as your clients will see it in
the portal: name, description, price with its period ("/ month", "/ employee") and "+ tax" when
the tax code charges GST/HST.

## 4. Change a price — from a date

Prices are **dated rows that never overlap**. In the editor's **Price schedule**, add a future
price with its first day (today or later): the current price ends the day before and the list
shows "$375.00 from 2027-01-01" in the *Next price* column until it starts. Past prices are
never rewritten — engagements and purchases keep the price of their own date — and a future
price can be withdrawn before it starts (the previous price then runs on).

## 5. Archive or delete

- **Archive** takes a service out of the catalogue: it can't be bought any more but stays on the
  engagements that use it. The toast offers **Undo**; archived services are listed with **Show
  archived** and can be restored from their editor.
- **Delete…** removes a service that nothing uses. A service on engagements can't be deleted —
  Numo9 says how many engagements use it and offers **Archive instead**.

## History

Every change — fields of the service and each price row — is in its history with who changed
what, old and new values (`GET /api/v1/practice/services/<id>/history`, the audit log's format).

## Keyboard and search

`N` new service · `/` search the list · `Esc` close the editor. On any practice page, **Ctrl+K**
(⌘K) and typing "services" (or "prix", "tarifs") lists the Services page first; Enter opens it.
