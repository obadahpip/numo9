# Pay stubs and the payroll register

Every posted pay run gives each employee a **pay stub** (PDF, in the employee's language) and
gives payroll a **payroll register** whose totals equal the posted payroll journal, account by
account. This page covers N-05 (Phase 3).

## Pay stubs

### When stubs are made

Stubs are made **only after a run is posted**. As soon as the posting is saved, a background job
makes one stub per employee (People › Pay runs › the run › **Pay stubs**, or the **Pay stubs**
link on the result card of step 5). Large runs are split into chunks of 50 stubs that the job
workers make in parallel; the screen shows the progress ("Making stubs: 140 of 500 ready").

If a stub fails (for example the PDF service was unavailable), the others are still made and the
screen lists the failure with **Make failed stubs again**. The run stays posted either way.

### What a stub shows

A stub is printed on **Letter paper (8.5 × 11 in) with 0.75 in margins** and shows, in this order:

| Part | Content |
|---|---|
| Header | Employer legal (or trading) name and mailing address, "Pay stub", the run number and the stub **version** |
| Employee | Name, employee number, department, mailing address — never the SIN |
| Pay period | Period, pay date, province of employment |
| Earnings | Each earning with hours and rate when it has them, **this pay** and **year to date**, gross pay |
| Taxable benefits | Non-cash benefits (not part of net pay), this pay and year to date |
| Deductions | Statutory deductions first — CPP, CPP2, QPP, QPP2, EI, QPIP, federal, provincial and Québec income tax — then other deductions; totals |
| Reimbursements | Non-taxable reimbursements paid with the net pay (when any) |
| Take-home pay | Net pay to the cent, direct deposit to the account **masked to its last four digits** (•••• 4521) or "Paid by cheque", year to date |
| Paid by your employer | Employer contributions (CPP, EI, QPIP…), not deducted from the employee |
| Vacation | Balance after this pay in days and hours, vacation pay banked in dollars, accrued this pay |

**Year to date** is the employee's amounts with the same employer in the pay date's tax year: runs
posted or paid with a pay date up to this run's, this run included. A reversed run and its
reversal cancel out and are left out.

The figures are **exactly those of the posted run line** — the stub never recalculates anything,
so a stub, the register and the journal always agree.

### Language

A stub uses the employee's language (English or French) from the employee profile: every label
is translated ("Talon de paie", "Salaire net", "Cumul annuel") and amounts and dates follow the
language (1,892.57 / 1 892,57 $).

### Viewing and downloading

The **Pay stubs** screen lists the employees with net pay, version, language and status. Choose an
employee to see the stub: take-home pay first, each section with its total and year to date (tap a
section to see its items), the vacation balance, **Download PDF**, links to the run line and the
payroll journal, and the stub's versions. Employees see their own current stubs in self-service
(My pay).

### Emailing stubs to employees

As soon as a stub is ready, Numo9 emails it to the employee — **once per stub** — with the PDF
attached, in the **employee's language** (English or French, like the stub) and with a link to the
stub in self-service when the employee has a sign-in. The email goes from your organisation's
**verified sending domain** (Settings › Email) — until a domain is verified it goes from Numo9's
address on your behalf, and replies reach your organisation's email address. An employee without
an email address gets no email; the stub is still in self-service. A re-issued stub is a new
stub, so it is emailed again, saying which version it replaces and why. The **Pay stubs** list
shows when each stub was emailed.

### Re-issuing a stub

When something was corrected after posting (an overtime correction run, a wrong address),
choose the stub and **Re-issue…**, then say why (at least 10 characters). Numo9 makes a **new
version** from the figures as they stand now — a correction run paid on the same day is included
in the year to date — printed with "Re-issued — replaces version 1" and the reason. The new
version becomes the current stub when it's ready; **the previous version is kept** unchanged and
can still be downloaded. Who re-issued it, when and why are kept with each version.

## Payroll register

People › **Payroll register** (also under Reports › Payroll, and the **Payroll register** link on
the result card). Choose a **pay run** (its number, for example 2026-25) or a **range of pay
dates**, optionally a department, and whether to group by department.

- **Rows** are employees (an employee paid by several runs in the range has one row with the
  sums), grouped by department with a subtotal per department ("No department" last).
- **Columns** are hours, every pay item present (earnings, taxable benefits, reimbursements,
  statutory deductions, other deductions, employer contributions), then gross pay, employee
  deductions, net pay and employer contributions.
- The **total** row adds up every employee.
- Only posted runs count (a reversed run and its reversal cancel out).
- **Export** the register as PDF, Excel (XLSX, totals as formulas) or CSV.

Choose an employee to **drill down**: their pay-run lines with links to the run line, the stub
and the **payroll journal**.

### Tie-out to the payroll journal

After every posting Numo9 checks that the register, put on the general ledger accounts the way
payroll posts it, **equals the posted payroll journal for every account** — CPP payable, EI
payable, income tax withheld, other deductions payable, net pay clearing, wages and employer
contributions. The register shows a green "Ties to journal 42" chip, or a red **Fix before
continuing** with the accounts that differ and a table of register, journal and difference per
account. When the check fails, owners, admins and payroll people get an alert (in the app and by
email) naming the accounts and amounts, and the failure is recorded in the audit log.

A difference means something changed after posting — an item edited, a journal line changed, a
GL mapping changed. Review the run before paying the employees or remitting; once fixed, check
again from the register.

## Permissions and product

| Action | Permission | Feature key |
|---|---|---|
| See stubs, the register and the tie-out | `payroll.runs.view` | `payroll.core.read` |
| Make stubs, retry, re-issue, check the tie-out again | `payroll.runs.post` | `payroll.core.write` |

The Employee role never uses these screens: employees read their own stubs in self-service.

## For developers

- Stub data: `numo9.payroll.stub_data` (`assemble`, `assemble_run`, `from_dict`); PDF:
  `numo9.payroll.stub_pdf` (`render_stub_pdf`, `render_many`), template `payroll/stub.html`.
- Generation: `numo9.payroll.stubs` (`prepare`, `start_generation`, `dispatch`, `render_chunk`,
  `finish`, `retry_failed`, `reissue`), Celery tasks in `numo9.payroll.tasks`
  (`numo9.payroll.generate_stubs` job, `render_stub_chunk` chord header, `finish_stub_batch`
  callback); PDFs in A-06 object storage under the organisation's prefix.
- Email (N-05-T05): `numo9.payroll.stub_email` (`email_stub`, `email_batch` — called by
  `stubs.finish`), template `email/pay_stub` (en-CA / fr-CA), message kind `payroll.pay_stub`.
- Self-service (M-06): `/me/pay-stubs` reads `stubs.current_stubs(worker)`; `stubs.stub_link`
  (a signed `stubs.stub_file_url`) is registered as `numo9.people.me_api.register_stub_pdf`.
- Register: K-01 report `payroll_register` (`numo9.payroll.register`); tie-out:
  `numo9.payroll.tieout` (`check`, `run_check`), model `PayrollTieOut`.
- API: `/api/v1/o/<org>/payroll/runs/<id>/stubs`, `/stubs/<id>` (`/pdf`, `/reissue`),
  `/runs/<id>/tieout`, `/reports/register` (OpenAPI).
- Throughput: `backend/tests/test_payroll_stub_jobs.py` measures generation through the chord
  and projects 500 stubs over the workers (`NUMO9_STUBS_PERF_FULL=1` runs all 500).
