# Depreciation runs and the continuity report

A **depreciation run** posts the amortization of every registered fixed asset up to a month end as
**one journal in the accounting book**. The **continuity report** then rolls cost and accumulated
amortization forward and shows that the register ties to the general ledger. Open them from
**Fixed assets → Depreciation runs** (`/o/<org>/accounting/fixed-assets/depreciation-runs`) and **Fixed assets →
Continuity report** (`/o/<org>/accounting/fixed-assets/continuity`). The register itself — assets, asset types and
their accounts — is described in the asset register guide (I-01). The CCA claim (tax book) is a
separate step (I-03): a run never touches the tax book.

You need the permission **Preview, post and roll back depreciation runs** (`assets.depreciate`:
practice admins, accountants, owners, admins and accountant delegates have it) to preview, post or
roll back a run; reviewers and read-only staff see the runs and the report.

## Running depreciation

1. **Choose the period end.** A month end — Numo9 proposes the last one. A period end after the
   current month is refused, and so is one on or before the **GL lock date** ("GL locked to
   30 Jun 2026: …"): move the lock or choose a later month.
2. **Check the preview.** Every registered asset's charge, worked out from its own settings, with
   the totals by asset type and the two accounts each type posts to (amortization expense /
   accumulated amortization). Nothing is posted yet. Search the per-asset list by number or name,
   or filter it by asset type; it stays fast with thousands of assets.
3. **Post.** One click posts one journal dated the period end — journal type *Depreciation*,
   accounting book only — with, for each asset type, one debit to its amortization expense
   account and one credit to its accumulated amortization account. The success line links the
   journal. The journal always equals the preview, and the preview equals the sum of the
   assets' schedules.

**One run per period.** A second post of the same month end — a double click, a colleague at the
same moment, the monthly auto-run — answers "already posted (journal …)": never two journals.
Runs go forward in time: to change an earlier month, roll back the later runs first.

### Catch-up months

Each asset continues from the month after the last run that charged it. An asset registered late
— in service in August, first run in November — is charged August to November in the November
run (the preview badges it **Catch-up**); a run after a gap of several months charges every
month of the gap, month by month, exactly as monthly runs would have.

## How the charge is worked out

| Method | Charge | Notes |
|---|---|---|
| Straight-line | (cost − residual value) × months / useful life in months | Rounding is absorbed by the next month: twelve monthly runs equal one annual amount to the cent, and the last month of the life charges whatever is left, so the total is exactly cost − residual. |
| Declining balance | net book value at the start of the fiscal year × rate × months / 12 | The year's amount is spread over its months without compounding inside the year; the year's last month absorbs the rounding. |

- **First month** — *full month*: the in-service month counts in full (in service 20 July → July
  is charged); *half month*: in service on the 1st to the 15th counts that month, after the 15th
  starts the next month. A declining-balance first year is pro-rated by its months (in service in
  April with a calendar year: 9/12 of the rate).
- **Never below the residual value** — the charge stops when the book value reaches it.
- **Assets bought before the register's start date** (the conversion date) start from their
  opening accumulated amortization on that date; earlier months are not charged again.
- **Changing an asset's method, life or rate** is prospective: the amount still to amortize is
  spread over what is left; posted runs are not recalculated.

## Rolling back a run

Only the **latest** posted run can be rolled back, only while its period end is after the GL lock
date, and only with a **reason** (10 characters at least). **Roll back…** on the run reverses its
journal with a new journal dated the same day (the original is never edited or deleted). Book
values go back to what they were before the run, and the period can be run again. The audit log
keeps who rolled the run back, when, both journals and the reason.

## The monthly auto-run

**Post last month's run automatically each month** is **off** by default. Turned on, Numo9 posts the
run to the last month end once the organisation's own date reaches the new month — exactly once
per period, however many times the scheduler fires or a worker restarts. When a person has already
posted the period, the auto-run leaves it alone. A period it can't post (a lock date, nothing to
depreciate) is left for you to post from the wizard; a period you rolled back is not posted again
by itself.

## The continuity report

For the dates you choose (by default the start of the fiscal year to the last month end):

| Cost | Accumulated amortization |
|---|---|
| Opening cost — assets bought before the From date | Opening accumulated — conversion opening amounts plus runs before the From date |
| Additions — assets bought in the period | Charge — runs whose period end is in the period |
| Disposals | Disposals |
| Closing cost = opening + additions − disposals | Closing accumulated = opening + charge − disposals |

The net book value is closing cost − closing accumulated. Each asset type opens to its assets.
Rolled-back runs are left out (their journal and its reversal cancel out in the GL).

**Ties to the GL.** Under the table, Numo9 compares the closing cost and closing accumulated
amortization with the balances of each asset type's cost and accumulated-amortization accounts at
the To date: ✓ when they are equal, ✕ with the difference and **Show what differs** (the register
↔ GL reconciliation, with the journal lines that explain the gap) when they aren't.

**PDF and XLSX** come from the report engine (**Reports → Fixed asset continuity**) for the same
dates: the same rows and totals as the screen; in the XLSX the totals are formulas over the rows.

Disposals of assets arrive with asset disposals (I-05); until then the disposal columns show 0.00.
