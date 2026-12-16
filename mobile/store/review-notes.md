# App Review notes (Y-04-T09)

Text for **App Store Connect › App Review Information › Notes** and **Play Console › App content ›
App access › Instructions**, in English (both reviews are done in English). Copy the block below;
replace the `<…>` placeholders in the console only, with the values from the encrypted secrets
(`NUMO9_REVIEW_OWNER_EMAIL` / `_PASSWORD`, `NUMO9_REVIEW_EMPLOYEE_EMAIL` / `_PASSWORD`) —
**never in this file or any commit**.

Before every submission:

1. `mobile/scripts/seed-review-account --compose` on the production server (refreshes the demo
   organisation and both accounts; prints the organisation id). Production builds talk to
   `app.numo9.ca`; for a TestFlight / internal-testing preview build run it against staging.
2. Sign in once with each account on the build being submitted (owner → Home; employee → Pay).
3. Check the bracketed items in the text still match the build (e.g. account deletion, Y-04-T08).

App Store Connect has one user name / password pair: put the **owner** there and give the
employee account in the notes. Play Console › App access lets you add both as separate
instructions with their own credentials.

---

```text
Numo9 is accounting and payroll software for Canadian small businesses. The app is used by
people whose organisation already has a Numo9 account (sold to organisations on our website;
nothing can be bought in the app). Two demo accounts are ready, in a demo organisation
("Maple & Pine Renovations (App Review demo)") filled with sample Canadian data. Neither account
uses two-step verification; no code is needed.

1) OWNER account (business owner experience)
   User name: <owner address — in the sign-in fields>
   Tabs: Home (cash, money in and out), Sales (invoices: send, share a payment link, remind),
   Capture (photograph a receipt or bill — the camera is only used for this), Approvals (approve
   or reject bills and expense claims), More (contacts, reports, settings, subscription status).

2) EMPLOYEE account (employee self-service experience)
   User name: <employee address>
   Password: <employee password>
   Tabs: Home, Pay (pay stubs and T4 slips, when the employer has run payroll), Requests (leave
   requests and expense claims), Time (timesheets). An employee does not see the business's
   accounting.

Things you may want to try:
- Face ID: after the first sign-in the app offers "Use Face ID next time?" — optional, the
  password always works.
- Notifications: the app asks for permission only after the first approval or capture, never
  at start.
- The app needs a connection (it shows "You're offline" with a Retry button otherwise).
- Language: the app follows the phone's language (English or French).
- Subscription: More > Subscription shows the organisation's plan read-only. There is no
  purchase, upgrade, price or link to buy anywhere in the app.
- Account deletion: Settings > Delete my account. [Y-04-T08 — confirm the exact path]

The demo data is reset before each submission, so feel free to create, approve or send anything:
invoices and emails in the demo organisation are never delivered to real customers.

Questions during review: support@numo9.ca
```
