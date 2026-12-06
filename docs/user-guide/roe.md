# Records of Employment (ROE)

When an employee's insurable earnings stop — they leave, are laid off, or have 7 days or more
without pay — the employer issues a **Record of Employment** to Service Canada. Employment
Insurance uses it to decide a claim. Numo9 prepares the ROE data block by block, checks it, and
exports it for **ROE Web**. You submit it in ROE Web yourself, then record the serial number
Service Canada gives it. Numo9 never files an ROE on your behalf.

Payroll › **Records of Employment** (`/o/<org>/payroll/roe`) lists every ROE with its
status, due date, serial number and what still needs fixing. The blocks, codes and pay-period
rules behind it are on [Record of Employment (ROE) data](../payroll/roe.md).

## When is an ROE due?

An ROE in ROE Web is due within **5 calendar days after the end of the pay period** in which the
earnings stopped (block 12, the final pay period ending date). Numo9 shows the due date on the
list and on the form, and reminds the organisation's owners, admins and payroll members:

- **ROE due** — from the day after the earnings stopped (the last day for which paid, or the
  termination date when no ROE has been started yet), while the ROE isn't recorded as submitted;
- **ROE overdue** — the day after the due date.

Each reminder is sent once, in the app and by email according to each person's notification
preferences (category Reminders), and opens the ROE — or the new-ROE form for that employee.
Terminations older than 45 days are not chased.

## Start an ROE

From the list, choose the employee in **Start an ROE** (terminated employees are listed) and select
**Start ROE**. The offboarding task "Record of Employment data prepared" opens the same form
(`/o/<org>/payroll/roe/new?worker=<id>`).

The form arrives **prefilled**, and says where each block came from:

| Block | Prefilled from |
|---|---|
| 3 Payroll reference | the employee number |
| 6 Pay period type | the employee's pay schedule (weekly, bi-weekly, semi-monthly, monthly) |
| 10 First day worked | the hire date — or the day after the last day paid of the employee's previous submitted ROE (rehire) |
| 6, 11, 12 Pay period type, last day paid, final pay period end | the pay runs: the last day paid in the latest regular run and the end of its pay period (without pay runs: the pay schedule and the termination date) |
| 15A, 15B, 15C Insurable hours and earnings | the pay runs — each pay period's insurable earnings back from the final pay period, as many periods as the pay-period type requires (bi-weekly 27, weekly 53…), 0.00 for a period without earnings; total earnings of the last 14 / 27 / 13 / 7 periods; insurable hours |
| 13 Occupation | the employee's primary position |
| 16 Contact | your name and the organisation's telephone |
| 17A, 17B, 17C Vacation pay, statutory holiday pay, other monies | the final pay: vacation pay on termination (code 2), holiday pay for holidays after the last day paid (with their dates), severance (E00), pay in lieu of notice (Y00), retiring allowance (R00)… — these amounts are not counted again in 15B / 15C |
| 20 Language | the employee's language |

Choose the **reason for issuing** (block 16 — for example A00 Shortage of work, E00 Quit, M00
Dismissal; K00 Other needs a comment) and select **Create ROE**.

Blocks 15A–15C come from posted (or approved) pay runs: a pay run still in draft isn't read, so
calculate and approve the final pay first. Every value stays editable on the form. How each block
is worked out: [ROE blocks and lookback](../payroll/roe.md#auto-fill-from-payroll-history-n-09-t03).

## Complete the blocks

The ROE form groups the blocks in sections — identification, employer, employee, pay period and
dates, insurable hours and earnings, reason, final pay. Each section has a **validation chip**:

- ✓ **Complete** — nothing to do;
- ⚠ **Review** — worth a look, never blocking (no occupation, first day before the hire date…);
- ✕ **Fix** — must be corrected before the ROE can be marked ready or exported.

Under the chip, each message names its block, the cause and the fix, for example "Block 15C ·
Pay periods 4, 5 are missing. Report every pay period in order — a period without earnings as
0.00."

- **Employer and employee blocks** (4, 5, 7, 8, 9) are read from Settings (legal name, mailing
  address, the RP payroll account) and from the employee's profile, so a correction there is used
  by the next export. The SIN is always masked on screen.
- **15C — insurable earnings by pay period**: pay period 1 is the final pay period. Report every
  pay period back to the first day worked, up to the count for the pay period type (27 bi-weekly,
  53 weekly, 25 semi-monthly, 13 monthly); a period without earnings is 0.00.
- **15B — total insurable earnings** is worked out when you save: the sum of the last 14 bi-weekly
  pay periods (27 weekly, 13 semi-monthly, 7 monthly).
- **17A / 17B / 17C / 19**: vacation pay (code 3 needs the vacation's dates), statutory holidays
  after the last day paid, other monies (severance E00, pay in lieu of notice Y00…), and paid
  leave or wage-loss payments after the last day paid (per day or per week).

**Save** keeps the blocks, the pay periods and the lines together and refreshes the validation.

## Ready, export, submit

1. **Mark ready** once every section is ✓ or ⚠. A ready ROE can't be edited; **Back to draft** to
   change it again.
2. **Export for ROE Web (XML)** downloads the file to upload in ROE Web (bulk upload). From the
   list you can select several complete ROEs and **Export selected for ROE Web** in one file. The
   file holds the employee's full SIN, so it needs the *Download the ROE Web file* permission.
   **Download summary (PDF)** gives a printable record of the same data, with the SIN masked —
   it is not the ROE itself.
3. Submit the ROE in ROE Web, then **Record submission…** with the serial number Service Canada
   gave it (W or M followed by 8 digits). The ROE becomes **Submitted** and can't change again.

## Correct a submitted ROE

Select **Start amended ROE** on a submitted ROE. Numo9 copies its blocks, pay periods and lines
into a new draft whose block 2 carries the serial number of the ROE it amends. Correct it, mark it
ready, export it and record its own serial number: the original becomes **Amended**. Only one
amended ROE can be in progress at a time.

## Permissions and products

| Permission | Lets you |
|---|---|
| See Records of Employment (`payroll.roe.view`) | see the list, the form, the validation and the summary PDF |
| Prepare Records of Employment (`payroll.roe.manage`) | start, edit, mark ready, record the submission, amend |
| Download the ROE Web file (`payroll.roe.generate`) | download the XML (full SINs) — not given to read-only roles |

The Payroll role and the practice Payroll specialist have all three. Records of Employment are
part of the Payroll product (feature keys `payroll.core.read` / `payroll.core.write`).

## For developers

- Validation: `numo9.roe.validation` (`validate`, `require_valid`; limits in the `validation`
  section of `numo9/roe/data/roe_reference.json`).
- Export: `numo9.roe.export` interprets the layout `numo9/roe/data/roe_web_xml.json` — a ROE Web
  layout change is a data change. Summary PDF: `numo9.roe.pdf` (A-10 pipeline).
- Workflow and reminders: `numo9.roe.workflow`, `numo9.roe.reminders` (job `numo9.roe.daily`,
  hourly), seam `INTERRUPTION_SOURCES` for unpaid leave.
- Prefill: `numo9.roe.prefill`; auto-fill from pay runs `numo9.roe.autofill` (N-09-T03, a
  `PREFILL_PROVIDERS` provider; seam `SEPARATION_PROVIDERS`); block 17 from the final pay
  `numo9.roe.final_pay` (N-09-T04; item codes → ROE codes in the `final_pay` data section).
- API: `/api/v1/o/<org>/payroll/roe/` (`numo9.roe.api`).
