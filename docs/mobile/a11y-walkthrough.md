# Accessibility walkthrough (VoiceOver and TalkBack)

Y-02-T48 (owner screens) · Y-03-T28 (employee screens) · Phase 7 plan §3.1 principle 9, §3.6.
The scripted check a tester runs **on real phones** before each store release, with the screen
reader on. Everything that can be checked without a device is already automated (below); this
script covers what only a device shows: the order in which the screen reader moves, what it says,
whether actions work by double-tap and by the rotor / reading controls, and how screens look at
the largest text size.

## What is automated (runs in CI on every change)

| Check | Where | Pass rule |
|---|---|---|
| Every owner screen (41 states: tabs, records, sheets, settings) in en-CA and fr-CA, at 100 % and 200 % text | `mobile/src/__tests__/a11y-owner.test.tsx` | Each touchable has a role, a label and a touch target ≥ 44 pt; no heading or amount truncated (`numberOfLines`); no text opts out of scaling or sits in a fixed-height box; images and icons decorative or labelled; each screen has a heading (or a native title) |
| Every employee screen (19 states) — same rules | `mobile/src/__tests__/a11y-employee.test.tsx` | Same |
| Lint | `eslint-plugin-react-native-a11y` (all rules but `has-accessibility-hint`) on `app/` and `src/` | 0 errors |
| Colour contrast | design-token pairs (`packages/ui/tokens/contrast-pairs.json`) in light and dark | WCAG AA (4.5:1 text, 3:1 large text and UI) |
| Reduce motion | sheets, attachment viewer, camera transition, Needs-you swipe | No slide / fade / spring when the phone asks for reduced motion |
| The audit itself | `a11y-owner.test.tsx` — "the audit itself catches each kind of problem" | A deliberately broken screen fails every rule |

Run them: `cd mobile && pnpm exec jest src/__tests__/a11y-owner.test.tsx src/__tests__/a11y-employee.test.tsx`.

## Before you start

| | iPhone (VoiceOver) | Android (TalkBack) |
|---|---|---|
| Devices | One small phone (iPhone SE or 13 mini) and one large | One mid-range phone (Pixel 7a or similar) |
| Screen reader on | Settings › Accessibility › VoiceOver (or triple-click the side button) | Settings › Accessibility › TalkBack (or hold both volume keys 3 s) |
| Largest text | Settings › Accessibility › Display & Text Size › Larger Text: on, slider to the maximum the app honours (200 %) | Settings › Display › Font size: largest; Display size: largest |
| Reduce motion | Settings › Accessibility › Motion › Reduce Motion: on | Settings › Accessibility › Remove animations: on |
| Language | Run the script once in English (Canada) and once in French (Canada) — Settings › App language, or Numo9 › More › Settings › Language |
| Accounts | The App Review demo organisation (`manage.py seed_review_account`): one owner account and one employee account; a third account that is both (role switcher) |

Gestures used below — VoiceOver: swipe right / left = next / previous element, double-tap =
activate, rotor (two-finger twist) = Headings / Actions, three-finger swipe = scroll, two-finger
scrub = back / close. TalkBack: swipe right / left, double-tap, reading controls (swipe up then
down) = Headings / Actions, two-finger swipe = scroll, swipe down then left = back.

**Record** for each step: Pass / Fail, the device, and for a failure what was said or not
reachable. A failure blocks the release unless the project lead accepts it in writing.

## General checks on every screen

1. The first element after the header is the screen's heading (tab screens: the tab's name — it
   is not drawn on screen); the rotor's **Headings** jumps between sections.
2. Reading order follows the visual order: header (organisation, search, notifications), screen
   content top to bottom, tab bar last.
3. Each button says what it does and that it is a button; a disabled button says why
   ("Needs connection", "Not included in your package…").
4. Amounts are read in words ("one thousand seventeen dollars"), never "dollar sign one comma…".
   With privacy mode on they read "Amount hidden", and the **Show amount** action reveals one.
5. Status chips read their status ("Overdue", "Awaiting payment"), not only a colour.
6. At the largest text size nothing is cut off: headings and amounts wrap; buttons stack; the tab
   bar labels are whole; everything stays reachable by scrolling.
