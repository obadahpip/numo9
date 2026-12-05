# Leave policies: configuration guide

People › Leave keeps every employee's leave — vacation, sick leave, personal leave, bereavement,
family responsibility leave, unpaid leave and statutory holidays — as **balances that grow by
rule and shrink with approved requests**. This guide explains how to set up the organisation's
leave policies so the balances follow the employment-standards rules of each province (and of the
*Canada Labour Code* for federally regulated employers), and what Numo9 does with them all year.

Numo9 says **vacation**, never "annual leave" (gap 31): vacation time and vacation pay, statutory
holidays and statutory holiday pay.

!!! note "What is in place today"
    Policies, balances, accruals, the year-end carry-over, leave requests with approval and
    notifications are built (M-03-T02 … T09). The leave screens (calendar, request modal, approval
    inbox, Leave tab of the profile — wireframes M-03.1 … M-03.4) and the leave API arrive next
    (M-03-T10 … T14); the screens below are described as they will appear. Until the statutory
    holiday calendar is connected (M-03-T08), a request counts **weekdays**: a statutory holiday
    inside a request is not yet left out.

## The provincial rules Numo9 starts from

Each jurisdiction's **minimum** entitlement is stored as data, by years of service, with its
statute and an effective date (`ProvincialLeaveRule`). The vacation rules loaded for 2026:

| Jurisdiction | Vacation time and vacation pay |
|---|---|
| Federal (*Canada Labour Code*) | 2 weeks / 4 %; 3 weeks / 6 % from 5 years; 4 weeks / 8 % from 10 years |
| Alberta, British Columbia, Manitoba, Ontario | 2 weeks / 4 %; 3 weeks / 6 % from 5 years |
| New Brunswick, Nova Scotia, Prince Edward Island | 2 weeks / 4 %; 3 weeks / 6 % from 8 years |
| Newfoundland and Labrador | 2 weeks / 4 %; 3 weeks / 6 % from 15 years |
| Northwest Territories, Nunavut | 2 weeks / 4 %; 3 weeks / 6 % from 6 years |
| Québec | 2 weeks / 4 %; 3 weeks / 6 % from 3 years |
| Saskatchewan | 3 weeks (3/52 = 5.77 %); 4 weeks (7.69 %) from 10 years |
| Yukon | 2 weeks / 4 % |

Sick, bereavement, family responsibility and personal leave days are loaded for the federal
jurisdiction, Ontario, British Columbia, Alberta and Québec (for example Ontario: 3 sick days, 3
family responsibility days, 2 bereavement days, unpaid).

!!! warning "Client confirmation"
    Every seeded rule is marked **not yet confirmed by the client** (phase plan §1.5). Confirm the
    rules for the provinces you use before relying on the balances; a changed rule is added as a
    new version from its effective date, never by editing the old one.

## Creating a policy

A policy covers **one leave type** for the organisation. Most organisations need a few:

| Policy (example) | Leave type | Accrual | Rule |
|---|---|---|---|
| Vacation (Ontario) | Vacation | Each pay period, a percentage of earnings | Follows the Ontario rule |
| Sick days (Ontario) | Sick leave | Yearly grant | Follows the Ontario rule (3 days) |
| Personal days | Personal leave | Yearly grant, 2 days | Own entitlement, everyone |
| Unpaid leave | Unpaid leave | No accrual | — |

The fields:

**Name** — unique in the organisation ("Vacation (Ontario)").

**Leave type** — vacation, sick leave, personal leave, bereavement leave, family responsibility
leave, unpaid leave or statutory holiday. Unpaid leave and statutory holidays have **no balance**:
choose *No accrual* for them.

**Accrual** — how the balance grows:

- *Each pay period, a percentage of earnings* — the usual way for vacation. Every pay period the
  employee accrues the percentage of the **hours worked** as hours of vacation, and the percentage
  of the **earnings** as vacation pay in dollars. Example (Ontario, under 5 years, 4 %): 75 hours
  and $2,400.00 in a bi-weekly period → 3.00 hours (0.4 day) and $96.00 of vacation pay.
