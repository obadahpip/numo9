# Employee self-service — guide for employees

Self-service is your own corner of your employer's Numo9: your pay, your tax slips, your time off,
your expense claims, your hours and your details. It works on a phone (open it in the browser and
add it to your home screen) and on a computer. You only ever see **your own** records — nobody
else's, even by guessing a link.

## Getting in

1. HR invites you from your employee record. You receive an email "… invited you to … on Numo9".
2. Open the link. Sign in, or create your account **with the email the invitation was sent to**.
3. Accept. You land on your self-service home: `/o/<your organisation>/me`.

A short tour (four steps) opens the first time. **Skip tour** or **Done** — it won't come back on
any of your devices. If you work for two organisations on Numo9, each one invites you; switch
between them with the organisation switcher at the top.

Self-service opens in **your language** — the language on your employee record (English or
French), the one your pay stubs and tax slips use — unless you already chose another one. You
can change it any time; your choice wins.

If you see "Self-service isn't set up for you here yet", your sign-in isn't linked to an
employee record in this organisation: ask HR to (re)send the invitation.

## Your home

| Card | What it shows |
|---|---|
| **Latest pay** | Your **take-home pay** (net pay: what reaches your bank account after deductions), the pay date and your gross pay |
| **Vacation balance** | Vacation days you can still take, and days waiting for approval |
| **Documents** | Your tax slips (T4, T4A) and HR policies waiting for you to read and acknowledge |
| **Submit claim** | Start an expense claim with your camera; how many claims are submitted or in draft |
| **Timesheet** | Hours logged this week and entries still to submit |

A card only appears when your organisation uses that part of Numo9.

## Time off

**Time off** shows a card per kind of leave (vacation, sick days, personal days…) with the days
**available**, your balance and what's pending.

To ask for time off: **Request time off** → choose the type, the first and last day (or a part day
or a number of hours on one day). Before you send it you see:

- the working days counted — weekends and your province's statutory holidays are left out, by
  name;
- your balance now, this request, and what's left after;
- **Review** (amber): you'd go below zero, which your organisation allows up to a limit — you can
  still send it; **Fix before continuing** (red): not allowed — shorten the request or choose
  another type.

The request goes to your manager (or HR). You're told when it's approved or rejected, with the
reason. You can cancel a request that's still pending, or an approved one that hasn't happened
yet.

## Expense claims

**Claims → Snap a receipt** opens the claim form; on a phone the camera opens. For each receipt
enter the date, merchant and amount (tax included) and pick the category — the ones you use most
are first; Numo9 works out the tax. Add a **trip** for mileage: from, to and kilometres — the
amount at the CRA rate appears as you type. **Save draft** or **Submit for approval**. A rejected
claim shows why; edit it and submit it again. Approved claims are reimbursed by your employer.

## Your timesheet

**Time** shows your week, one row per project and task. Type hours as `7.5`, `7:30` or `7h30` in
the day's cell — it saves when you leave the cell. **Submit week** sends your draft time for
approval; approved hours go to your next pay run.

## Pay stubs and tax slips

Tap **Latest pay** on your home to see your **Pay stubs**: the pay runs your
employer has **posted**, newest first, with the pay date, the pay period and your take-home pay
(a "Corrected" note when your employer re-issued a stub). Choose one to see it in full: take-home
pay first (net pay), your earnings (hours × rate), taxable benefits, each deduction by its name
(CPP or QPP, EI, income tax, union dues…), reimbursements, the totals — the same figures as your
employer's payroll register — year-to-date totals and the account your pay went to (only the last
four digits). **Download PDF** gives you the stub as your employer issued it; you also receive it
by email.

Tap **Documents** on your home (or **Tax slips** above your pay stubs) to see your tax slips: your
T4 (a contractor: T4A) and, in Québec, your RL-1, grouped by tax year. They appear once your
employer issues them for the year — by the end of February — and you also receive them by email.
Choose a slip to see every box with its name and amount and **Download PDF** of your copy; an
"Amended" slip replaces the one you received before. The RL-1 shows the amounts your employer
reported to Revenu Québec (there's no PDF of it here). You only ever see your own slips.

## Your details

**Profile** shows your legal name, contact details, home address, language, direct deposit
(masked: `•••• 4521`) and TD1 tax credits. Some changes apply at once, others go to HR first —
see [Changing your details](#changing-your-details).

## Changing your details

| What | When it applies |
|---|---|
| Home address, telephone, emergency contact, preferred name, language | **At once** — saved when you press Save; your employer's history records the old and new values |
| Direct deposit (bank account) | **From your next pay run.** Enter the institution (3 digits), transit (5) and account (7–12) numbers and add a photo or PDF of a void cheque or a bank letter. Usually HR checks it first; once approved, your next pay goes to the new account — a pay already processed doesn't change |
| TD1 tax credits (federal, or your province's) | **From your next pay run** — the form starts the day after your last processed pay date, so pays already calculated or paid keep the old figures. Usually HR approves it first |

Whether direct-deposit and TD1 changes wait for HR is your organisation's choice. **Your changes**
on the profile lists them: ◷ Waiting for HR, ✓ Applied, ✕ Rejected — with HR's reason. You're
notified when HR decides. Sending a new change of the same kind replaces one still waiting. Your
legal name, SIN and pay can only be changed by HR.

For HR: the pending changes are listed under `GET /api/v1/o/<org>/people/profile-changes` and
decided with `…/profile-changes/<id>/decision` (approve, or reject with a reason; nobody decides
their own change). The setting is `…/people/self-service-settings` (approval of direct-deposit
and TD1 changes — on by default — and the days terminated employees keep their stubs and slips).

## When your job ends

Your access stays open to read your **pay stubs and tax slips** for a period after your last day
(90 days unless your organisation set another period); the home tells you until when. Time off,
claims, timesheets and profile changes close on your last day. Your employer keeps your records
(CRA six-year retention): ask HR for copies later.

## Privacy

- Your SIN and bank numbers are never shown in full, not even to you.
- Every change to your details is recorded (who, when, what changed) in your employer's audit
  log — never the bank numbers themselves.
- People in HR or payroll see employee records in the HR screens, not through your self-service.
