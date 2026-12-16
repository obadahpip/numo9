# Store listing copy (EN / FR)

Y-04-T10 · Deliverable Y-04 (store release). The copy for the App Store and Google Play listings
of the one role-aware Numo9 app ([ADR-0023](../adr/0023-one-role-aware-mobile-app.md)), in
Canadian English and Canadian French.

!!! warning "Status: draft — waiting for the client's written approval"
    The copy below is proposed by the delivery team. It is **not approved** until the client
    approves it in writing (plan §1.5: "App names, short/long descriptions EN/FR approval,
    keywords") and the client's French glossary reviewer signs off the French (Y-04-T21). Record
    both approvals in the table at the end of this page.

## Where the copy lives

| File | What it holds |
|---|---|
| `mobile/store/listing/en-CA.json` | English copy — the single source |
| `mobile/store/listing/fr-CA.json` | French copy — the single source |
| `mobile/store/build_metadata.py` | Builds the Fastlane folders from the two files and checks every store limit (Y-04-T12) |

The two JSON files hold the App Store fields (`appStore`: name, subtitle, keywords, promotional
text, description, what's new) and the Google Play fields (`play`: title, short description, full
description, what's new), the shared description body (`shared`) and the listing URLs (`urls`).
The description is written once and gets one platform-specific phrase each: biometric names
(Face ID / Touch ID on the App Store, fingerprint / face unlock on Google Play) and the device
names, because neither store accepts the other platform's names in its listing (Apple 2.3.10).

Check the French against the project glossary before every change:

```bash
python scripts/i18n/glossary_lint.py --locale fr-CA --json mobile/store/listing/fr-CA.json
python scripts/i18n/glossary_lint.py --locale en-CA --json mobile/store/listing/en-CA.json
python3 mobile/store/build_metadata.py --check     # lengths and generated folders
```

## Writing rules applied

- **Honest** — every feature named in the copy is a Phase 7 task (table below); nothing about
  offline use (the app needs a connection, [ADR-0024](../adr/0024-mobile-online-only-policy.md)),
  no prices, no "best" or ranking claims, no other product's name.
- **Nothing to buy in the app** — the copy says so; it never tells the reader where or how to buy
  a subscription (Apple 3.1.1 / 3.1.3). "Your organisation's package decides which features you
  can use" explains gated features without a call to action.
- **Canadian terms** — EN: GST/HST, QST, cheque, vacation pay, pay stub, T4 slip, organisation.
  FR (glossary `docs/i18n/glossary_fr-CA.csv` and the web catalogue `frontend/messages/fr-CA.json`):
  talon de paie, feuillet T4, indemnité de vacances, facture fournisseur, demande de
  remboursement de dépenses, saisie de pièces, petite caisse, feuille de temps, forfait,
  organisation, TPS/TVH, TVQ, courriel (never « e-mail »).
- **French typography (Canada / OQLF)** — non-breaking space before the colon, none before the
  semicolon, typographic apostrophe (’).
- **Canada first** — "made for Canada" / « Pensé pour le Canada »; availability is set to Canada
  in both consoles (Y-04-T13), other regions only on the client's request.

## Every claim and the task that delivers it

| Claim in the copy | Delivered by |
|---|---|
| Bank and cash balances first, money in and out, what needs you, taxes coming due | Y-02-T03…T08 |
| Create, send and correct invoices; editing a sent invoice creates revision 101-1 with history; pay link follows the current revision | Y-02-T12…T20 |
| Approve or reject bills within your approval limit, with the attachment | Y-02-T24…T26 |
| Photograph a receipt or bill or import a PDF; uncertain fields highlighted and confirmed | Y-02-T28…T34 |
| Spend and receive money from any bank or cash account, petty cash included; warning before a negative balance | Y-02-T10, T11 |
| Tax payments: amounts owing, due dates, status | Y-02-T35 |
| Loans: balance, next payment, interest this year | Y-02-T38, T39 |
| Inventory insights: best sellers, margins, low-stock alerts | Y-02-T40, T41 |
| Pay stubs with earnings, deductions, vacation pay, year-to-date; save or share the PDF | Y-03-T05…T07 |
| T4 and T4A slips by year | Y-03-T08, T09 |
| Leave balances and requests | Y-03-T10…T13 |
| Expense claims with a receipt photo, or mileage with the per-kilometre rate shown | Y-03-T14…T18 |
| Timesheets and a timer | Y-03-T19…T21 |
| Owner + employee switch views in one app | Y-01-T20, Y-03-T24, ADR-0023 |
| Unlock with Face ID / Touch ID / fingerprint / face unlock | Y-01-T19 |
| You choose whether notifications show amounts on the lock screen | Y-02-T44 |
| Blurred in the app switcher | Y-01-T29 |
| Encrypted on the device and in transit; removed from the device at sign-out | Y-01-T18, T22 (encrypted cache, purge on sign-out), TLS (S-03) |
| Choose your language in the app, whatever the phone's language | Y-01-T10 |
| A feature outside your package is labelled, never hidden | Y-01-T32, T37 |
| Employees see only their own records | Y-03-T26 (isolation sweep) |
| Nothing to buy in the app | Y-02-T36 (subscription screen is informational) |
| Accountants: practice tools on the web | Plan §1.4 assumption 3 |

Before each submission, re-read this table against the build being submitted: a claim whose task
is not in the build is removed from the copy for that version.

## Decisions the client still has to make

| Item | Proposal in the copy | Client decision |
|---|---|---|
| Store name (EN) | Numo9: Accounting & Payroll | pending |
| Store name (FR) | Numo9 : comptabilité et paie | pending |
| Home-screen name | Numo9 (`app.config.ts`) | pending |
| Support URL | `https://www.numo9.ca/en/contact` · `/fr/contact` | pending (plan §1.5) |
| Privacy policy URL | `https://www.numo9.ca/en/legal/privacy` · `/fr/juridique/confidentialite` | pending (plan §1.5) |
| Category | Business (primary), Finance (secondary) | pending (Y-04-T13) |

## Approvals

| Approval | By | Date | Evidence |
|---|---|---|---|
| Client approves the EN and FR copy in writing | — | — | — |
| French glossary reviewer signs off the FR copy | — | — | — |
