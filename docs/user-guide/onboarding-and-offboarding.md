# Onboarding and offboarding

Numo9 gives every new hire and every departure a **checklist**, so nothing is forgotten: paperwork,
TD1, direct deposit, access, final pay and the Record of Employment.

## Checklist templates

Each organisation starts with two templates, created the first time someone is hired or leaves:

| Template | Tasks (owner · due) |
|---|---|
| **Standard onboarding** — from the hire date | Signed offer letter on file (HR · day 0, required) · SIN and home address on file (Payroll · day 0, required) · TD1 and provincial TD1 captured (Payroll · +4, required) · Direct deposit: verify the void cheque (Payroll · +4) · Policy acknowledgements (Employee · +7) · Workstation and system access (Manager · +7) · Workplace health and safety orientation (Manager · +11, required) · First-week plan agreed (Manager · +4) · Self-service invitation accepted (Employee · +4) · Probation review booked (HR · +88) |
| **Standard offboarding** — from the last day of work | Exit interview (HR · −3) · Resignation or termination letter on file (HR · 0, required) · Equipment returned (Manager · 0) · System access revoked (IT · 0, required) · Benefits ended and continuation notice sent (HR · 0) · Record of Employment data prepared (Payroll · +5, required) · Final pay posted (off-cycle run) (Payroll · +7, required) · Vacation balance paid out (Payroll · +7, required) · Forwarding address for tax slips confirmed (HR · 0) |

Due dates are calendar days from the hire date or the last day (negative = before). Adapt the
templates to your organisation: rename them, add or remove tasks, change owners, offsets and what
is required. One template of each kind is the **default**. Changing a template never changes
checklists already created. Numo9 never recreates a default template you deleted.

## When checklists appear

- **Hire** — activating a draft employee, or rehiring a former one, creates the onboarding
  checklist from the hire (or rehire) date.
- **Termination** — terminating an employee creates the offboarding checklist from the last day.

Each event creates one checklist, even if it is triggered twice. Workers imported as already
active are existing staff: they get no onboarding checklist.

## Working through a checklist

