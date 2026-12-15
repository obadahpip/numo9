# Platform-owner guide

For the Numo9 staff who run the platform: the platform owner and platform support. Everything
here happens in the **platform console** at `/console`, a separate area with a dark-blue bar so it
is never confused with an organisation. Engineering detail is in
[Platform console](../architecture/platform-console.md); operating production is in the
[Runbook](../runbook/index.md).

!!! warning "Two-factor authentication is required"
    The console opens only for platform staff with two-factor authentication turned on. Anyone
    else sees a "page not found" screen — the console does not exist for them.

## Who can do what

| Role | What it opens |
|---|---|
| Platform owner | Everything below: catalogue, prices, companion apps, flags, founding offer, demos, support sign-in, jobs |
| Platform support | Console (read), background jobs, audit log, support sign-in as a user |
| Content editor | The public website editor only ([website editor guide](../user-guide/website-editor-guide.md)) |

The console shows only the areas your role opens. Every change you make is written to the
platform audit log with your name.

## The console home: metrics

**How do I see how the business is doing?** Open `/console` (Metrics). Five tiles: monthly
recurring revenue (MRR), active organisations, trials, trial conversion and churn over the last 30
days. Choose a tile to see its trend over 30, 90 or 365 days; choose *See organisations* to open
the exact list of organisations the tile counts — the list's count always equals the tile.

- Demo organisations are never counted.
- History comes from a nightly snapshot; today's point is calculated live, so the chart's last
  point equals the tiles.

## Packages and prices

**How do I change what a package contains or costs?** Console › *Packages and prices*.

1. Open the package (or *New package*). A package is a set of products; each product unlocks the
   feature keys that screens and API calls check.
2. Change the products, the limits (users per organisation) and the texts in English and French.
3. Prices are **effective-dated**: add a new price with the date it starts. Existing
   subscribers move to it at their next renewal; a price already in force is never edited.
4. *Sync with Stripe* creates the matching Stripe product and prices. A package can't be sold
   until its prices are synced.

!!! warning "Codes never change"
    A package's code is permanent (subscriptions, reports and the API refer to it). Retire a
    package instead of deleting it once anyone has subscribed.

Promo codes (*Packages and prices › Promo codes*) give a percentage or fixed discount for a
number of months, with an end date and a redemption limit. Detail:
[Packages, prices and promo codes](../architecture/packages-pricing.md).

## The founding offer

**How do I follow the founding offer?** Console › *Founding offer* (the home page also shows the
counter). The first organisations to pay — up to the cap — get every product, whatever their
package. A place is given on an organisation's **first successful payment** (a trial does not
take a place) and each place number is given once.

- The churn rule and the refund window are shown at the top of the page.
- *Export CSV* downloads the list of places for the client's records.
- *Release* frees a place (for example a duplicate account). You must give a reason of at least
  five characters; the number is never given again. Only platform owners can release.

## Demo organisations

**How do I manage demos?** The *Demo organisations* panel on the console home lists every open
demo: last activity, the date it will be purged and the number of people in it. A demo is purged
automatically some days after its last activity (the number is shown on the panel). *Purge now*
deletes a demo at once — use it for a demo opened by mistake or abused. Demos never appear in
metrics, directories or exports.

The training organisation used for recordings and live sessions is **not** a demo and is never
purged; it is prepared and reset by engineering (`manage.py seed_training_org`).

## Trials and dunning

**How long is the free trial, and with which package?** The trial gives one package for a number
of days (1–90, default 30), stored as a single platform setting (`TrialConfig`). There is no
console screen for it yet: ask engineering to change it, and record the change in the release
notes. One trial per Business Number and per owner email.

What the customer experiences (so you can answer support questions):

| When | What happens |
|---|---|
| 7, 3 and 1 days before the end | Reminder email to the owners; a trial chip in the header turns amber, then red |
| Trial ends unpaid | The organisation becomes **read-only**: everything readable and exportable, nothing deleted |
| First payment | The trial converts; nothing in the books changes |
| A renewal payment fails | *Past due* with 7 days of full access; reminders on days 0, 3 and 5 |
| Day 7 still unpaid | Read-only (reason "payment failed") until a payment succeeds |
| Cancellation | Access until the end of the paid period, then read and export only; a full export (CSV, XLSX, JSON ledger, documents) is prepared automatically |

Stripe incidents (webhooks failing, a paid organisation still read-only, a subscription deleted
by mistake): [Operations runbook — Stripe billing incidents](../operations/runbook.md).

## Organisations and practices

**How do I find an organisation?** Console › *Organisations*: filter by status, package,
province and creation date, or search by name. The detail page shows the subscription and its
history, the users and their last sign-in, the practices serving it and its latest audit events.

