# Employees and contractors

People › Employees keeps one record per person the organisation pays — employees and
contractors — with the identity, address, province of employment, SIN and bank details that payroll
needs. HR is part of the **Payroll** product; without it the page explains which package includes
it.

## The list

- **Tabs**: Employees, Contractors, All workers, each with its count.
- **Filters**: status (Draft, Active, On leave, Terminated), province of employment, "Show archived
  workers", and search by name or employee number (`/` jumps to the search box).
- **Columns**: choose and reorder them with **Columns**; save the filters and columns as a
  **view** (e.g. "Ontario hourly") for next time.
- **Export CSV / Excel** downloads the visible columns. **SIN and bank numbers are never
  exported.**
- `N` opens **New employee**; J / K move between rows, Enter opens one.

The SIN column shows only a mask such as `*** *** 286`.

## Adding an employee (about three minutes)

1. **Essentials** — legal first and last name (as on the SIN letter), type, email, province of
   employment, hire date and, if you have it, the SIN. The SIN formats itself as you type
   (`046 454 286`) and is checked against the CRA check digit right away. A temporary SIN (it starts
   with 9) needs its expiry date. Numo9 refuses a SIN another active worker of the organisation
   already has. **Next** saves the person as a **Draft** — you can stop and resume later.
2. **TD1** — until earnings and deductions arrive, everyone starts with the basic personal amount
   (claim code 1).
3. **Bank (optional)** — institution (3 digits), transit (5) and account (7–12). Skip it and the
   employee is paid by cheque; they can add their details in self-service.
4. **Invite to self-service** — sends the employee an invitation with the Employee role.
   **Add employee** makes the record Active.

## The profile

Tabs (keyboard `Alt+1` … `Alt+9`): **Overview** · Job & pay · Tax · Benefits · **Bank** · Leave ·
Documents · Pay history · **Audit**. Job & pay, Tax, Benefits, Leave, Documents and Pay history fill
in as the payroll features arrive.

- **Save** with the button or `Ctrl+S`; **Discard** throws away your changes. Numo9 asks before you
  leave the page with unsaved changes.
- **Province of employment** — it selects the tax tables (Québec adds QPP and QPIP). When someone
  moves, use **Change province from a date**: the history keeps both provinces with their dates,
  so pay runs before the move use the old province.
- **Status** — Activate (draft), Start leave / Back from leave, Terminate (asks the last day of
  work and a reason) and Rehire (a new employment period; the earlier one stays in the history).
- **Archive** removes the person from the list without deleting anything (payroll records are kept
  six years).

## Seeing a SIN or bank account in full

The value is masked. **Reveal** needs the "Reveal a worker's full SIN" (or bank account)
permission — Payroll has it, HR doesn't — and your password if you haven't confirmed it in the
last 5 minutes. The value shows for 60 seconds, then hides again. Every reveal is recorded in the
Audit tab with your name, the time and your IP address.

## Importing workers

**Import…** takes a CSV or Excel file (the export's columns map back on their own; French headers
such as *Prénom*, *NAS*, *Date d'embauche* are recognised).

1. **Review the file (dry run)** — nothing is written. Numo9 suggests a field for each column;
   change any and review again.
2. The report lists every row: **New**, **Update** (with the fields that change), **No change** or
   **Error** with the column and the reason — for example a SIN that fails the check digit.
3. **Import** applies exactly what the review showed.

Rows match existing workers by **External ID**, then **employee number** — never by name — so
importing the same file twice changes nothing. A blank cell keeps the current value; `__CLEAR__`
empties it. Statuses of existing workers and bank details are not changed by an import.

## Departments, positions and the org chart

**People › Departments & positions** keeps the organisation's structure:

- Departments form a tree. Drag a department onto another to move it under it, or use
  **Move <name> to…** from the keyboard. A department can't move under one of its own
  sub-departments. Every move can be undone from the message that appears.
- Each department has a **cost centre**: payroll journal lines carry it, so wages show per
  department in the reports. It defaults to the department's code.
- **Positions** belong to a department, with the budgeted FTE and an optional pay grade range.
- **Archive** a department or position once nobody holds it any more (Undo restores it).

On an employee's **Job & pay** tab, **Position & reporting** shows the current position and
manager. **Change position or manager** sets a new one from a date. The previous position ends the
day before, and the history keeps both. Numo9 refuses a manager who already reports to the employee,
directly or through others. A secondary assignment (for example a project role) can sit next to the
primary one.

**People › Org chart** draws who reports to whom on any date. Zoom with − / + or the wheel, drag to
move around, and search for a person or position. A manager with more than 50 direct reports starts
collapsed — click **Show reports**. **List** shows the same chart as a list that works with the
keyboard and screen readers.