Each task shows its owner, due date and status in words — **Open**, **Done**, **Skipped** — and
whether it is **required**. Complete a task (optionally with a note) or skip it (a note is
required; required tasks can't be skipped). A task can be reopened. The checklist is **complete**
when every required task is done; progress reads "Tasks complete: 7 of 10." Every change is in the
audit log with who did it and the note.

## Direct deposit

1. The employee (in self-service) or HR enters the **institution** (3 digits), **transit** (5) and
   **account** (7–12) numbers and attaches a photo or PDF of a **void cheque** or bank letter. The
   numbers are encrypted at once; screens show only `•••• 4521`.
2. The submission waits as **Pending verification**; the employee's current details don't change.
   A new submission replaces a pending one.
3. **Someone other than the person who entered the details** compares them with the void cheque
   and verifies them (or rejects them with a reason the employee sees). On verification the
   employee is paid by direct deposit and the onboarding task "Direct deposit: verify the void
   cheque" is completed.

The profile shows the direct-deposit status: none, pending, verified, or **unverified** (details
entered without a verified submission). The audit log records each step, never the numbers.

## TD1 — personal tax credits

Every employee hands in two forms each year: the **federal TD1** and the one of their province or
territory of employment (**TD1ON**, **TD1BC** …; in Quebec, Revenu Québec's **TP-1015.3**).
Numo9 stores what they claim — not only a scan:

- the **total claim amount** (and the form's lines, which must add up to it), the **additional
  tax** to deduct on every pay, and the boxes **more than one employer or payer** and
  **non-resident** (the claim on the form is then 0), **income below the total claim** (exempt:
  no income tax), **prescribed northern zone** (TD1-IN);
- the **claim code**, worked out from the claim-code table of the payroll tables in force (the
  CRA edition loaded by the Platform Owner — data, never code): code 0 for a claim of 0, 1 for the
  basic personal amount, and so on; **E** when exempt; **X** when the claim is above the table
  (the amount itself is then used). The January and July editions each use their own table;
- the **signed form** (PDF or photo, virus-scanned), attached to the record.

A form handed in mid-year applies from the date entered; earlier forms stay as they were. When
both forms of the year are on file, the onboarding task "TD1 and provincial TD1 captured" is
completed.

**TD1 missing.** Without a form, payroll uses the **basic personal amount** of the payroll tables
(federal and provincial — claim code 1) and warns: "Luc Tremblay has no 2026 TD1ON. The basic
personal amount is used until one is entered." The warning appears in the pay-run pre-flight (and
on the profile with the TD1 screen); it never blocks the run. A worker who moves to another province needs that
province's form from the move. Contractors paid without withholding need no TD1.

## Offboarding wizard

On the employee's profile, the **Onboarding** tab links to **Offboard…**
(`/o/<org>/people/employees/<id>/offboarding`). Five steps:

1. **Last day and reason** — the last day of work (it becomes the termination date) and the
   reason for the Record of Employment (Service Canada code: A00 shortage of work, E00 quit, M00
   dismissal…; K00 "Other" needs a note).
2. **Final pay** — the off-cycle termination run that will be created as a draft, with the pay date
   of the employee's pay schedule (change it if needed), the vacation pay balance it pays out
   (required by employment standards — "Vacation pay on termination", the balance plus the run's own
   accrual), and optional severance pay or pay in lieu of notice. Regular earnings up to the last day
   stay in the regular run of that pay period (prorated), so nothing is paid twice. A **Review** note
   appears when a timesheet has hours after the last day.
3. **Access and equipment** — tick "System access revoked" and "Equipment returned" when done now
   (the checklist tasks are completed with the note "Confirmed in the offboarding wizard"). Self-service
   ends **90 days after the last day**; tax slips stay in the employee's documents.
4. **ROE and documents** — start the Record of Employment draft (on by default) with the reason of
   step 1; its blocks are prefilled from HR and the pay history ([ROE guide](roe.md)). An ROE already
   in progress is kept.
5. **Review** — what completing creates; **Complete offboarding**.

Completing terminates the employee (status, closed employment period, audit event
`people.worker.offboarded` with the last day and the reason code), creates the offboarding checklist
at once, the final-pay run draft and the ROE draft, and links to them. Payroll then calculates,
approves and posts the run as usual. Doing it again keeps the same run (severance and pay in lieu
replaced) and the same ROE; another last day is refused (rehire first). People without the payroll
permissions (HR role) still terminate and get the checklist — the final pay and ROE are left to
Payroll and the answer says so. Contractors get neither a pay run nor an ROE. Offboarding is complete
when the final pay is posted and the ROE data prepared (the checklist's required tasks).

## For developers

- Models: `ChecklistTemplate`, `ChecklistTask`, `WorkerChecklist`, `WorkerChecklistItem`,
  `DirectDepositSubmission`, `TD1Claim` — see the [data dictionary](../reference/data-dictionary.md#people-onboarding).
- Services: `numo9.people.checklists` (`ensure_default_templates`, `default_template`,
  `instantiate`, `complete_item`, `skip_item`, `reopen_item`, `progress`, `overdue`),
  `numo9.people.direct_deposit` (`submit`, `attach_document`, `verify`, `reject`, `status`,
  `masked`), `numo9.people.checklist_copy` (translated seeded texts, accessible progress and row
  labels).
- Signals `numo9.people.signals.worker_hired` / `worker_terminated` (sent by
  `numo9.people.lifecycle`) start the job `numo9.people.instantiate_checklist` (A-08, idempotency
  key `<worker>:<kind>:<anchor date>`). Pay runs (N-02) and ROE (N-09) complete the offboarding
  tasks `final_pay`, `vacation_payout` and `roe`.
- **TD1 seam for payroll** (`numo9.people.td1`) — the pay-run pre-flight (N-02-T06) and the
  statutory engine (N-04) call only these:
  - `missing_td1(workers, pay_date)` → `[TD1Missing(worker, tax_year, forms, message, code=
    "people.td1.missing")]` — one pre-flight **warning** per worker without the federal form or
    the form of their province of employment on the pay date (contractor treatment excluded; no
    payroll edition needed);
  - `has_td1(worker, pay_date)` / `forms_missing(worker, pay_date)` → the same check for one
    worker (`("TD1", "TD1ON")`);
  - `claim_for(worker, pay_date)` → `TD1ForPay`: `federal` / `provincial` (`ClaimForPay`: form
    name, `code`, `tc` — the claim amount to use —, total, `defaulted`, `exempt`, the form),
    `province`, `additional_tax`, `prescribed_zone`, the edition, and `missing` / `td1_missing`.
    A missing form is replaced by the edition's basic personal amount (BPAF / provincial BPA).
    Raises `PayrollError` when no edition of the pay date's tax year is in force;
  - `resolve(total, jurisdiction, day, exempt=False)` / `resolve_code(total, table)` — the
    claim-code rule (M-04-T05); `capture`, `attach_signed_form`, `signed_forms`, `claims_of` —
    recording forms (M-04-T04).
- **Offboarding wizard** (M-04-T09): `numo9.people.offboarding` — `complete(worker, Plan, user)`,
  `preview(worker, last_day)`, `self_service_ends_on(worker)` / `self_service_allowed(worker, day)`
  (seam for self-service, M-06: last day + `SELF_SERVICE_DAYS` = 90); API `offboarding` (GET state,
  POST complete) and `offboarding/preview?worker=&last_day=`.
- **API** (M-04-T10, `numo9.people.onboarding_api`, under `/api/v1/o/<org>/people/`):
  `checklists` (`worker`, `kind`, `status`), `checklists/<id>` (items in words, progress and its
  sentence, `my_roles` for "Mine"), `checklists/<id>/items/<code>` (`complete` / `skip` /
  `reopen` with a note); `td1?worker=&tax_year=` (forms needed and missing, helper lines with
  guidance — `numo9.people.td1_lines` —, the edition's basic personal amounts), `td1` (capture,
  source HR), `td1/preview` (live claim code), `td1/<id>`, `td1/<id>/signed-forms`;
  `direct-deposit?worker=` (status, masked submissions — never a number), `direct-deposit`
  (entered by HR), `direct-deposit/<id>/documents` / `verify` / `reject`; `offboarding?worker=`.
  Feature `payroll.hr_core.read` / `.write`; permissions `hr.worker.view` / `.edit`.
- **Screens** (`frontend/src/people/onboarding`): the profile's **Onboarding** tab (checklist with
  progress, filters All / Mine / Overdue, Complete… / Skip… with a note, Reopen — M-04-T11) and the
  **Tax** tab's TD1 helper (each line with guidance, total and claim code as you type, flags,
  additional tax, signed-copy upload — M-04-T12).
