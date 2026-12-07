# S10 — SaaS administration: subscriptions, trials, dunning, cancellation

| | |
|---|---|
| **Audience** | Platform owner (core); practice admin, org owner (optional) |
| **Length** | 20 min, 4 chapters |
| **Before recording** | Staging with Stripe test mode; a trial organisation, a past-due test subscription (Stripe test clock) |
| **Status** | Script written; recording, captions and chapters pending (T-03-T13) |

## Chapters { #chapters }

| # | Chapter | Start | Screen |
|---|---|---|---|
| 1 | Subscriptions at a glance | 00:00 | Console › Organisations (filter by status) |
| 2 | Trials and conversion | 05:00 | Organisation detail; trial chip |
| 3 | Dunning and read-only | 10:00 | Organisation detail; billing page |
| 4 | Cancellation and the data export | 15:00 | Settings › Subscription |

## Script { #script }

**1 — Subscriptions (00:00).** *Show:* filter organisations by status and package; a detail's
subscription timeline.

**2 — Trials (05:00).** *Show:* the trial chip turning amber at 7 days, the reminder emails
(outbox on staging), conversion on first payment — nothing in the books changes.

**3 — Dunning (10:00).** *Show:* a failed renewal (test clock): past due, reminders on days 0,
3, 5, read-only on day 7; a successful payment restores access.

**4 — Cancellation (15:00).** *Show:* *Cancel subscription*: access until period end, the export
ZIP (CSV, XLSX, JSON ledger, documents) and its download link.

## Checks before publishing { #checks }

- Only Stripe test-mode customers on screen.
