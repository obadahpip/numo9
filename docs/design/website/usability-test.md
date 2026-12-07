# Website — usability test with three visitors

Q-01-T27 · Deliverable Q-01. Plan §3.6: "From the website, start a free trial — 5/5, < 2 min" and
"Find which package includes Payroll — 5/5, < 20 s". Q-01-T27 runs these two tasks with **three
real visitors** (moderated). This page is the script and the results sheet.

!!! warning "Status: not run with real visitors yet"
    The moderated sessions need three people outside the team (ideally one accountant and two
    business owners) and a staging URL. What has been done so far is the **scripted walkthrough**
    below, executed by Playwright on the built site; it shows the paths work and how long they take
    for a machine, not that people find them. Q-01-T27 stays open until the three sessions are run
    and the table at the end is filled in.

## Participants

| # | Profile | Recruited by | Device |
|---|---|---|---|
| P1 | Accountant / bookkeeper (practice of 1–10) | Client (Profitex) | Desktop browser |
| P2 | Small-business owner, has employees | Client | Phone (360–414 px) |
| P3 | Small-business owner, no employees, files GST/HST | Client | Desktop browser |

No participant has seen Numo9 before. Sessions are 20 minutes, remote with screen sharing, think-
aloud; the moderator only reads the task and never points.

## Tasks and success measures

| Task | Read to the participant | Success | Target (§3.6) |
|---|---|---|---|
| T1 | "You have two employees. Find which Numo9 package lets you run payroll." | Names a package that includes Payroll (any route: matrix, cards, recommender) | 3/3, each < 20 s |
| T2 | "Start a free trial for your business." | Reaches "Open the link we emailed you" with the business details filled in (staging, a test mailbox), then opens the link and lands in the app | 3/3, each < 2 min to the app's first screen |
| T3 (debrief) | "What will you pay after the trial, and is tax included?" | Says prices are before GST/HST and names their package's price | 3/3 |

Record for each task: time, success (yes / with help / no), path taken, hesitations, quotes. Ask
the System Usability Scale (SUS) at the end.

## Moderator script

1. "Thank you for helping. We're testing the website, not you. Please think aloud."
2. Open the staging site home page (`/en`). Read T1. Start the timer when they start moving.
3. Read T2 from wherever they are. Use the test email `pX@usability.numo9.test` (staging mailbox).
4. Debrief (T3), then SUS, then "What would you change first?"

## Scripted walkthrough (automated, not a substitute for people)

Run on the production build against the sample catalogue (`frontend/e2e/web/`):

| Path | Spec | Result |
|---|---|---|
| Find the Payroll package — recommender ("Do you pay employees? Yes") | `recommender.spec.ts` | Growth (sample) suggested and highlighted |
| Find the Payroll package — feature matrix | `pricing.spec.ts` (gap-61) | Payroll group opens; marks per package match the in-app matrix |
| Start a free trial from the pricing page to the app's first screen | `signup-trial.spec.ts` (timed) | Completed; time recorded in the test annotation (well under 2 min) |

Observations from the walkthrough to watch in the real sessions: the recommender sits above the
cards (people looking for "Payroll" may scroll past it to the matrix); the trial funnel's third
step offers "Decide later", which should stop people stalling on the package choice.

## Results (to fill in after the sessions)

| Participant | T1 time / success | T2 time / success | T3 | SUS | Notes |
|---|---|---|---|---|---|
| P1 | | | | | |
| P2 | | | | | |
| P3 | | | | | |
