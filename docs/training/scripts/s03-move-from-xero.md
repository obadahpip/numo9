# S03 — Move from Xero

| | |
|---|---|
| **Audience** | Practice admin, accountant (core); platform owner, org owner (optional) |
| **Length** | 30 min, 5 chapters |
| **Before recording** | A **new empty** organisation in the training practice; the importer's REFINED-style fixture export files (`fixtures/xero/refined/`, synthetic) on the desktop |
| **Status** | Script written; recording, captions and chapters pending (T-03-T13) |

!!! note "Our own words"
    Show Numo9's screens only. Explain where each export comes from in words written for Numo9 —
    no screenshots of the other product.

## Chapters { #chapters }

| # | Chapter | Start | Screen |
|---|---|---|---|
| 1 | Conversion date and the files you need | 00:00 | Settings › Data › Move to Numo9, step 1 |
| 2 | Checking the files | 05:00 | Step 2 |
| 3 | Reviewing the mappings | 09:00 | Step 3 (accounts, tax codes, contacts, items, assets) |
| 4 | Dry run, import and the difference | 18:00 | Steps 4–5, reconciliation |
| 5 | Exceptions and finalising | 25:00 | Exceptions, step 6 |

## Script { #script }

**1 — Start (00:00).** *Show:* the empty home card "Coming from Xero?"; choose the conversion
date (start of the fiscal year); the checklist of exports. *Say:* "Nothing reaches your books until
you've seen the dry run."

**2 — Files (05:00).** *Show:* drop all files at once; each card shows its detected type, rows,
encoding and date format; open the preview of the trial balance.

**3 — Mappings (09:00).** *Show:* the *Accounts* tab — a suggested type change with its reason
(Inventory), a GIFI suggestion; *Accept all safe suggestions*; the 820 split handled one by one.
*Tax codes* tab: an old rate ending on its date. *Contacts*: a duplicate pair → *Merge*.
Keyboard: `Enter` accept, `E` edit, `S` skip.

**4 — Dry run and import (18:00).** *Show:* the dry-run report (creates, updates, skips, 0
rejects); *Import*; progress; the reconciliation screen with **Difference 0.00**; open a month in
the strip. Then show the seeded 0.01 rounding case on the second fixture: *Explain this
difference* → account → month → rows.

**5 — Finalise (25:00).** *Show:* the exceptions found on import with draft fixes; *Finalise* —
type FINALISE; lock dates set at the conversion date. *Say:* "Until you finalise, undo removes
everything the import did. After, you correct with journals."

## Checks before publishing { #checks }

- Fixture data only; the difference shown is 0.00 before finalising.
