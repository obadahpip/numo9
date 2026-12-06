# Statutory holidays and vacation pay

Numo9 adds **statutory holiday pay** and **vacation pay** to your pay runs from the rules of each
province (and the *Canada Labour Code* for federally regulated employers). The rules and their
sources: [Vacation and statutory holiday pay rules](../payroll/stat-holiday-and-vacation-rules.md).

## The holiday calendar

People › Payroll settings › **Statutory holidays** (`/o/<organisation>/payroll/settings/holidays`).

- Pick the **province or territory** (or Federal) and the **year**. The chip says where the
  calendar comes from and whether your accountant's client has confirmed it.
- Each holiday shows its **date** and the **day off**: a holiday on a Saturday or Sunday moves to
  the next working day (Boxing Day, Sat Dec 26, 2026 → Mon Dec 28). Leave and pay runs count the
  day off.
- **Add organisation holiday** — a day you give on top of the statutory ones (a civic holiday,
  your founding day): name, date, day off, and a **reason** (required; it goes to the audit log).
- **Hide for us** — a statutory holiday you don't observe (a Quebec employer who gives Easter
  Monday instead of Good Friday hides Good Friday and adds Easter Monday). A reason is required.
  Hidden days are listed under the table with **Show again**.
- A year that has no calendar yet says so ("No 2028 calendar yet"): pay runs never treat it as a
  year without holidays.

Your changes apply to your organisation only. You need *payroll.holidays.manage* to change the
calendar (the Payroll role, owners and admins have it); others see it read-only.

## In a pay run: "Statutory holidays in this period"

On step 2 (**Hours & earnings**) of a pay run whose period holds a statutory holiday, the panel
lists:

- the holidays of the period with their day off and provinces;
- each employee: **✓ Eligible** / **✕ Not eligible** / **⏳ Waiting for the first day after**
  with the reason (e.g. "Absent without reason on Sep 4, the last scheduled day before"), the
  **formula** from the province's rule with its arithmetic ("3,600.00 ÷ 20 = 180.00"), the
  **holiday pay** (salaried employees: "In salary" — their salary already pays the day off), the
  **hours worked** on the holiday and the **premium**;
- the totals, and an amber **Review** note while the province's rule is not yet confirmed (you
  can still calculate).

Numo9 assumes each employee worked their scheduled days (Monday to Friday) except approved
leave. On a draft or calculated run you record the exceptions per employee and holiday:

- **Worked (h)** — hours worked on the holiday (premium pay: 1.5 × in most provinces);
- **Substitute day instead of premium** — where the province allows it: straight time now, and
  the holiday pay on the substitute day off;
- **Absent without reason (dates)** — e.g. the last scheduled day before the holiday.

Saving marks the run as changed: **Recalculate** (Ctrl+Enter) updates the stub lines
**Statutory holiday pay** and **Holiday premium**.

## Vacation pay

Vacation pay follows the employee's vacation **leave policy** (People › Leave, see
[Leave policies](leave-policies.md)): the percentage for their years of service (Ontario 4 %, 6 %
from 5 years…) of their **vacationable earnings** (wages, overtime, commission, statutory holiday
pay — not a discretionary bonus).

Choose how it is paid on the policy (**Vacation pay**):

- **Accrue and pay when vacation is taken** (default) — every posted pay run adds the vacation pay
  to the employee's balance (in dollars and hours). When the employee takes approved vacation, the
  pay run pays their share of the balance for those days ("Vacation pay for 3 days taken"). A
  salaried employee keeps their salary during vacation; only any amount above it is added.
- **Pay with every pay** — the vacation pay is on every pay stub ("Vacation pay 4 % of
  2,615.38"); the dollar balance stays at zero, vacation time still accrues.

Whatever the choice, **on termination** (a termination run, or the regular run in which the
termination date falls) the balance left is paid: "Vacation pay on termination".

Balances are on the employee's **Leave** tab. Reversing a posted pay run reverses its vacation
entries too.