- *Per hour worked* — so many hours of leave per hour worked (e.g. 0.0333, about 1 hour every 30).
  A vacation policy that follows the rule uses the rule's percentage (4 % → 0.04 hour per hour).
- *Yearly grant* — the year's days arrive on 1 January (or on the hire day for someone hired
  during the year). A vacation policy that follows the rule grants the rule's weeks × 5 days.
- *No accrual* — nothing builds up (unpaid leave, statutory holidays).

**Jurisdiction** and **Follows the employment-standards rule** — the policy takes its entitlement
from that jurisdiction's rule for the employee's years of service: Ontario vacation gives 4 %
(2 weeks) and, from the fifth anniversary, 6 % (3 weeks). When the policy does **not** follow the
rule, enter its own **accrual rate** (percentage, or hours per hour worked) or **days per year**.
A policy that names a jurisdiction is **never meaner than the rule**: a 3 % Ontario vacation policy
still accrues 4 %; an 8 % policy accrues 8 %. Leave the jurisdiction empty for an
organisation-wide policy with no statutory minimum (personal days, for example).

**Hours in a day of leave** — converts days and hours (default 7.50). Balances are kept in both.

**Carry-over cap (days)** — at the year end, the days above the cap are not carried into the new
year. Empty = everything is carried; 0 = nothing is. **Carried days expire after (months)** —
carried days not used within so many months of the new year lapse (3 → on 31 March).

**Negative balance allowed** and **lowest balance (days below zero)** — whether a request may take
the balance below zero, and how far. The request modal shows an amber **Check** when a request
goes below zero within the limit, and a red **Fix before continuing** when it isn't allowed.

**Rehire keeps earlier service** — whether a rehired employee's earlier employment counts towards
years of service (for example to reach the 5-year step sooner). Without it, service restarts at the
rehire.

**Active** — an inactive policy accrues nothing and isn't offered for new requests.

Numo9 explains every refusal on the field concerned — for example "There is no sick leave rule for
Yukon yet: enter the entitlement on the policy instead."

### Which employees a policy applies to

A policy applies to **employees** (contractors accrue no leave) when its jurisdiction is:

- empty — everyone in the organisation;
- federal — everyone (a federally regulated employer follows the *Canada Labour Code* in every
  province);
