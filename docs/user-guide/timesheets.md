# Timesheets and time approval

Timesheets are part of the **Accounting** product, with projects: every package with Accounting can
record time on projects, run timers and approve time — there is no add-on to buy.

Time is recorded **per person, per project (and task), per day**. Approved time counts as the
project's **time at cost** on the project page and in the Project profit and loss report, and it is
what Numo9 invoices when you bill a customer for time
([Invoicing time and expenses](time-and-expense-invoicing.md)).

## Who can do what

| Permission | Who has it by default | What it allows |
|---|---|---|
| Your own time (`accounting.time.own`) | Everyone in the organisation, employees included | Enter, time and submit your own time |
| Everyone's time (`accounting.time.view`) | Owner, admins, the accountant delegate, practice staff | See everyone's time and the Timesheet summary report |
| Others' time and rates (`accounting.time.manage`) | Owner, admins, the accountant delegate, practice accountants | Enter time for someone else; set people's rates |
| Approve time (`accounting.time.approve`) | Owner, admins, the accountant delegate, practice accountants and reviewers | Approve, reject and unapprove other people's time |

**Nobody approves their own time** — not even the owner. Time you worked, entered or submitted is
listed in the approval inbox as *Your own time* and someone else approves it.

## The weekly timesheet

Go to **Projects → Timesheet** (or type *timesheet* in the search). The week starts on Monday; use
the arrows or **This week** to move. Each row is a project, a task and whether the time is
**billable**; each cell is a day.

- **Add a row** — pick a project (active and on-hold projects only) and one of its tasks, and say
  whether the time is billable.
- **Type the time in a cell** the way you think of it: *1:30*, *1.5*, *1,5*, *1h30* and *90m* all
  mean an hour and a half; *2* is two hours. The grid shows hours and minutes (*1:30*).
- **Keyboard** — Tab and Shift+Tab move across the days, Enter moves down to the next row, Esc
  puts the cell back as it was. Leaving a cell you changed saves it; clearing it (or typing *0*)
  removes that day's draft time.
- **Totals** — per row, per day and for the week.

### Rules the grid applies

- **A day has 24 hours.** A cell that would take your day past 24:00 is refused, naming the day:
  *"Tuesday, Nov 24 would reach 25:00 — a day has 24 hours."*
- **Locked periods.** Time dated on or before the general ledger lock date can't be entered,
  changed or removed; the message names the lock (advisers pass an advisers-only lock).
- **Completed and archived projects** take no new time. Reopen the project (status *Active*) to
  record time on it.

## Timers

The **timer chip** is in the top bar of every page. Choose **Start timer**, pick the project, the
task, add notes and say whether it is billable, then **Start**. The chip shows the project and the
time running. The timer lives in Numo9, not in your browser: reloading the page, opening another
tab or another device shows the same timer.

- **One timer at a time.** Starting a timer while one runs stops the first one and keeps its time
  as a draft.
- **Stop** keeps the time as a draft entry on the day the timer started, in your own time zone,
  rounded up to the minute.
- **A timer left running.** If a timer ran past midnight or for 10 hours or more, Stop asks what to
  do: **split at midnight** (one entry per day), **adjust the time** (type the real duration) or
  **keep it on the start day** (still within 24 hours a day). You can also discard it.
- **Reminder.** When a timer has been running for 10 hours, Numo9 sends you one notification
  (in the app, and by email if your notification preferences allow it) — once per timer.

## Rates

Every entry keeps the **rate** it is billed at and the **cost rate** of the person's time, worked
out when the time is entered:

1. the **task's** hourly rate, if it has one;
2. otherwise the **project's** hourly rate;
3. otherwise the **person's** default rate (set by someone who manages time).

The cost rate is always the person's. A rate of 0.00 is a rate (free work). Once time is
submitted, its rates don't change any more — approved time is recorded at them.

## Submitting and approval

When the week is done, choose **Submit week**: every draft and rejected entry of the week is sent
for approval, once — submitting again sends nothing twice.

Approvers open **Projects → Time approvals** (the approvals inbox also lists each person's
submitted week):

- **Waiting** shows submitted time; tick the rows — or the box at the top for the whole page of 50
  — and choose **Approve** to approve them all in one action.
- **Reject** needs a reason. Reject one row with its own reason, or a selection with one reason
  for all. The person sees the reason on their timesheet; editing the entry puts it back to draft
  and they submit it again.
- **Approved time is recorded once.** Approving it again changes nothing. To change approved time,
  an approver chooses **Unapprove** (on the Approved tab): the entry goes back to draft for the
  person to edit and submit again. Time already billed can't be unapproved.

## Reports

- **Timesheet summary** (Reports → Projects and time, or **Time report** on the timesheet): hours,
  billable and non-billable hours, billable value and cost for a period, by person, project or
  billable. It shows approved time by default (what the project profit counts); choose another
  status to see submitted or draft time. The total is the sum of the entries, to the minute.
- **Project profit and loss** — approved time at its cost rate is the *Time at cost* column.

## Questions

**Can I enter time for someone else?** Yes, with the permission to manage time: choose the person
at the top of the timesheet.

**Why is a cell read-only?** Its time is submitted or approved. Submitted time waits for the
approver; approved time is changed only after an approver unapproves it.

**My timer shows the wrong day.** The day is the one in your browser's time zone when the timer
started; stop it with **Adjust the time** or move the entry on the timesheet.
