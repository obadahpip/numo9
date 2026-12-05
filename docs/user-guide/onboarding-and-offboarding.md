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

## Coming next

The TD1 records with claim codes and the "TD1 missing" warning, the offboarding wizard (last day,
ROE reason, final-pay run draft, vacation payout, end of self-service access), the checklist,
TD1 and direct-deposit screens and their API arrive with the next M-04 tasks; pay runs (N-02)
complete the final-pay tasks.

## For developers

- Models: `ChecklistTemplate`, `ChecklistTask`, `WorkerChecklist`, `WorkerChecklistItem`,
  `DirectDepositSubmission` — see the [data dictionary](../reference/data-dictionary.md#people-onboarding).
- Services: `numo9.people.checklists` (`ensure_default_templates`, `default_template`,
  `instantiate`, `complete_item`, `skip_item`, `reopen_item`, `progress`, `overdue`),
  `numo9.people.direct_deposit` (`submit`, `attach_document`, `verify`, `reject`, `status`,
  `masked`), `numo9.people.checklist_copy` (translated seeded texts, accessible progress and row
  labels).
- Signals `numo9.people.signals.worker_hired` / `worker_terminated` (sent by
  `numo9.people.lifecycle`) start the job `numo9.people.instantiate_checklist` (A-08, idempotency
  key `<worker>:<kind>:<anchor date>`). Pay runs (N-02) and ROE (N-09) complete the offboarding
  tasks `final_pay`, `vacation_payout` and `roe`.
