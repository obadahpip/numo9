# S01 — Platform owner: the console

| | |
|---|---|
| **Audience** | Platform owner (core); platform support |
| **Length** | 35 min, 6 chapters |
| **Before recording** | `manage.py seed_training_org --trainer <trainer> --reset`; sign in as a platform owner with 2FA; browser at 1280 × 800, zoom 110 %; notifications off |
| **Data on screen** | Training organisation and demo organisations only — never a real client |
| **Status** | Script written; recording, captions and chapters pending (T-03-T13) |

## Chapters { #chapters }

| # | Chapter | Start | Screen |
|---|---|---|---|
| 1 | The console and who can open it | 00:00 | `/console` |
| 2 | Packages, products and effective-dated prices | 04:00 | Console › Packages and prices |
| 3 | The founding offer counter | 11:00 | Console › Founding offer |
| 4 | Demo organisations | 15:00 | Console home › Demo organisations |
| 5 | Signing in as a user, and the audit trail it leaves | 19:00 | Console › Organisations › detail |
| 6 | Feature flags, jobs, monitoring and backups | 27:00 | Console › Feature flags, Jobs, Operations |

## Script { #script }

**1 — The console (00:00).** *Say:* "The platform console is where Numo9 staff run the
platform. It opens only for platform staff with two-factor authentication — for anyone else the
address doesn't exist." *Show:* the dark-blue bar; the five metric tiles; choose *Trials* → the
list behind the tile; point out that the count equals the tile.

**2 — Packages and prices (04:00).** *Show:* open a package; the products it contains; add a
price starting on the first of next month (do not save to a real package — use the
"Training package"). *Say:* "Prices are never edited once in force: you add a new price with the
date it starts; subscribers move to it at renewal." Show *Sync with Stripe* (in test mode only)
and promo codes.

**3 — Founding offer (11:00).** *Show:* the counter "x of 1,000 places given", the churn rule and
refund window at the top, the list, *Export CSV*. *Say:* "A place is given on the first payment,
never during a trial, and a number is never given twice." Open *Release* and cancel the dialog
(show the reason rule, don't release).

**4 — Demos (15:00).** *Show:* the demo panel: last activity, purge date, people. *Say:* why
demos never count in metrics. Purge a demo created for the recording.

**5 — Support sign-in (19:00).** *Show:* the training organisation's detail → *Sign in as…* the
training owner; type the reason "Training recording — showing support sign-in"; 15 minutes.
Show the red bar on every page; try *Settings › Subscription* → refused; *End session*. Then open
the training organisation's *Settings › Audit log* and find "Numo9 support signed in as …" with
the reason. *Say:* "The customer can read exactly what you did."

**6 — Flags, jobs, operations (27:00).** *Show:* create flag `training-demo-flag`, set *By
rule* with the training organisation, then delete it. Jobs list with a finished job. Operations ›
Monitoring and Backups: read the tiles and say where each red state leads (runbook).

## Checks before publishing { #checks }

- No real customer name, email or amount visible in any frame.
- The flag and demo created for the recording are deleted afterwards.
- Captions reviewed against the chapter list; chapter start times match the video.