7. With Reduce motion on, sheets appear without sliding and nothing pulses or springs.
8. Errors and "You're offline" are announced when they appear (alerts), with their **Try again**.

## Owner script (Y-02-T48)

| # | Step | Expected |
|---|---|---|
| O1 | Open the app signed out. Swipe through the sign-in screen; enter the email and password with the keyboard; double-tap **Sign in** | Fields announce their label and that they are text fields; a sign-in error is announced when it appears |
| O2 | Two-factor code screen (owner with 2FA) | The code field accepts the autofilled SMS / authenticator code; "Use a recovery code" is a button |
| O3 | "Use Face ID next time?" → **Not now**; restart the app; **Turn on** on the next sign-in; lock and unlock | The unlock screen says "Numo9 is locked" and offers **Unlock** and **Use your password** |
| O4 | Home: swipe from the header to the tab bar | Order: organisation button ("Organisation: <name>, button, opens the organisation switcher"), Search, Notifications (with unread count), heading "Home", Bank balances heading, each account (name, balance in words, "Negative" where it is), Needs you, Money in and out (each month bar reads "October: in …, out …"), Invoices owed, Bills to pay, Tax due, Loans, Top items, tab bar ("Home, tab, 1 of 5, selected") |
| O5 | Needs you › an item: use the rotor / reading controls **Actions** | The row offers **Approve** (or **Open**) and **Snooze 1 day** as actions — the swipe gestures are never the only way |
| O6 | Organisation switcher (double-tap the organisation button) | The sheet is announced as a dialog; focus stays inside it; each organisation reads its name, role and labels (Demo, Trial, Read-only); **Close** and the scrim close it |
| O7 | Sales tab: Invoices / Quotes / Customers switch, filter chips, **New invoice**, a row | Segments read "Invoices, tab, selected" and the count ("Overdue, 1"); a row reads number, customer, status, amount in words and due date |
| O8 | An invoice: header, lines, totals, revision history (**Revision history** → sheet), **More** → **View PDF**, **Share pay link**, **Send reminder** | The invoice number is a heading ("Invoice 101-1"; a draft says "Draft invoice"); "Long press to copy" is offered as an action; superseded revisions say so |
| O9 | **Send** on a draft → **Approve and send invoice** sheet; turn on Airplane mode | The send button reads "Needs connection" and is disabled; nothing is queued |
| O10 | **New invoice**: pick the customer, add a line with the amount keypad, change tax, save | Each field has a label; the keypad keys read their digit; the total is read in words; errors are announced next to their field |
| O11 | Capture tab: **Photo** (camera), **Import PDF or image**, **Spend money**, **Receive money**; the uploads list | The shutter is a button "Take photo"; each upload reads its file name and status ("Uploading 40 %", "Uploaded — reading") |
| O12 | A capture to review: fields with low confidence | Each field reads its value and its confidence ("Low confidence"), with the hint "Check this against the receipt, then correct it or confirm it."; the summary says how many fields are left to check |
| O13 | Approvals tab: Bills / Expense claims; a bill; **Approve** → confirm sheet; **Reject** with a reason | The confirm sheet repeats supplier and amount; over-limit approvals say whose approval is needed; an image attachment opens full screen with a labelled **Close**; other files open in the share sheet |
| O14 | More: Tax payments (an amount owing, a payment's timeline), Loans (a loan, its schedule), Best sellers, Reorder suggestions, Subscription, What's in my package | Each list row reads its whole line; progress bars read "6% of the principal repaid"; marks in the package matrix read "Included in <package>" / "Not in <package>" |
| O15 | Search: type "cedar" | Results are grouped under headings; a locked result says "Not included in your package" |
| O16 | Notifications: a notification, **Mark all as read**; Settings › Notification types | Unread notifications say "Unread"; switches read their state |
| O17 | Settings: Language, App lock, Privacy mode, Show amounts on the lock screen, Sign out, Sign out of all devices, Delete my account | Switches read on / off; each destructive action asks for confirmation in a dialog |
| O18 | Banking: an account, its transactions, one transaction; **Spend money** form | The register rows read date, payee, amount in words and "Unreconciled"; the form's account and tax pickers open lists with search above 7 items |
| O19 | Airplane mode on any tab | "You're offline" is announced, with the number of items waiting to send and **Try again** |
| O20 | Repeat O4, O7, O8 and O14 at the largest text size, then in French | Nothing cut off; French labels are whole ("Approbations", "Factures fournisseurs") |

## Employee script (Y-03-T28)

Sign in with the employee account (and, for E12, the account that is both owner and employee).

| # | Step | Expected |
|---|---|---|
| E1 | Home (`/me`): swipe from the header to the tab bar | Heading "Home", then **Latest pay stub** (reads "Latest pay stub, paid <date>", take-home pay in words), next pay date and pay period, vacation balance, **Pending requests**, the timer card; tab bar "Home, Pay, Requests, Time" |
| E2 | Pay tab: **Pay stubs** / **Tax slips** switch; a year group; a stub row | The switch reads "Pay stubs, tab, selected"; each row reads "Pay of <date>, <pay period>" and the net pay in words; a corrected stub says "Corrected" |
| E3 | A pay stub: earnings, taxable benefits, deductions, year to date, **Paid by your employer**, **Save PDF on this phone**, open / share | Section titles are headings; every line reads its name and amount in words; the screen can't be captured (screenshot shows a blank screen) |
| E4 | **Tax slips**: a T4 slip, an amended slip, a year not issued yet | Slip titles read "T4 slip" / "Feuillet T4"; each box reads "Box 14, Employment income" and its amount; an amended slip says it replaces the earlier one; the missing year says by when slips arrive |
| E5 | Requests tab: **Time off** (balances, requests, filter chips), **Expense claims** (filter chips, **New claim**, **Mileage claim**) | Filter chips read their status and count; each request reads type, dates, working days and status; "Waiting for <approver>" is read |
| E6 | **Request time off**: type, start and end dates (date picker), half days, attachment, **Send request** | The date picker's days read the full date and whether they are selected; statutory holidays not counted are listed; the balance after the request is read; errors are announced next to their field |
| E7 | A pending request → **Cancel request** → **Undo** within 5 s | The cancellation and its **Undo** are announced (snackbar) and reachable before they disappear |
| E8 | **New claim**: title, a receipt (photo or file), category, tax, amount; **Submit** → confirm sheet | Every field has a label; the receipt photo has a description and **Remove**; the confirm sheet repeats the total |
| E9 | **Mileage claim**: a trip (from, to, kilometres) | The CRA rate and the amount are read; the trip reads "Trip of <km> km" |
| E10 | A rejected claim → **Edit and resubmit** | The rejection reason is read before the actions |
| E11 | Time tab: week navigation (**Previous week** / **Next week**), day totals, an entry, **Add time**, **Submit week**; the timer (**Start timer** / **Stop**) | The week status reads Draft / Submitted / Approved; each entry reads project, task, duration in hours and minutes; a locked week says why it can't be changed |
| E12 | Both roles: the role switcher in the header | Reads "Owner view, switch view" / "Employee view, switch view"; after the switch the tab bar has the other experience's tabs |
| E13 | Profile (from Home): personal details, emergency contact, direct deposit, TD1 | Labels and values are read together; the SIN note says the SIN is never shown; the bank account reads "Bank account ending in <digits>" |
| E14 | Notifications: a pay stub / slip / leave decision notification | Opens the right screen; unread items say "Unread" |
| E15 | Repeat E1, E3, E6 and E11 at the largest text size, then in French | Nothing cut off: amounts and dates wrap; the pay stub's lines stack; French labels are whole ("Demandes de remboursement", "Feuille de temps") |

## Results record

Copy this table into the release ticket for each device and language.

| Device / OS / screen reader | Language | Owner O1–O20 | Employee E1–E15 | Failures (step, what happened) | Tester, date |
|---|---|---|---|---|---|
| | en-CA | | | | |
| | fr-CA | | | | |