To give one organisation a product for a limited time (a pilot, a goodwill gesture), open it and
add a **product grant** with a reason and a number of days; it ends by itself.

## Signing in as a user (support)

**How do I see exactly what a customer sees?** Open the organisation's detail page and choose
*Sign in as…* next to the user.

1. Enter the **reason** (required — the customer can read it in their audit log) and the time
   limit: 15 minutes, 30 minutes (default), 1 hour or 2 hours.
2. You land in that organisation as that user. A **red bar** with a countdown stays on every page.
3. Choose *End session* when you are done; the session also ends at the time limit and when you
   sign out.

While signed in as a user you **cannot**: see or change billing, reveal SINs or bank details,
change the user's password, email or two-factor settings, open practice workspaces or create
organisations, or use the console. Everything you do is recorded in the organisation's audit log
as "*user* — signed in by *you*".

!!! warning "Use it only with the customer's request"
    Sign in as a user only to answer that customer's support request, and say so in the reason.

## Feature flags

**How do I turn a new feature on for a few organisations first?** Console › *Feature flags*.

| Mode | Meaning |
|---|---|
| Off for everyone | The default for a new flag |
| On for everyone | Released |
| By rule | On for the organisations, practices and users you list, plus a stable percentage of all organisations (an organisation never flips between page loads) |

Every change is in the platform audit log and takes effect on the next page load. Delete a flag
once the feature is released for everyone and the code no longer checks it.

## Companion apps { #companion-apps }

**How do I publish a Numo9 app (Numo9 Bank, Numo9 Receipts, Numo9 Commerce)?** Console ›
*Companion apps* (platform owner only; everyone else, organisations included, gets "page not
found"). Only Numo9-owned apps exist here — a manifest with another publisher is refused with
"Only Numo9-owned apps can be registered."

| Task | How |
|---|---|
| Register an app or a new version | Paste its manifest in *Register manifest*; problems are listed by field as you type (scopes, feature keys, French texts, publisher). The version is saved as a **draft**. |
| Make a version live | Open the app → *Versions* → *Approve version*. The previous version is retired with a 30-day deadline: installations that need new permissions see "*App* needs one new permission" until an owner or admin approves; after the deadline they are switched off until they do. |
| Show an app as "Coming soon" | *App status* → Planned. Planned apps (Numo9 Commerce) are never installable. |
| Stop an app now (incident) | Type the reason, then turn on *Kill switch*: every installation's calls are refused on the next request and webhooks wait. Turn it off to restore. A single bad version has its own switch. |
| See who uses it | *Installations* lists the organisations (demo sandboxes marked, and left out of the counts). |

The three first apps are registered by `python manage.py seed_companion_apps` (deploy step).
Engineering detail: [Building a Numo9 companion app](companion-apps.md).

## Background jobs

Console › *Jobs* lists background jobs (imports, exports, payroll calculations, emails) with their
status and errors. Support can see them; platform owners can retry or purge a failed job.

## CRA payroll tables and corporate tax rates

- *CRA payroll tables* — upload the CRA's payroll constants for a new period from the template,
  review the differences and activate them with their effective date (the quarterly update
  procedure is in the [Runbook](../runbook/index.md)).
- *Corporate tax rates* — the federal and provincial rates the corporate tax computation uses.

Background: [Payroll tables and the constants in use](../user-guide/payroll-constants.md).

## Operations screens: monitoring and backups

At go-live the console gains two operations pages:

- **Operations › Monitoring** — status tiles (healthy, degraded, down), top errors, response
  times, queue lag and the list of open incidents. Every alert names the metric, the threshold,
  how long it lasted and the runbook entry to follow.
- **Operations › Backups and restores** — the last backup, the point-in-time-recovery window,
  the next scheduled backup, the last restore drill and how long it took, and the retention
  summary; traffic-light status (OK, overdue, failed).

These pages read the monitoring and backup systems; when one shows red, open the runbook entry it
names. Procedures: [Runbook](../runbook/index.md).

## The UAT sign-off sheet

Before go-live the client tests every component and every gap from the project plan in the **UAT
sign-off sheet** (Console › Go-live). Each row is one acceptance criterion with its test script
and a link to open the screen on staging.

1. Testers filter to *My rows*, run the script and mark **Pass** (with evidence — a screenshot or
   a file) or **Fail** (with a description; a defect is created with the row reference).
2. Failed rows are fixed and re-tested.
3. When every row has passed (or minor defects are agreed), the decision-maker filters *All
   passed* and **signs** the sheet. The signed sheet is exported for the acceptance package.

The cut-over itself is run from the **Cut-over checklist** (Console › Go-live), step by step with
owners, timers and a rollback note per step.
