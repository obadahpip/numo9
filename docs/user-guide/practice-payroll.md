# Running payroll for client organisations (practice)

An accounting practice can run payroll for the organisations it serves. A member of the practice
with the **Payroll specialist** role works inside each client organisation assigned to them — and
only those. This page covers N-10 (Phase 3).

## Who can run payroll for a client

A practice member reaches a client organisation's payroll when **all** of these are true:

1. the organisation is **actively assigned** to the practice (Practice › Directory);
2. the member is one of that assignment's **assigned staff**, or is assigned — with a role — to a
   **practice group** that holds the organisation (Practice › Groups & tags); practice admins reach
   every organisation the practice serves;
3. the member is not suspended;
4. the organisation's package includes **Payroll**.

Take any of these away — deactivate the assignment, take the person off the assigned staff, take
the organisation out of the group, suspend the person — and the organisation's payroll and HR
pages answer "not found" on the very next request. Nothing is cached between requests.

## What a payroll specialist may do in an organisation

By default a practice payroll specialist can, in each organisation assigned to them:

- prepare pay runs (create, enter hours and earnings, calculate, submit for approval);
- post approved runs, mark them paid, download the direct-deposit file;
- manage pay schedules, pay items and benefits;
- maintain employees and contractors, leave and HR records;
- work with remittances, year-end slips and Records of Employment;
- reveal a worker's full bank account number (password confirmed, logged).

Two things are **off until the organisation grants them**:

| Permission | Why it is off by default |
|---|---|
| Approve pay runs | The organisation's owner remains the approver unless the organisation delegates approval to the practice. |
| Reveal a worker's full SIN | The organisation decides whether its practice may see social insurance numbers. |

### Changing it (organisation owners and admins)

The organisation's **owners and admins** decide what the practice's payroll specialists may do
(Settings › Payroll › Practice payroll access; API `GET / PUT /api/v1/o/<org>/payroll/practice-access`):
grant approval or SIN reveal, or withhold any other payroll or HR permission. Practice staff —
practice admins included — can't change it: only the organisation grants its own data to its
practice. The change applies on the specialists' next request and is recorded in the audit log.

The setting only affects the practice's Payroll specialist role. People who are members of the
organisation, practice admins and other roles keep their own permissions.

### Approval limits still apply

When approval is delegated, the specialist still needs a **pay-run approval limit** — on the
Payroll specialist role or on the person — in Settings › Approval limits. The lowest limit that
applies wins; without a limit there is no approval; nobody approves a run they prepared. Over the
limit, the run is sent to the people who may approve it — never to a specialist the organisation
hasn't delegated approval to.

## The practice Payroll page

Practice › **Payroll** (`/p/<practice>/payroll`) lists the organisations you run payroll for,
most urgent first:

| Column | What it shows |
|---|---|
| Organisation | The client; open off-cycle runs (bonus, termination, correction) under the name |
| Pay schedule | The schedule whose next pay is the most urgent |
| Next pay date | The pay date, with "2 days late" or "in 9 days" |
| Run | The regular run of that period and its status, or "Not started" |
| Status | **Overdue** (pay date passed, run not posted), **Awaiting approval**, **Due in n days** (within 14 days), **Upcoming**, **No pay schedule** — in words and with an icon, never colour alone |
| Remittance due | The next source-deduction remittance due within 14 days or overdue, with its amount |
| Action | **Run payroll**, **Continue run** / **Open run**, or **Set up a pay schedule** |

The figures at the top (payroll due in 14 days, overdue, awaiting approval, remittances due) and
the filter chips narrow the list; the filter is kept in the address, so a filtered list can be
shared. Practice admins switch between **My organisations** and **All practice**.

A pay date counts as overdue only from the day the schedule was created (an organisation that
starts payroll mid-year doesn't owe the earlier periods), looking back 31 days.

### Running payroll from the list

Every action opens the **organisation itself** — the same pay-run wizard the organisation's own
payroll officer uses:

- **Run payroll** opens People › Pay runs › New pay run with the due schedule and period already
  chosen;
- **Continue run** / **Open run** opens the existing run at its step;
- **Set up a pay schedule** opens the organisation's payroll settings.

The organisation switcher at the top shows which organisation is active ("Birch Holdings Inc.
via Northfield CPA LLP"); there is no extra banner.

## Practice home tile

Payroll specialists see a **Payroll due / remittances due** card on the practice home: the number
of their organisations with a pay date in the next 14 days (or overdue) or a remittance due, each
organisation counted once, split into "payroll due" and "remittances due". **Open payroll** opens
the Payroll page filtered on exactly those organisations ("Needs attention").

## "On behalf of" the practice

Everything a practice member does inside a client organisation is recorded **on behalf of their
practice**:

- the audit log shows "Priya Nair (priya@northfieldcpa.ca) — on behalf of Northfield CPA LLP" and
  the practice (`actor.on_behalf_of` in the audit API);
- a pay run's approval history marks each step taken for the practice ("Submitted by Priya Nair ·
  on behalf of Northfield CPA LLP").

People who are members of the organisation act as themselves. A person working for two practices
that both serve the organisation is recorded for the practice they act through (the practice
chosen in the organisation switcher, sent as `X-Numo9-Practice`).

## Limits of this version

- The settings screen for practice payroll access is designed (wireframe 512) but not built yet:
  owners change the setting through the API.
- The practice Payroll page reads each organisation in turn; for a practice admin looking at
  thousands of clients with Payroll it is slower than the practice home, which shows the tile to
  payroll specialists only.
