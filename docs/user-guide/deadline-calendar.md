# Deadline calendar (accountant guide)

**Practice › Deadlines** shows every filing and payment deadline of the clients you work on in one
calendar: GST/HST and QST returns and payments, payroll remittances, corporate instalments, the
corporate balance due and the T2 return, year-end slips (T4, T4A, T5, RL-1), engagement due dates
and your own custom entries. The dates come from each client's records — you don't type them.

## Who sees what

| Role | Deadline calendar |
|---|---|
| Practice admin | Every client the practice serves; adds custom entries (`practice.deadlines.manage`) |
| Accountant | The clients they're assigned to, directly or through a group; adds custom entries |
| Reviewer, payroll specialist, read-only staff | The deadlines of their clients (`practice.deadlines.view`) |
| Client organisation (Owner, admin, accountant delegate) | Their own deadlines on the dashboard's **Deadline calendar** widget |

Take someone off a client and that client's deadlines disappear from their calendar — and from
their iCal feed — on the next refresh.

## Views and keyboard

- **Agenda** (the default) lists the overdue deadlines first, then one group per day for the next
  two months. **Week** and **Month** show the same deadlines on a grid; in the month view a busy
  day shows three and "+n more", which opens that week.
- **← / →** previous and next dates, **T** today, **M** month, **W** week, **A** agenda, **Enter**
  opens the focused deadline, **Esc** closes the panel. Shortcuts don't fire while you type in a
  field.
- Filters: client, group, staff (everyone or *My clients*), type and status.
- Each type has a colour **and** an icon (◆ GST/HST, ◇ QST, ● payroll remittances, ▲ corporate
  tax, ■ slips, ★ engagements, ✎ custom); the legend sits under the calendar.

## Statuses and the risk badge

| Status | Meaning |
|---|---|
| Upcoming | Due in more than 14 days |
| Due soon | Due within 14 days |
| Overdue | The due time has passed: 11:59 p.m. on the due date, in the client's time zone |
| Filed | The return or slips are marked filed (GST/HST and QST returns, T4 / T4A / T5 filings), or the engagement is completed |
| Paid | Paid through Numo9 tax payments, or marked paid on the filing period or the remittance |

**At risk** appears on an overdue deadline, and on one due within 7 days when the work hasn't
started (no return prepared, no payment scheduled, the engagement not in progress). The panel
lists the reasons.

## The side panel

Open a deadline to see the client, the program account, the period, the due date and time, the
amount when it is known (the prepared return's balance, the remittance, the instalment), and —
when the date moved — the original date and why (a weekend or a holiday). The actions that apply:

- **Open return** — the GST/HST or QST return (the worksheet once it is prepared), the corporate
  tax computation, or the year-end slips;
- **Pay** — the client's **Tax payments** screen on that amount (not shown once paid);
- **Open engagement** — the engagement it comes from.

Derived deadlines are read-only: change the source (the filing frequency, the remitter type, the
financial year end, the engagement's due date) and the calendar follows within a minute. **Add a
deadline** creates a custom entry for a client; only custom entries can be edited or deleted.

## How the dates are worked out

| Type | Due | Source |
|---|---|---|
| GST/HST and QST return and payment | 1 month after a monthly or quarterly period; 3 months after an annual one (15 June / 30 April for an individual with a calendar year) | The filing periods (Settings › Tax › filing frequency) |
| Annual filer instalments | 1 month after each fiscal quarter | The annual period |
| Payroll remittance | 15th of the next month (regular), 15th after the quarter (quarterly), 25th / 10th (threshold 1), 3 working days after (threshold 2) | The remitter type and the computed remittances |
| Corporate instalments, balance due | The confirmed corporate tax computation; balance otherwise estimated at 3 months after the year end (CCPC) or 2 months | Corporate tax |
| T2 return | 6 months after the year end (31 December → 30 June) | The financial year end |
| T4, T4A, T5, RL-1 | Last day of February of the next year | Payroll and year-end slips |
| Engagement | Its due date | Engagements |

A date on a Saturday, Sunday or statutory holiday moves to the **next business day** — federal
holidays for the CRA, federal and Quebec holidays for Revenu Québec. Engagement and custom dates
don't move. A year without a holiday calendar only skips weekends, and the panel says so.

When a filing frequency changes (for example quarterly → monthly from 1 July), the calendar
replaces the deadlines of the periods not filed yet; filed and paid deadlines stay as they were.
After a stop of filing (G-03b) no new deadline appears.

## Your iCal feed

Under the calendar, **My calendar feed (iCal)** creates a private link to subscribe from Outlook,
Google Calendar or Apple Calendar: your clients' deadlines as all-day events, read-only. The link
is shown once — copy it then. Anyone with the link can read it: **Revoke the link** (or revoke and
create a new one) and the old address stops working at once.

See also [Deadline calendar rules](../reference/deadline-calendar.md) for the reference behind
these dates.