- a province or territory — the employees whose **province of employment** is that one on the day
  (an employee who moves follows the new province's policies from the move).

## Years of service and anniversaries

Years of service are **completed years** from the start of employment (the hire date of the
current employment period on the employee's profile). The step happens on the anniversary: an
Ontario employee hired on 12 March 2021 accrues 4 % up to the pay period ending before
12 March 2026, and 6 % from the first pay period ending on or after it. The Leave tab shows the
next step ("6 % and 3 weeks from Mar 12, 2027").

A terminated employee's service stops at the termination date. With *Rehire keeps earlier
service*, all employment periods are added together.

## How a balance works

A balance is **the sum of its entries** — nothing else is stored, so it always matches its history.
The Leave tab lists the entries with a running balance:

| Entry | What it is |
|---|---|
| Accrual | Earned in a pay period, or the yearly grant |
| Taken | An approved request (one entry per calendar year it falls in) |
| Adjustment | A correction by HR or payroll — always with a reason, recorded in the audit log |
| Carry-over | At the year end: the days over the cap that were not carried (zero when everything was) |
| Expiry | Carried days that lapsed unused |
| Payout | Days paid out instead of taken |

Entries are **never edited or deleted**: a mistake is corrected with an adjustment. Each automatic
entry is posted once, however many times the process runs (a pay run retried, a double click).

## The year end

On **1 January** (in the organisation's time zone) Numo9 closes the leave year that ended, once:

1. For every policy and employee with a balance, the 31 December balance is compared with the
   **carry-over cap**; a carry-over entry dated 31 December removes the days above it. Example: a
   balance of 8 days with a cap of 5 → carry-over −3, 5 days carried.
2. If the policy has an expiry, the carried days get their expiry date (5 days, 3 months →
   31 March). On that date, whatever is left of them lapses — days taken in January to March use
   the carried days first: carried 5, took 2 → expiry −3.
3. **Yearly grants** for the new year are made for the employees each grant policy applies to.

Entries posted later but dated in the closed year (a late pay run) don't change that year's
carry-over — correct them with an adjustment if needed. A negative balance is carried as is.

## Requests and approvals

1. The employee (or HR on their behalf) chooses the **type**, the **first and last day**, and part
   days: afternoon of the first day, morning of the last day, or a number of hours for a single day.
2. Numo9 counts the **working days**, splits a request that crosses the year end by year, and shows
   the **balance preview**: available now (the balance less other requests waiting for approval),
   this request, after — with *Check* or *Fix before continuing* when it goes below zero.
3. **Submit** sends it to the employee's **manager** on the first day of leave (the *Reports to* of
   their position — see [Employees and contractors](employees.md)), who is notified in the app and
   by email. When there is no manager, the manager has no Numo9 access, or the manager is the one
   who filed the request, it goes to **HR**: the people with the permission "Approve or reject any
   employee's leave" (`hr.leave.approve` — HR, owners and admins have it).
4. The manager or HR **approves** (the "taken" entry is posted, once) or **rejects** with a reason.
   The employee is notified in their own language. **Nobody approves their own leave**, whatever
   their role: their request goes to someone else.
5. A draft, waiting or approved request can be **cancelled**; cancelling approved leave gives the
   days back with an adjustment.

## Recommended set-ups

- **Ontario employer, ESA minimums** — "Vacation (Ontario)": vacation, each pay period, follows the
  Ontario rule, carry-over cap empty (Ontario requires vacation to be taken within 10 months of the
  vacation entitlement year — set an expiry only if your written policy says so). "Sick days
  (Ontario)": sick leave, yearly grant, follows the rule, carry-over cap 0.
- **Federally regulated employer** — "Vacation (federal)": vacation, follows the federal rule —
  4 %, 6 % from 5 years and 8 % from 10 years — for every employee whatever their province.
- **More generous than the minimum** — "Vacation (BC, 3 weeks)": vacation, jurisdiction British
  Columbia, does **not** follow the rule, accrual rate 6 %: everyone gets 6 % from the start, and
  the rule still guarantees the minimum if it ever becomes higher.

## For developers

| Module | What it does |
|---|---|
| `numo9.leave.models` | `ProvincialLeaveRule`, `LeavePolicy`, `LeaveEntry` (append-only, pgtrigger), `LeaveRequest`, `LeaveYearEnd` |
| `numo9.leave.ledger` | `post` (idempotent by `source_key`), `adjust`, `balance`, `statement` |
| `numo9.leave.accrual` | `years_of_service`, `entitlement` (floor of the rule), `accrue_period` (pay runs pass `source_key="payrun:<id>"`), `grant_year`, `next_step`, `policies_for` |
| `numo9.leave.carry_over` / `tasks` | beat `numo9.leave.year_end` (daily 08:31 UTC) → jobs `numo9.leave.carry_over` (key = year) and `numo9.leave.expire_carried` |
| `numo9.leave.working_days` | `count` — weekdays; `statutory_holidays` is the M-03-T08 seam (N-13 calendar) |
| `numo9.leave.requests` | lifecycle, `preview` (ok / check / fix), `post_taken` |
| `numo9.leave.routing` | `route` (manager via `people.assignments.reports_to`, HR fallback), `assert_can_decide` (`approval.self_approval`), notifications `leave.request_submitted` / `_approved` / `_rejected`; `user_for_worker` is the seam for the M-06 worker ↔ user link |

Refusal codes are stable (`leave.policy.*`, `leave.entry.*`, `leave.accrual.*`,
`leave.request.*`); the tables are described in the
[data dictionary](../reference/data-dictionary.md#leave). Compliance fixtures:
`backend/tests/fixtures/compliance/leave/` (ON, BC, AB, QC, NS, federal).
