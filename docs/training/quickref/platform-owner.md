# Quick reference — platform owner

## Where things are

| Task | Go to |
|---|---|
| Revenue, trials, churn | `/console` — choose a tile to see its organisations |
| Packages, prices, promo codes | Console › Packages and prices |
| Founding places | Console › Founding offer |
| Demos | Console home › Demo organisations |
| An organisation, its subscription, product grants | Console › Organisations |
| Support sign-in | Organisation detail › *Sign in as…* |
| Feature flags | Console › Feature flags |
| Jobs, failures | Console › Jobs |
| CRA payroll tables, corporate tax rates | Console › CRA payroll tables / Corporate tax rates |
| Health and backups | Console › Operations |

## Rules to remember

- The console needs **two-factor authentication**.
- Prices are **effective-dated**: add a new one; never edit one in force. *Sync with Stripe*
  before selling a package.
- A founding place is given on the **first payment**; releasing it needs a reason; a number is
  never reused.
- Support sign-in: **reason required**, 15 min – 2 h, red bar on every page; billing, SIN/bank
  reveal, password and 2FA changes are blocked; the customer sees it in their audit log.
- Flags: off → by rule (organisations, practices, users, %) → on for everyone → delete.

## Trials and payments

| Event | Result |
|---|---|
| Trial ends unpaid | Read-only (nothing deleted) |
| Renewal fails | Past due, 7 days full access, reminders day 0, 3, 5 |
| Day 7 unpaid | Read-only until paid |
| Cancelled | Access to period end, then read and export only |

## When something is red

Open the alert's runbook entry: *Docs › Runbook › Responding to alerts*. Stripe events:
*Stripe webhook replay*. Tax-payment provider down: *Tax-payment provider outage*.
