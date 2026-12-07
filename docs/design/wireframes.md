# Phase 0 wireframes

A-10-T02 · Deliverable A-10. Low-fidelity wireframes for the Phase 0 screens: the application shell,
the organisation directory, settings, contacts, chart of accounts, journal and the platform console.
They follow the information architecture and screen inventory of the Phase 0 plan (§3.2, §3.3) and
use the brand tokens from [Brand tokens](brand-tokens.md).

- Files: `docs/design/wireframes/*.svg` (1440 × 900 desktop frames; the shell also at 360 px).
  SVG imports into Figma as editable layers (drag the file onto the canvas), so the wireframes become
  the starting frames of the Figma file.
- Red numbered markers are annotations; the legend for each screen is below.
- Sample data is Canadian (Ontario organisation, CAD, GST/HST, Postal code `M5V 2T6`).
- Wireframes fix **layout, content and behaviour**, not final visuals. Components are the ones listed
  in A-10-T05 … T12; screens are built from `@numo9/ui` only.

## Walkthrough checklist (project lead)

| # | Screen | Built in | What to approve |
|---|---|---|---|
| 1 | Application shell (desktop, mobile) | A-10-T05 | Regions, nav order, org switcher position, job tray and notifications placement, mobile drawer |
| 2 | Organisation directory | V-01 / A-10-T10 | Saved views rail, search + filter chips, bulk bar, grid columns |
| 3 | Settings (General) | A-05 | Settings left nav with deep links, sectioned form, sticky save bar |
| 4 | Contacts list | B-01 | Role tabs with counts, grid columns, empty state |
| 5 | Chart of accounts | C-01 | Tree grid, type badges, GIFI column, health-check panel |
| 6 | Journal (basic) | C-02 / A-10-T11 | Header fields, LineGrid, totals, unbalanced message, post shortcut |
| 7 | Platform console | U-06 | Console nav, KPI tiles incl. founding counter, organisations grid |
| 8 | Package editor (console) | U-02-T09 | Product cards, limits, founding switch, live pricing-card preview, empty/error states |
| 9 | Price timeline + schedule dialog (console) | U-02-T10 | Versions per interval, today marker, "N subscriptions affected" dialog, overlap error |
| 10 | Promo codes (console) | U-02-T11 | Usage bar, create dialog, expire action, empty/error states |
| 11 | Contacts list with role tabs | B-01-T14 | Six role tabs with counts, title per tab, saved views, search, column chooser, bulk bar, archive |
| 12 | Contact form + live duplicate panel | B-01-T15, T16 | Section anchors, role chips, people, Canadian/foreign address, currency, credit warn/block, defaults, duplicate panel |
| 13 | Merge contacts dialog | B-01-T17 | Field chooser per row, "what moves" preview, alias, one-step merge, currency refusal |
| 14 | Organisation directory states | V-01-T14 | First-run empty state (Create organisation / Open demo), no results, loading skeleton, error with retry |
| 15 | Directory saved views, filters, column chooser | V-01-T11, T12 | Saved views rail and item menu, filters panel with counts, column chooser with reorder |
| 16 | Go to organisation (`Ctrl/⌘+K`) and keyboard map | V-01-T13 | Dialog search (name, BN with spaces), keys for the directory |
| 17 | Import contacts — 1 Upload | B-03-T12, T13 | Drop zone (CSV/XLSX, 25 MB, encodings), contacts vs people, saved mapping, template download, matching rules in plain language |
| 18 | Import contacts — 2 Map columns | B-03-T03, T12 | Auto-suggested field per column with sample values and match confidence (EN/FR headers), match keys (External ID → number → opt-in BN, never name), save mapping |
| 19 | Import contacts — 3 Review (dry run) | B-03-T07, T12 | Counts (new / updated / unchanged / errors), filter tabs, per-row action and changed fields, duplicates within the file, errors CSV |
| 20 | Import contacts — 4 Import | B-03-T08, T12 | Background job with progress, job tray, result with links, re-import = 0 changes, failure and retry |
| 21 | Groups & tags — group tree | V-02-T09 | Left-rail tree with counts, New group, drag to move, keyboard "Move to…" (max depth 5), organisations of the group with group and tag columns |
| 22 | Tag picker | V-02-T10 | Type-to-filter, apply/remove, type-to-create, 12-colour palette named (never colour alone), unique names per practice |
| 23 | Group staff panel + delete-group dialog | V-02-T07, T11 | Staff and role per group, inherited access shown, add/remove, delete dialog with affected organisations and staff counts |
| 24 | Contact activity timeline | B-02-T10 | Activity tab, type filter chips, newest first, amounts in the contact's currency, rows open their record |
| 25 | Statement preview and send | B-02-T05, T06, T11 | Outstanding/Activity, as-at date, language, Letter preview with aging, send dialog, history |
| 26 | Supplier statement reconciliation | B-02-T07, T08, T12 | Difference summary, two columns with auto-match, manual match and notes, import of their lines |
| 27 | Console — organisations and detail | U-06-T03, T04 | Filters (status, package, province, created), paged grid, detail with subscription timeline, users, practices, audit link, sign-in-as |
| 28 | Console — audited sign-in as a user | U-06-T09, T11 | Reason and duration (≤ 2 h), what is blocked, red bar with countdown and End session |
| 29 | Console — metrics and feature flags | U-06-T05, T06, T12 | KPI tiles with drill-down, MRR trend, flags per organisation / practice / % / everyone |
| 30 | Directory — bulk selection and actions | V-03-T08 | Row and page checkboxes, bottom selection bar "27 selected · Select all 1,240 matching", action menu |
| 31 | Bulk action — preview | V-03-T04, T09 | Counts (will change / no change / no access), diff table field current → new (first 50 + count), apply |
| 32 | Bulk action — progress and results | V-03-T05, T10 | Drawer with live counters, cancel the rest, results filtered by outcome with the reason, results CSV |
| 33 | Practice staff — list | V-05-T02, T06, T09 | Name, role, organisations count, last active, status (active / dormant / suspended / pending), dormant widget with Suspend |
| 34 | Practice staff — detail with heatmap | V-05-T07, T08 | 12-month activity heatmap from the audit log, numbers in tooltips and a table alternative, Suspend / Remove |
| 35 | Practice staff — assignments | V-05-T04 | Organisations (direct) and groups (with role) a person works on, search to add, remove; effective at once |
| 36 | Practice home — dashboard | V-04-T06 … T09 | Cards (large number, label, drill link to the pre-filtered directory), my organisations / all practice, per-card error with retry, 30-day deadlines, workload per staff, customise (reorder, hide) |
| K-05 | Organisation dashboard | K-05-T01 | Role default layouts, widget library, empty/gated/error states, edit mode, mobile, chart rules — [K-05 dashboard wireframes](wireframes/K-05-dashboard.md) |
| H-01 | Items catalog — list, editor (all sections), account auto-create preview, empty states, bulk edit | H-01-T01 | Category tree, chips, saved views and column chooser; progressive editor with type chooser; account preview with no CoA set-up first; teaching empty state; bulk edit with preview — **sign-off pending: review with project lead** |
| K-07 | Two books — book switch, side-by-side layout, book reconciliation report, adjustment category picker | K-07-T02 | Persistent book switch with a tax-book accent; Accounting · Adjustments · Tax columns; summary card with difference 0.00 ✓ and drill-down to journals; Schedule 1 grouping; category picker with descriptions — **sign-off pending: review with project lead** |
| K-04 | Budgets — budget grid with fill helpers, Budget vs actual report | K-04-T01 | Constrained LineGrid (account × project × 12 months), fill helpers with preview, XLSX import/export, approve; variance = actual − budget with Favourable / Unfavourable words; drill to ledger and budget lines — **sign-off pending: review with project lead** |
| I-03 | Discretionary CCA — schedule grid, impact panel and loss toggle states, posting confirmation and reopen | I-03-T01 | Tax-book badge and accent border on every frame; one editable Claim column with 0 / Optimal / Maximum per class; live impact panel (NI before CCA → claim → NI after, loss created / increased, carry-forward); "Claim maximum even if it creates or increases a loss" with its consequence sentence; posting dialog showing the tax-adjustment journal and "Accounting book unchanged"; reopen with reason; G-08 out-of-date indicator — **sign-off pending: review with project lead** |
| E-05 | Receipt & bill capture — split-view review, confidence states, batch mode, empty state | E-05-T01 | Document viewer (zoom, pages, rotate, field-region highlight) beside a prefilled draft; confidence dot + word per field (High ≥ 0.90, Medium, Low focused first); create as bill / expense claim / asset (drafts only); duplicate block with link; Read failed — enter manually; batch list with J / K, Enter, bulk confirm of all-High items; empty state with the forwarding address and Copy — **sign-off pending: review with project lead** |
| H-09 | Best-selling SKU rankings — best-sellers screen, table view and drill-down, mobile, item Analytics tab, dashboard widget, chart spec | H-09-T01 | Segmented metric, period / compare / filters, horizontal bars with rank movement and ABC chips, table toggle, freshness stamp + Refresh, empty state, drill to lines = figure, Top 5 by margin widget with 0 state — **sign-off pending: review with project lead** |
| I-05 | Disposals — disposal drawer with dual-book preview, Disposed tab with undo | I-05-T01 | Date / type (sale, scrap, trade-in, lost) / proceeds with foreign currency at the date / part disposed / linked invoice or receive money; one-sentence summary "Accounting: loss 450.00 · Tax: reduces Class 8 UCC by 2,000.00"; Accounting book column (catch-up amortization first, cost and accumulated removed, NBV, gain or loss, journal lines) beside the Tax book column (disposition = lesser of proceeds and capital cost, capital gain flag, class UCC before / after, TAX BOOK badge); lock refusal naming the lock; Disposed tab with Undo while the period is open — **sign-off pending: review with project lead** |
| L-01 | Sheets — workspace (toolbar, formula bar, grid with frozen panes, tabs, status bar), formula bar autocomplete and argument hints, error / conflict / comment states, tab and freeze menus, save states, sheets list, keyboard shortcuts | L-01-T02 | Excel-familiar keyboard; virtualised grid; save state in words; #CIRC with the cell path; cell-level conflict with Keep mine / Use theirs; locale formats; list search and filters — [L-01 section](#l-01-sheets-grid-editor-l-01-t02) |
| L-03 | Sheets — template gallery with scope chips and the new-from-template drawer, version timeline with save point and restore as a copy, sign-off chips (prepared / reviewed, self-review refused, cleared by an edit) and the period-lock read-only state | L-03-T01 | Built-in, practice and organisation templates; published versions never change; period and book parameters; snapshots on every sign-off; reviewer ≠ preparer; locked GL period → read-only with the unlock hint — [L-03 section](#l-03-sheets-templates-and-versioning-l-03-t01) |
| H-10 | Stock-movement analysis — movement & cover table, bulk actions and write-down draft, mobile cards, analytics settings | H-10-T01 | Window 30/90/180/365 with stock-out exclusion, traffic-light cover chips with words, class filter chips Fast / Normal / Slow / Dead, ⓘ explainers, badges for insufficient history and back-order, write-down drafts per location (never posted), markdown seam disabled until price scenarios, mobile cards, audited thresholds — **sign-off pending: review with project lead** |
| FN-04 | Credit-terms interest — terms editor summary sentence, bill "pay now or later" banner, interest run preview, Credit terms & interest screen with account mapping | FN-04-T01 | Plain-language terms sentence (en-CA / fr-CA) with late-interest fields; discount banner with both payment dates and the cost of waiting; "interest included" bill lines; run preview per customer with skipped reasons and the posting; four tabs with GL tie-out; five mapped accounts, audited |
| K-10 | Adjusted trial balance — grid with proposed-adjustment and adjusted columns, AJE drawer, adjustments list with Post selected, export and Send to working paper | K-10-T01 | Sorted TB (opening / debits / credits / closing) then Adj. Dr / Cr and Adjusted Dr / Cr; AJE chips per row; drawer prefilled from the row with book (both / accounting / tax) and journal type; balance and error states; Post selected through approval; export = screen; working-paper hook for L-03 — **sign-off pending: review with project lead** |
| K-06 | Management pack & engagement templates — pack builder with drag order and thumbnails, engagement template editor with placeholder chips, runs with draft watermark and publish | K-06-T01 | Section palette from the section registry (reports, KPIs, commentary, engagement report, app-registered sections such as FN-05 Financing and H-13 Inventory); drag / keyboard reorder; schematic page thumbnails; chips instead of raw placeholder syntax, unknown placeholder blocks publishing; published versions immutable; Draft — not for distribution watermark; published run frozen on its ledger snapshot; legal name required — **sign-off pending: review with project lead** |
| M-03 | Leave management — leave calendar (month / team), request modal with live balance preview, employee Leave balances tab with ledger and adjustment, approval inbox with bulk approve / reject | M-03-T01 | Legend with icons and words (never colour alone); pending shown dashed + "pending"; working days exclude weekends and the province's statutory holidays; balance preview with "Check" (negative allowed by policy) vs "Fix before continuing"; append-only ledger, adjustments with a required reason (audited); bulk approve of 10 in one action, reject with reason, no self-approval — **sign-off pending: review with project lead** |
| H-13 | Management KPIs — KPI grid, tile states, detail drawer with threshold editor and cost-account mapping, mobile, K-05 widget and K-06 pack section | H-13-T02 | Tiles grouped Profitability / Efficiency / Risk with value, change vs compare period, sparkline and threshold chip in words; "Default formula" badge until a client formula is approved; n/a with the reason and the action (map fixed costs); drawer with formula, version, inputs per data source, trend with table, threshold editor; audited cost-account mapping; 375 px column — **sign-off pending: review with project lead** |
| FN-05 | Finance reports — loan continuity with drill-down, interest by loan (accrued vs paid), side-by-side books with tax-adjustment suggestions and balance-sheet current portion, Finance KPI tiles with widget and pack section | FN-05-T01 | K-01 runner with book switch; current / long-term split from the active schedule; GL tie-out strips; draft K-07 journal for not-deductible penalties; presentation-only reclassification; seven Numo9-default finance KPIs — **sign-off pending: review with project lead** |
| H-12 | Margins & pricing — margins pivot with drill, contribution waterfall with table alternative, price scenario editor, compare view, apply step | H-12-T01 | Group by SKU / category / location / customer with sticky totals; CM = revenue − (COGS + other variable costs), fixed costs excluded; waterfall with a table alternative and “−” labels; scenario editor side by side with signed deltas, elasticity explainer (default 0), rounding to price points, guard rails per line, “Estimate” label and projection disclaimer; compare up to 3; apply with explicit price list + effective date + preview, old prices end the day before, permission and audit, bulk job with per-row results — **sign-off pending: review with project lead** |
| M-01 | Employee & contractor master — employee list, profile with tabs, add-employee wizard, MaskedField states | M-01-T01 | List with Employees / Contractors tabs, saved views, filter chips, column chooser, export without SIN, empty and gated states; profile header with status chip, nine tabs on `Alt+1..9`, unsaved-changes guard, province-of-employment history; four-step wizard (essentials → TD1 placeholder → bank optional → invite) with inline SIN errors; masked / re-authentication / revealed-with-countdown / no-permission / empty / error states and the reveal audit — [M-01 section](#m-01-employee-contractor-master-m-01-t01) |
| M-02 | Departments, positions & org chart — department tree editor, org chart (chart and list views), assignment panel | M-02-T01 | Tree with drag handles and keyboard move, loop refusal, cost-centre (tracking) field, positions with FTE and pay grade, archive blocked while assigned, undo toast; zoomable chart with search, as-of date, collapse over 50, dashed secondary manager, list alternative; primary / secondary assignments with effective dates, manager-loop refusal, history — [M-02 section](#m-02-departments-positions-org-chart-m-02-t01) |
| G-08 | Corporate tax — computation waterfall, inputs and tax profile, version diff, confirm with provision preview | G-08-T01 | Tax-book badge; "Estimate for accountant review" until confirmed; eight sourced, expandable steps (accounting NI → Schedule 1 by category → NI for tax → loss applied → federal SBD / general → provincial by allocation → total, paid, balance and due date → next-year instalments); input chips (CCPC, business-limit share, province allocation, loss to apply, instalments paid); out-of-date banner; "what changed" diff by step; confirm dialog with the provision journal preview, accountant attestation and lock refusal; reconfirm posts the difference only — **sign-off pending: review with project lead** |
| K-08 | Tax-purpose statements — tax income statement with income-tax popover, side by side with explanation rows, tax balance sheet (UCC, current tax payable, loss carry-forward), stale / draft / no-computation / no-CCA / short-year / loss-year banners | K-08-T01 | TAX BOOK badge and purple accent; tax year picker aligned with the financial year; Tax · Side by side switch; Accounting · Adjustments · Tax columns reconciling per line; expandable plain-language explanation per Schedule 1 category with its journals; income-tax line from the confirmed G-08 computation (popover with the computation summary and link), "Draft estimate" otherwise; assets at UCC with the book value → UCC reconciliation; loss carry-forward disclosure; PDF / XLSX — **sign-off pending: review with project lead** |
| N-13 | Statutory holidays — holiday calendar editor (per province / territory and year, observed day, organisation holidays, hide for us, platform console) and the pay-run "Statutory holidays in this period" panel | N-13-T01 | Calendar is data (seeded from each employment-standards statute, client to confirm) shown with the observed day off when a holiday falls on a weekend; organisation additions / hidden days per organisation, reason required, audited; missing year named, never silent; run panel lists the holidays of the period per province, each employee eligible or not with the reason, the formula from the rule data with its arithmetic, premium for hours worked, an amber "Check" while the rule is unconfirmed — [N-13 section](#n-13-statutory-holiday-calendar-and-run-panel-n-13-t01) — **sign-off pending: review with project lead** |
| N-02 | Pay schedules & runs — 5-step pay-run wizard (Period with pre-flight checks, Hours & earnings grid with stale banner, Review with variance panel, Approve with limit indicator / routing / self-approval block, Post & pay with typed confirmation and result card) and the persistent summary rail | N-02-T01 | Stepper with words + numbers (never colour alone); summary rail on every step (gross, deductions, net, employer cost, cash needed, approval amount = gross + employer cost, tables in use); red "Fix before continuing" blocks Next with the reason, amber "Check" doesn't; stale banner inline, Recalculate on `Ctrl+Enter`; joiners / leavers pro-rated by calendar days with the arithmetic shown; approval limit bar in words, over-limit sends the run to the named approver, preparer ≠ approver; posting needs the period typed exactly, a run posts once, links to features not built yet are disabled "Available after …" — [N-02 section](#n-02-pay-schedules-runs-n-02-t01) — **sign-off pending: review with project lead; usability test with 2 users pending (needs people)** |
| N-11 | Worker classification — questionnaire with factor cards, determination card with suggestion, reasons and history, classification badge on the worker list and profile | N-11-T01 | Six CRA factors (version 1, client to confirm), one card per factor with Yes / No / Not sure, guidance, Québec note, optional evidence and progress; the suggestion (employee-leaning / contractor-leaning / inconclusive) shows its "why" list and is never a decision — the user confirms the outcome with an effective date and a required reason, audited; disclaimer "not legal or tax advice"; badges with icon + word (Undecided, In progress, Employee, Contractor, Needs review) — **sign-off pending: review with project lead** |
| M-04 | Onboarding / offboarding — onboarding checklist on the profile with task drawer, TD1 helper (federal + provincial), offboarding wizard (last day, final pay, access, ROE, review) | M-04-T01 | Checklist created on hire / termination from the organisation's template (owner role, due = anchor date + offset, required flag), progress with icons and words, complete or skip with a note (audited); TD1 lines with guidance, totals and claim code from the payroll edition, flags (more than one employer, non-resident, exempt), signed copy upload, "TD1 missing" falls back to the basic personal amount; direct deposit verified by someone other than the submitter; offboarding creates the final-pay off-cycle run draft, ROE draft, offboarding checklist and ends self-service 90 days after the last day — **sign-off pending: review with project lead** |
| M-05 | HR documents & letters — template editor (merge-field picker, live Letter preview, EN / FR slots, versions), generate dialog with the missing-field check and delivery, policy library with acknowledgement % | M-05-T01 | Merge tags only from the registry (unknown tag or SIN / bank refused with the tag named, never executed); preview on Letter with 0.75 in margins and the organisation's logo / accent; saving a changed body makes a new version, letters keep theirs; letter language = the employee's, French slot falls back to English with an amber "Check"; missing fields listed by name with fix links before anything is generated; PDF always saved to the employee's Documents, email optional; policy acknowledgement % = current version ÷ active employees, new version resets — [M-05 section](#m-05-hr-documents-letters-m-05-t01) — **sign-off pending: review with project lead** |
| N-03 | Earnings, deductions & benefits — types grid with treatment chips, T4 / RL-1 box and code picker, employee Benefits & pay items tab with next-run preview, automobile benefit calculator | N-03-T01 | Category tabs; treatment flags as icon + word chips (Tax, QC, CPP/QPP, EI, QPIP, Vac); system types locked except name, account and box within the rules; refusals name the cause and the fix (non-cash benefit not insurable, reimbursement not taxable, taxable benefit needs a box or code, deduction not pensionable); picker searchable by box number and words, T4 / T4A / RL-1 tabs, "Not reported" chosen explicitly; effective-dated pay items (current / scheduled / ended) with the taxable / pensionable / insurable bases of the next run; calculator shows every step and takes its rates from the edition in force — [N-03 section](#n-03-earnings-deductions-benefits-n-03-t01) — **sign-off pending: review with project lead** |
| N-08 | Year-end slips — year-end hub (tax year, status, stepper, due-date and e-file notice, readiness cards per slip type, needs-attention list with fix links, transmitter, downloads, Generate), readiness card states with the CPP / EI (PIER-style) review and an item drawer, slip review grid with totals = Summary and the Summary rail (deductions vs remittances, difference), amend / cancel a filed slip with the history | N-08-T01 | One slip per worker per province of employment; red "Fix before continuing" blocks Generate, amber "Check" doesn't; slip totals = Summary, remittances from N-07 with the difference shown; due date = last day of February moved to the next business day; > 5 slips of a type = e-file notice (Numo9 prepares the XML, never files); amended (A) / cancelled (C) slips with a required reason, the original kept read-only; SIN masked everywhere — [N-08 section](#n-08-year-end-slips-n-08-t01) — **sign-off pending: review with project lead** |
| N-07 | Remittances — calendar with due markers and list, PD7A-style summary card, record-payment dialog, disabled Pay from Numo9 | N-07-T01 | Remitter type per RP account with effective dates; periods and due dates per type as data with the next-business-day roll (federal holidays, observed days); amount = Σ liability postings of runs by pay date, Québec apart; status chips Open / Due / Overdue / Paid with icon + word; recalculated-after-payment flag with the balance; Pay from Numo9 visible but disabled "available in Tax payments"; manual record payment (reference, date, bank) posting Dr liabilities / Cr bank once — [N-07 section](#n-07-remittances-n-07-t01) — **sign-off pending: review with project lead** |
| M-06 | Employee self-service (web, mobile first) — home cards (Latest pay, Vacation balance, Documents, Submit claim, Timesheet), pay stubs list and stub view, leave, expense claims and timesheets in employee scope, profile with change requests, invitation acceptance and first-login tour | M-06-T01 | 360 px first with 48 px touch targets and a bottom tab bar; take-home pay first, "Net pay" as the secondary term; every screen shows only the signed-in person's own worker record (another worker's id is a 404 page); leave, claims and timesheets reuse the M-03, E-04 and J-02 components without the person picker; address and emergency contact apply at once (audited), direct deposit and TD1 go to HR when the organisation requires approval and apply from the next unprocessed pay run; tour of 4 steps, dismissible and remembered — [M-06 section](#m-06-employee-self-service-web-m-06-t01) — **sign-off pending: review with project lead; usability test with 5 employees is M-06-T13** |
| N-05 | Stubs & register — pay stub print layout (Letter, 0.75 in margins), mobile stub, payroll stub list and viewer with versions / re-issue, payroll register by department with drill-down to the run line and the journal and the per-account tie-out | N-05-T01 | Stub figures = the posted run line, current + YTD per item (same employer, tax year, posted runs), net to the cent; statutory deductions first; bank as •••• 1234 only; vacation balance from the leave ledger; EN / FR by the employee's language; stubs only after posting, one job for the run, a re-issue makes v2 and keeps v1; register rows = employees grouped by department, columns = items, totals; register by GL account = posted payroll journal, a difference is a red alert — [N-05 section](#n-05-stubs-register-n-05-t01) — **sign-off pending: review with project lead** |
| N-10 | Practice payroll — the practice "Payroll" view of assigned organisations (next pay date, run, status, remittance due, run button), the V-04 "Payroll due / remittances due" tile with its drill-down and the organisation the run button opens, "on behalf of" in approvals and the audit log, the organisation's practice payroll access setting | N-10-T01 | Only organisations assigned to the specialist (directly or through a group) where they have payroll access; sorted by urgency; Run payroll opens the organisation's own wizard with the due period pre-selected, no banner; every write by practice staff logged "on behalf of" the practice; the owner approves unless the organisation delegates approval; SIN reveal off unless granted; approval limits apply — [N-10 section](#n-10-practice-payroll-n-10-t01) — **sign-off pending: review with project lead** |
| W-01 | Developers settings & developer portal — API keys (scope picker by product, reveal once, typed revoke), OAuth apps and consent screen, webhooks (events, secret rotation, test event, delivery log with redeliver, disabled panel), request log, sandbox, /developers portal with quick starts and the rendered reference | W-01-T02 | Scopes = products with the package gate shown, secrets shown once, typed confirmation for revoke / delete, webhook health explicit with the plan microcopy, request log 30 days without bodies, test keys only in the sandbox — [W-01 section](#w-01-developers-settings-and-developer-portal-w-01-t02) — **sign-off pending: review with project lead** |

## 1. Application shell

![Application shell, desktop](wireframes/01-shell-desktop.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Brand mark | Links to the current organisation's Home (or the practice directory in `/p/…`) |
| 2 | Org switcher + practice badge | Shows the active organisation; menu lists the 5 recent organisations, a search box and "Open directory" (A-01-T14). The badge names the acting practice |
| 3 | Top navigation | Task-first modules that exist in Phase 0: Home · Contacts · Accounting · Documents · Settings. Active item: yellow text and underline on black. Later phases add Sales, Purchases, Banking, Tax, Payroll, Inventory, Reports |
| 4 | Search / quick-create | Command palette `Ctrl/⌘+K` (A-09); "+ Create" opens quick-create with shortcuts (`N I`, `N C`, `N J` …) |
| 5 | Job tray · notifications · help · user menu | Job tray icon (background jobs), bell (`Shift+N`), help/shortcuts (`?`), avatar menu (Profile, Preferences, Log out) |
| 6 | Breadcrumbs | Organisation › module › page; every crumb is a link; trial chip ("Trial — 23 days left") sits at the end of this bar |
| 7 | Content | Module screen; no promotional banners inside working screens (gap 12) |
| 8 | Job tray panel | Running and recent jobs with progress |
| 9 | Notification centre | Drawer, grouped by day, mark as read |

![Application shell, mobile 360 px](wireframes/02-shell-mobile.svg)

Below 1024 px the top navigation collapses into a menu button (44 × 44 px) that opens a drawer with
search, the module list and the practice links; the org switcher truncates the name; the bell and
user menu stay visible. No horizontal scroll at 360 px.

## 2. Organisation directory (practice workspace)

![Organisation directory](wireframes/03-directory.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Saved views rail | Personal and shared views; selected view highlighted |
| 2 | Search + filter chips | Search name, BN, owner, tag (`/` focuses); chips: Package, Status, Province, Fiscal year end, GST cycle, Group |
| 3 | Grid settings | Column chooser, density (comfortable/compact), save view |
| 4 | Bulk bar | Appears when rows are selected: Add to group, Tags, Assign staff, Message, Export |
| 5 | DataGrid | Virtualised; columns Organisation, BN, Province, Package, Status, FYE, Overdue, Assigned; `Space` select, `Enter` open, `B` bulk bar |

States: first-run empty state ("Create your first organisation" + "Open a demo"), no results, loading
skeleton, error with retry.

## 3. Settings — General

![Settings, General](wireframes/04-settings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Settings navigation | Deep links `/o/:org/settings/{general, registrations, lock-dates, users-roles, email-domain, subscription, numbering, custom-fields, audit-log}`; each module's gear links its own section (gap 3) |
| 2 | Sticky save bar | Appears on first change: "You have unsaved changes", Discard, Save settings (`⌘S`); leaving with unsaved changes asks first |

Form uses Province picker and Postal code input; "On this page" anchors on wide screens.

## 4. Contacts

![Contacts](wireframes/05-contacts.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Role tabs | All contacts / Customers / Suppliers with counts; the page title follows the tab (gap 19) |
| 2 | DataGrid | Name, Role, Email, Phone, Province, Balance owing, Overdue |
| 3 | Empty state | Explains the next step with two actions: New contact, Import contacts |

## 5. Chart of accounts

![Chart of accounts](wireframes/06-chart-of-accounts.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tree grid | Headers (Assets, Liabilities, Equity, Revenue, Expenses) collapse; columns Code, Name, Type badge, GIFI, Tax default, Balance; archived toggle |
| 2 | Health check | Accounts without a GIFI code, unreconciled bank accounts, duplicates |

`N A` creates an account.

## 6. Journal (basic, C-02 test path)

![Journal](wireframes/07-journal.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Date (forgiving input, displayed `26 Oct 2026`), Narration, Book (Both / Tax / Management), Number (auto) |
| 2 | LineGrid | The shared document line editor (A-10-T11): account picker, description, tax, debit, credit; arrows move, `Enter` on the last row adds a line, drag to reorder |
| 3 | Balance message | Names both totals and the difference (§3.5 microcopy); Post is disabled until the difference is $0.00 |

`⌘Enter` posts; the posted journal gets its number and a "Reverse" action.

## 7. Platform console

![Platform console](wireframes/08-console.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | KPI tiles | MRR, active organisations, trials, founding offer counter ("786 of 1,000") |
| 2 | Charts | Trial funnel and churn; empty data renders as 0, never "—k" |
| 3 | Organisations grid | Organisation, Practice, Package, State, Founding #, MRR |

Console navigation: Metrics, Practices, Organisations, Products, Packages & prices, Promo codes,
Founding offer, Demo manager, Feature flags, Impersonation log, Jobs.

## 8. Package editor (U-02-T01)

U-02 adds three console frames: the package editor, the price timeline with its schedule dialog and
the promo-code list. Sample data: a "Growth" package (names are client data, entered by the
Platform Owner — never code).

![Package editor](wireframes/09-package-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header actions | Status chip (Draft / Active / Retired); History (record history drawer, audit A-04); Save draft; Activate package (draft → active) or Retire package (active → retired). Activating with no product is refused with a message, never a disabled button without reason |
| 2 | Product cards | One card per sellable product (main and active companion apps) with a switch; planned companion apps are greyed and can't be switched on; Practice and Client portal are free and part of every package (not toggled) |
| 3 | Limits | Organisation users (number or Unlimited); practice users are never counted |
| 4 | Founding offer | Switch: the package is eligible for the founding-1,000 offer (U-08) |
| 5 | Live preview | The public pricing card exactly as the website (Q-01) will show it, from the unsaved form: name, description, monthly/annual toggle, current price, products, user limit, founding badge |
| 6 | States | Empty list (first package), refused activation, field errors under each field (the API's field form) |

Retired package: a notice says it is hidden from sign-up and how many organisations keep their
subscription. Delete is offered for drafts only and is refused while anyone subscribes (retire instead).

## 9. Price timeline and schedule dialog (U-02-T01)

![Price timeline](wireframes/10-price-timeline.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Timeline per interval | Monthly and Annual rows; each price version is a bar from its start date to the next version's start (no end = open); the version in force today is highlighted |
| 2 | Today marker | Red line with today's date; versions after it are "Scheduled" and can be deleted until they start |
| 3 | Schedule a price change | Interval, new price (CAD, before GST/HST), start date (today or later) |
| 4 | Impact | "N subscriptions affected at their next renewal" — the count comes from the API for the chosen package, interval and date; renewals before the date keep the old price; grandfathered subscriptions never change |

A started price is never edited (Stripe prices are immutable): a change is always a new version.
Two versions can't overlap; the API's error is shown in the dialog.

## 10. Promo codes (U-02-T01)

![Promo codes](wireframes/11-promo-codes.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New promo code | Opens the create dialog |
| 2 | Usage bar | Redemptions ÷ maximum ("7 of 10"); no maximum → "3 · no limit" |
| 3 | Status and Expire | Active / Used up / Expired; Expire ends an active code now (redemptions already made are kept) |
| 4 | Create dialog | Code (case-insensitive, unique), percent or fixed amount (CAD), duration (once, number of months, forever), maximum uses, expiry date, package restriction (empty = every package) |
| 5 | States | Empty list, field error (code taken), load failure, refusal for anyone without `platform.catalogue.manage` |

## 11. Contacts list with role tabs (B-01-T01)

B-01 adds three frames: the contacts list with every role tab, the contact form with the live
duplicate panel and the merge dialog. They extend frame 4 (A-10-T02), which showed only All /
Customers / Suppliers. Sample data is Canadian (Ontario and Quebec contacts, CAD and one USD
contact); contact numbers use the `C-0001` pattern.

![Contacts list with role tabs](wireframes/12-contacts-list-roles.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Role tabs | All contacts · Customers · Suppliers · Contractors · Agencies · Archived, each with its count. The page title, the browser tab title, the breadcrumb, the intro line and the primary button follow the tab ("Customers", "New customer") — gap-19. Roles are set on the contact, never inferred from transactions, so a new customer appears under Customers at once. Employees are reached from People/HR, not a tab here |
| 2 | Saved views | Personal and shared views (filters, columns, sort) per tab |
| 3 | Search, filter chips, column chooser | Search name, email, BN, tax ID, contact number (`/` focuses; accents ignored: "erable" finds "Érable"); chips Province, Currency, Credit mode; Columns and Save view |
| 4 | DataGrid | Number, Name, Roles, Email, Province, Currency, Credit limit (with warn/block), Balance owing; `Enter` opens; row actions Open, Edit, Archive, Merge with… |
| 5 | Bulk bar | Archive, Merge (exactly two selected), Export, Add role |
| 6 | States | Empty tab explains the role and offers New / Import; Archived tab: archived contacts keep their history and can be restored (archive = soft delete, never a hard delete) |

## 12. Contact form and live duplicate panel (B-01-T01)

![Contact form with duplicate panel](wireframes/13-contact-form.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | On this page | One page with section anchors: Details, People, Addresses, Financial, Sales defaults, Purchase defaults, Tax & compliance, Portal, Custom fields; the current section is highlighted while scrolling |
| 2 | Role chips | Customer, Supplier, Employee, Contractor, Government agency; at least one is required ("Choose at least one role.") |
| 3 | Details | Display name (required), contact number (next from the sequence, editable, unique), legal name, language (EN/FR for documents), Business Number (9 digits, check digit), Tax ID |
| 4 | Possible duplicates panel | Appears within 300 ms after typing stops (debounced) on display name, email, BN or tax ID: name similarity ≥ 60 % (accents and case ignored) or an exact email / BN / tax ID match; each row says why it matched and offers Open, Merge…, Ignore. A warning, never a block: same name in another province is shown, saving is still allowed. Announced once to screen readers (`role="status"`) |
| 5 | People | Unlimited people; one primary (★); "include in emails" per person |
| 6 | Addresses | Billing and shipping (shipping "Same as billing" by default). Canada: Province dropdown (13) and Postal code `A1A 1A1` checked against the province; other countries: Region and Postal code as free text. The province's tax hint is shown (QC → GST + QST, ON → HST 13 %) and resolved to a tax code by G-02 |
| 7 | Financial | Currency (ISO 4217, CAD by default), credit limit with Warn / Block segmented control and its explanation, statement preference |
| 8 | Defaults and compliance | Sales/purchase account, payment terms (master list), amounts are; T4A flag; exemption certificate (file, number, expiry); portal access; custom fields defined in Settings (text, number, date, select; up to 30) |
| 9 | Sticky save bar | "You have unsaved changes", Cancel, Save contact (`⌘S`); field errors under each field |

## 13. Merge contacts dialog (B-01-T01)

![Merge contacts dialog](wireframes/14-contact-merge.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Keep / merge in | The contact to keep is chosen first (the older one by default); the columns can be swapped |
| 2 | Field chooser | One row per field with a radio per side; roles can be kept as the union of both |
| 3 | What moves | Counts of every record that points at the merged contact (invoices, bills, credit notes, journal lines, people, attachments) from the merge registry; the merged contact number stays as an alias; its history shows on the kept contact |
| 4 | Refusal | Contacts in different currencies can't be merged (message names both currencies); other refusals the same way, never a disabled button without reason |
| 5 | Merge | Runs in one transaction: if any step fails nothing changes; the merge is in the audit log |

## 14. Organisation directory states (V-01-T01)

UX brief: [Organisation directory — UX research brief](directory-ux-brief.md).

![Organisation directory states](wireframes/15-directory-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | First run | The practice has no organisations: "Create organisation" (primary, focused first) and "Open demo" |
| 2 | No results | Says what was searched and filtered; "Clear search and filters"; archived organisations are hidden unless "Show archived" is on |
| 3 | Loading | Skeleton rows at the grid's row height; "Loading organisations" in the live region |
| 4 | Error | "The directory didn't load", Try again (keeps the search and filters), Report problem |

## 15. Directory saved views, filters with counts, column chooser (V-01-T01)

![Directory saved views, filters and column chooser](wireframes/16-directory-views-columns.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Saved views rail | The user's own views, stored on the server (they follow the user after logout/login and on another device); one can be the default; item menu: Update with changes, Rename, Set as default, Delete. A view with unsaved changes reads "(changed)" |
| 2 | Filters panel | Package, Status, Province, Fiscal year end, GST/HST cycle, Payroll, Overdue items, Unfiled returns, Show archived. Each option shows the number of organisations the list would show with that option added (every other filter applied); zero options stay, dimmed |
| 3 | Column chooser | Shared `@numo9/ui` component: show/hide and reorder (drag handle or `Alt+↑/↓`); the Organisation column always stays; order and visibility are saved in the view |

## 16. Go to organisation and keyboard map (V-01-T01)

![Go to organisation and keyboard map](wireframes/17-org-goto.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Go to organisation | `Ctrl/⌘+K` anywhere in the app; the same search as the directory (accent-insensitive name, BN with or without spaces, owner, tag); matches highlighted; `Enter` opens, `Ctrl/⌘+Enter` opens in a new tab, `Esc` closes and returns focus |
| 2 | Keyboard map | `/` search, `↓` into the rows, `↑/↓ PgUp/PgDn Home/End` move, `Enter` open, `Ctrl/⌘+Enter` new tab, `F` filters panel, `Ctrl/⌘+K` go to organisation |

## 17. Import contacts — step 1, Upload (B-03-T01)

B-03 adds a four-step wizard (Upload → Map columns → Review → Import) reached from the contacts list
(Import in the bulk bar and in the empty state, frame 11) and, with the same frames and other field
names, from the chart of accounts (C-01-T13). Every step shows the step bar; Back keeps what was
chosen; nothing is saved before the last step. Sample file: a Quebec client list exported from an
old system with French headers, saved in Windows-1252.

![Import contacts, step 1: upload](wireframes/18-import-upload.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Step bar | Four steps, the current one in black, finished ones with a check; steps can't be skipped. The live region announces "Step 1 of 4, Upload" |
| 2 | Drop zone | Drag and drop or Choose file (keyboard: `Enter`/`Space`); `.csv` and `.xlsx`, up to 25 MB (A-06 limit); the encoding is detected (UTF-8, UTF-8 with BOM, Windows-1252) — never asked |
| 3 | File contents | Contacts (one row per contact) or People at contacts (one row per person, linked by contact number or External ID, no limit per contact — B-03-T09) |
| 4 | Saved mapping | "Detect from the file's headers" by default; a saved mapping of the organisation is chosen automatically when the headers are the same; the list shows how often each was used |
| 5 | Template and rules | Download the CSV or Excel template (headers = the mapping fields, B-03-T13); the matching rules in plain words: External ID, then contact number, never the name; blank cells leave fields unchanged; `__CLEAR__` empties a field; formulas import their values |
| 6 | Errors | Wrong type, empty file, too large, no header row: the message says what to do ("Save it as .csv or .xlsx and try again"); Next stays enabled and explains on click rather than being disabled without a reason |

## 18. Import contacts — step 2, Map columns (B-03-T01)

![Import contacts, step 2: map columns](wireframes/19-import-map.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Step bar | As frame 17; the subtitle summarises the file: name, rows, columns, detected encoding, header row |
| 2 | Columns | One row per column of the file, in file order, with the first three non-empty sample values |
| 3 | Numo9 field | A select per column, pre-filled by auto-suggest (B-03-T03): English and French field names and synonyms, accents and case ignored ("Courriel" → Email, "NE" → Business Number, "Code postal" → Billing postal code); "Don't import" when nothing fits |
| 4 | Match confidence | Exact / Exact (FR) for a known header, Similar for a fuzzy match (to check), You chose after a manual change, No match. Similar matches are listed first in the screen-reader summary |
| 5 | Match keys and required fields | Rows match existing contacts by External ID, then contact number; Business Number only when switched on, and only when the first two are empty; never by name, so a renamed contact is updated (gap-21). Display name must be mapped |
| 6 | Save this mapping | Name the mapping; stored per organisation and entity (`ImportMapping`); the next file with the same headers maps itself |
| 7 | Validation | A field can be mapped from one column only; the message names both columns and the field |

## 19. Import contacts — step 3, Review the dry run (B-03-T01)

![Import contacts, step 3: review the dry run](wireframes/20-import-review.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Step bar | "A dry run: nothing has been saved yet" |
| 2 | Counts | New, Updated, Unchanged, Errors — each count opens its tab; New + Updated is the number the Import button shows |
| 3 | Within the file | Duplicates inside the file (same External ID or contact number on two rows): every copy is an error naming the other rows |
| 4 | Tabs, search, errors CSV | Filter by action; search by row number, name or number; Download errors gives a CSV with the row number, the column and the reason |
| 5 | Rows | Row number, action chip, contact (name and number), how it matched, and each changed field as "before → after"; formatted values (postal code spacing) are shown as such; `__CLEAR__` shows as "cleared" |
| 6 | Errors | One plain-language reason per row (province/postal code mismatch, unknown currency, invalid email, BN check digit, duplicate in file) — B-03-T04 validators |
| 7 | Blank cells | States that blank cells changed nothing (non-destructive updates, gap-21) |
| 8 | Import | "Import N rows" (new + updated); rows with errors are skipped, never half-imported |

## 20. Import contacts — step 4, Import (B-03-T01)

![Import contacts, step 4: import progress and result](wireframes/21-import-result.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Step bar | Final step; leaving the page doesn't stop the import |
| 2 | Progress | Background job (A-08) with rows done / total and time left; percentage in a polite live region; each row is its own transaction |
| 3 | Job tray | The same job in the job tray; the bell notifies when it finishes (A-07) |
| 4 | Result | Created / updated / unchanged / skipped counts; every change is in the audit log with the file name and row number |
| 5 | Next actions | Open the created or updated contacts (filtered list), download the errors CSV, import another file. Re-importing the same file shows 0 new and 0 updated (gap-21) |
| 6 | Failure | If the job stops, the message says which rows were saved; Try again re-runs the dry run so saved rows show as unchanged |

## 21. Groups & tags — group tree (V-02-T01)

![Groups and tags — group tree](wireframes/22-groups-tree.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New group | Creates a group at the top level or, with a group selected, inside it; name required, unique among its siblings |
| 2 | Tree | Practice-scoped groups with organisation counts ("All organisations" and "No group" are views, not groups); drag a group onto another to move it with its sub-groups; a group can't go inside itself; depth 5 at most |
| 3 | Move to… | The keyboard alternative to dragging: search groups, `↑/↓` choose, `Enter` move, `Esc` cancel; the current parent is marked; refused moves say why (depth 5, inside itself) |
| 4 | Organisations of the group | The directory grid (V-01) filtered to the group, with Groups and Tags columns; an organisation can be in several groups |

## 22. Tag picker (V-02-T01)

![Tag picker](wireframes/23-tag-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search | Opens from "+ Tag" on a row (or the bulk bar); typing filters the practice's tags; `Space` toggles one |
| 2 | Create | When no tag has the typed name: "Create tag “…”" — created and applied in one step (`Enter`) |
| 3 | Colour | 12 accessible colours, each with its name; a tag always shows its name next to the colour (never colour alone); names are unique per practice, case and accents ignored |

## 23. Group staff panel and delete-group dialog (V-02-T01)

![Group staff panel and delete-group dialog](wireframes/24-group-staff.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Group staff | Staff assigned to a group can open every organisation in it and its sub-groups, including organisations added later; one role per person per group |
| 2 | Inherited access | "Access comes from" names the group that grants it; inherited rows (from a parent group) are changed on that group |
| 3 | Delete group | Practice admins only; the dialog counts what changes — organisations leaving the group (they stay in the practice), sub-groups moving up, staff assignments removed and the organisations people lose access to (those they can't reach another way); typed confirmation |


## 24. Contact activity timeline (B-02-T01)

![Contact activity timeline](wireframes/25-contact-timeline.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Activity tab | One timeline per contact: documents, payments, emails, notes and changes, newest first |
| 2 | Type filter | Chips per kind of event ("All" by default); search within the timeline |
| 3 | Rows | Date, event, reference, amount (contact's currency, blank when none), who; each row opens its record |

## 25. Statement preview and send (B-02-T01)

![Statement preview and send](wireframes/26-statement-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Options | *Outstanding* (as at a date) or *Activity* (a date range with opening balance); language defaults to the contact's |
| 2 | Preview | Exactly the PDF: Letter 8.5 × 11 in with 1 in margins, organisation and contact addresses, lines, aging buckets (Current, 1–30, 31–60, 61–90, 90+), amount due in the contact's currency |
| 3 | Send | Email to the contact's billing person with the PDF attached (A-07); subject and body in the contact's language |
| 4 | History | Every statement sent (date, type, recipients, who); it also appears on the activity timeline |

## 26. Supplier statement reconciliation (B-02-T01)

![Supplier statement reconciliation](wireframes/27-supplier-reconciliation.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Summary | Their balance, ours, the difference and what explains it (their lines without a bill, bills not on their statement) |
| 2 | Two columns | Their statement lines and our bills side by side; auto-match by invoice number, then by amount within ±3 days; unmatched highlighted |
| 3 | Manual match | Select one line on each side and match; notes on a line; the difference updates at once |
| 4 | Import | Their statement from CSV/XLSX with a column mapping (date, invoice number, amount, reference) or typed lines; lines added = rows in the file |

## 27. Platform console — organisations and detail (U-06-T01)

![Console organisations](wireframes/28-console-organisations.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Filters | Status, package, province, created (range); paged, 50 a page; demo organisations listed but marked |
| 2 | Detail | Status, package, province, created; subscription timeline (trial started, converted, renewed, read-only…) from the status history |
| 3 | Actions | *Open audit log* (the organisation's log, as platform staff) and *Sign in as a user…* (`platform.impersonate`) |

## 28. Platform console — audited sign-in as a user (U-06-T01)

![Audited sign-in](wireframes/29-console-impersonation.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Red bar | On every page while signed in as someone: who, which organisation, time left (counting down), the reason; *End session* |
| 2 | Start | One organisation only; reason required; 15 min to 2 h (default 30 min); everything done is in that organisation's audit log as "<user> — signed in by <staff>" |
| 3 | Blocked | Payment methods and billing, password, two-factor, email address, the console itself: refused while signed in as someone |

## 29. Platform console — metrics and feature flags (U-06-T01)

![Metrics and flags](wireframes/30-console-flags.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | KPI tiles | MRR (CAD, annual ÷ 12), active organisations, trials, conversion, churn, founding x / 1,000 — demo organisations never counted; each tile opens the organisations it counts (same number) |
| 2 | Feature flags | Everyone on/off, rollout %, chosen organisations and practices; a change applies on the next request; `/api/v1/me/flags` answers a user's flags |

## 30. Directory — bulk selection and actions (V-03-T01)

![Bulk selection](wireframes/31-bulk-selection.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Row checkboxes | One per row and one for the page; the selection survives paging and sorting |
| 2 | Selection bar | Appears at the bottom once something is selected: "27 selected on this page · Select all 1,240 matching" — *all matching* sends the directory query (search, filters), never a list of ids |
| 3 | Actions | Move to group, tags (add/remove), assign staff, settings (safe settings only), message the organisations, export (CSV/XLSX) |

## 31. Bulk action — preview (V-03-T01)

![Bulk preview](wireframes/32-bulk-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Nothing changed yet | The preview computes every change without writing anything |
| 2 | Counts | Will change / no change / no access (skipped) — every selected organisation is in one of them |
| 3 | Apply | Confirms and starts one background job; the first 50 changes are shown with the total |

## 32. Bulk action — progress and results (V-03-T01)

![Bulk progress](wireframes/33-bulk-progress.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Progress | Live counters (succeeded, skipped, failed, waiting); the job keeps running if the drawer is closed (job tray) |
| 2 | Cancel | Stops before the next organisation: done rows stay done, the rest are *cancelled* — never a silent partial result |
| 3 | Results | Every organisation has an outcome and a reason; filter by outcome; download the CSV |

## 33. Practice staff — list (V-05-T01)

![Staff list](wireframes/34-staff-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Dormant rule | A person who hasn't signed in for 60 days (configurable) is *dormant* — day 60, not 59 |
| 2 | Staff table | Name, practice role, organisations they can open, last active, status: active, dormant, suspended, pending invitation |
| 3 | Dormant widget | The practice admins' dashboard widget lists dormant staff with one-click *Suspend access* |

## 34. Practice staff — detail with heatmap (V-05-T01)

![Staff detail](wireframes/35-staff-detail.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Heatmap | One square per day for 12 months; colour scale **and** the number in the tooltip (never colour alone); counts = the audit log's changes by that person |
| 2 | Table alternative | The same numbers as a table (screen readers, exact values) |
| 3 | Suspend / Remove | Suspend keeps the history and blocks access; remove revokes every organisation; the last practice admin can't be removed or suspended |

## 35. Practice staff — assignments (V-05-T01)

![Staff assignments](wireframes/36-staff-assignments.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Organisations | Direct assignments: search to add, remove — effective on the next request |
| 2 | Groups | Group assignments with their role (every organisation filed in the group or its sub-groups) |

## 36. Practice home — cross-organisation dashboard (V-04-T01)

![Practice home](wireframes/37-practice-home.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | My organisations / All practice | Practice-wide roles choose; other staff always see their own organisations. The choice is part of every drill link |
| 2 | Cards | Large number, label, link. Phase 0: trials ending within 7 days, organisations without a BN, without a lock date, read-only, dormant staff (admins). The link opens the directory with the same filters (shareable URL): its count equals the card's number. Zero renders "0" |
| 3 | Card error | A provider that fails shows its own error with **Try again**; the other cards and the page still load (Xero gap #5, "Unable to load") |
| 4 | Deadlines (next 30 days) | Date, what, organisation (link). Filled by later phases (GST/HST G-03a, payroll N-07); until then "No deadline in the next 30 days" |
| 5 | Workload | Organisations per staff member (direct and through groups, as the directory counts them) and open tasks (0 until tasks exist), as bars with the number written |
| 6 | Customise | Move cards up/down and hide/show them; saved per person and practice |


## 37. Banking home — account cards and states (F-01-T01)

![Banking home](wireframes/38-banking-home.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Add account | Opens the add-account side-sheet (wireframe 38). Spend money opens the form (40) for the first account |
| 2 | Account card | Type icon, name, institution and currency; **ledger balance** (always the ledger, never edited); the statement balance and its date when one was entered; last activity. Opens the account (39). A credit card or line of credit reads "owed" |
| 3 | Reconciliation chip | "Not reconciled — optional": reconciliation never blocks anything (Xero gap #27) |
| 4 | Empty state | No account yet: explains that no feed is needed; **Add account** |
| 5 | Loading | Skeleton cards while balances load |
| 6 | Error | Balances couldn't be loaded — **Try again**; nothing else on the page is blocked |
| 7 | Archived account | Shown under "Archived", greyed: hidden from pickers, kept in reports; **Restore** |

## 38. Add bank account — side-sheet (F-01-T01)

![Add account](wireframes/39-bank-add-account.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Type | Segmented control: Chequing, Savings, Credit card, Line of credit, Loan, Cash, Clearing — with a plain-language line under it ("Money you keep at the bank and pay from: a current asset"). The type decides the ledger account it creates (F-01-T03) |
| 2 | Name | Required, unique in the organisation |
| 3 | Institution | Canadian bank list with search; free text allowed |
| 4 | Currency | CAD by default; fixed once the account has transactions |
| 5 | Add account | Creates the account and its ledger account in one step (< 30 s); last 4 digits optional, stored encrypted, shown masked |
| 6 | Success toast | "… is ready." with the next action **Record a transaction** |

## 39. Bank account — detail (F-01-T01)

![Bank account](wireframes/40-bank-account-detail.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Ledger balance | The ledger account's balance (posted lines); red below zero |
| 2 | Statement balance | Optional, with its date; never changes the ledger |
| 3 | Actions | Spend money, Receive money, Transfer (a credit card paid from chequing is a transfer, not a spend) |
| 4 | Transactions | Date, contact or narration, reference, spent, received, running balance; opens the journal |
| 5 | Settings | Rename, institution, last 4 digits; archive; delete only while it has no transactions ("has 1 transaction — archive instead") |

## 40. Spend money / Receive money (F-01-T01)

![Spend money](wireframes/41-spend-receive-money.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Spend / Receive | One form, two directions; quick-create N S / N R |
| 2 | Tax inclusive / exclusive | Changes how the line amounts are read; totals recalculate |
| 3 | Lines | Description, account, tax code (purchase codes for a spend, sales codes for a receipt — the others are filtered out), amount |
| 4 | Cash guard | The C-03 chip when the account would go below zero; blocked / adviser reason as on journals |
| 5 | Attachment | Drop the receipt; the C-03 attachment rules apply |

## 41. No bank account — dashboard prompt (F-01-T01)

![No bank prompt](wireframes/42-no-bank-prompt.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Prompt | "Add your first bank account": on the dashboard and on Banking only, while the organisation has none; nothing is blocked |
| 2 | Dismiss | Hides it for this person (persistent but dismissible) |

## 42. Tax codes — list (G-01-T01)

![Tax codes](wireframes/43-tax-codes-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Sales / Purchases tabs | Separate lists per side, with counts: a sales line never offers a purchase code (gap-07) |
| 2 | Type badge | Taxable, Zero-rated, Exempt, Out of scope — zero-rated ≠ exempt ≠ out of scope (gap-08) |
| 3 | Show expired rates | Off by default: ended rates (NS HST 15 % to 31 Mar 2025, MB RST 8 % to 30 Jun 2019) are hidden and can't be picked on a later document |
| 4 | Effective timeline | Start → end of each version; the current version is solid, ended ones grey; "Used on" counts posted lines |
| 5 | New tax code | Opens the editor (wireframe 44); a code used on posted lines is archived, never deleted |

## 43. Tax code editor (G-01-T01)

![Tax code editor](wireframes/44-tax-code-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header fields | Code, name, side, type, province; side and type decide which components fit (a sales code can't hold a purchase-only component) |
| 2 | Components | Component builder: rate (numeric 7,4), authority, control account; add or remove components |
| 3 | Recoverable % | Partial ITC/ITR (e.g. meals 50 %); resolution line › account › code (G-01-T05) |
| 4 | Live example | "100.00 → HST 13.00; recoverable 6.50; added to the expense 6.50" — the same numbers as the server's calculation |
| 5 | Effective from | Editing components creates a new version from this date; posted lines keep the old version |


## 44. Statement import — upload (F-02-T01)

![Statement upload](wireframes/45-statement-upload.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Stepper | Upload → Map columns → Preview → Confirm; nothing is written until Confirm |
| 2 | Drop zone | CSV, OFX, QFX, QBO, XLSX up to 50 MB; format and encoding (BOM, Latin-1) are detected, never assumed |
| 3 | Bank help | Where each Canadian bank puts its export; OFX/QFX is recommended |
| 4 | Detected | Format, delimiter, row count; a saved mapping that matches the columns is chosen automatically |
| 5 | Error state | Unsupported file (PDF, image): plain reason and what to download instead |
| 6 | Large-file state | Above the inline limit the parse runs as a background job (job tray + notification); the person can leave the page |

## 45. Statement import — map columns (F-02-T01)

![Statement mapping](wireframes/46-statement-mapping.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Saved mapping | Mappings are saved per bank account and reused on the next import |
| 2 | Format options | Date format is declared, amounts as one signed column or Money in / Money out; skip header rows |
| 3 | Mapping grid | First rows of the file; a role per column (Date, Amount, Description, Payee, Reference, Ignore) |
| 4 | Required roles | Date, an amount and Description must be mapped before Preview is enabled; ambiguous dates are never guessed |
| 5 | Row warning | Rows that don't parse are listed with the reason and are skipped, not silently altered |

## 46. Statement import — preview (F-02-T01)

![Statement preview](wireframes/47-statement-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status groups | New / Duplicates / Errors with counts; each chip filters the table |
| 2 | Statement period | Period and closing balance from the file, when present |
| 3 | Same-day lines | Identical lines on the same day are both kept (sequence number) unless the bank's FITID marks them the same; true re-imports are duplicates with the batch they came from |
| 4 | Skip errors | Imports the valid lines only; the button shows how many lines will be created |

## 47. Statement imports — history (F-02-T01)

![Statement history](wireframes/48-statement-history.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | Imports tab on the account; statement lines show an uncoded count |
| 2 | History rows | File, format and mapping, period, new/duplicate counts, who imported; Undo per batch |
| 3 | Undo refused | A batch with matched lines can't be undone until they're unmatched; the lines are named |
| 4 | Toast | After an import, "Undo import" is offered straight away |

## 48. Transfer money dialog (F-06-T01)

![Transfer dialog](wireframes/49-transfer-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Dialog | Compact dialog; Alt+T opens it anywhere in Banking |
| 2 | Preset chips | "Between my accounts", "Fund petty cash", "Pay credit card" pre-fill the To/From account kinds |
| 3 | Swap | Swaps From and To in one click |
| 4 | Balances | Current ledger balance under each picker; only active accounts in the same currency are offered |
| 5 | Negative warning | Going below zero warns (F-07) but doesn't block |
| 6 | Refused states | Same account, amount ≤ 0, cross-currency (deferred to R-02), archived account, locked period |
| 7 | Result | One journal with two lines, source TRANSFER, on both registers; Void reverses both sides |

## 49. Bank rules — list and priority (F-04-T01)

![Bank rules list](wireframes/50-bank-rules-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New rule | Opens the rule builder for the selected type |
| 2 | Type tabs | Spend / Receive / Transfer, each with its count; priority is per type |
| 3 | Priority | Drag handle (and Alt+↑/↓ on the keyboard); the first matching rule wins |
| 4 | Auto-apply toggle | Per rule; off by default; "Last 30 days" counts the lines each rule coded |
| 5 | Disabled rule | A rule pointing at an archived account is turned off with a warning naming the account |
| 6 | Empty state | Explains rules with an example; one primary action |

## 50. Bank rule — sentence builder and allocation (F-04-T01)

![Bank rule builder](wireframes/51-bank-rule-builder.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | All / any | Whether every condition or any one must match |
| 2 | Conditions | Field (payee, description, reference, amount, any text field) · operator (equals, contains, does not contain, starts/ends with, regex, is blank, amount between / greater / less) · value |
| 3 | Regex guard | Validated on save; a pattern that can't be tested within 50 ms is refused with the reason |
| 4 | Then | Contact and a reference template (`{description}`, `{date}`, `{reference}`) |
| 5 | Allocation grid | Fixed amounts first, then percentages that must total 100 %; the rounding cent goes to the last percentage line; a tax code per line; the example column shows a 113.00 line split |
| 6 | Scope and auto-apply | All bank accounts or a selected set; auto-apply explained in plain words |
| 7 | Actions | Test against history (next frame) and Save |

## 51. Bank rule — test against history (F-04-T01)

![Test against history](wireframes/52-bank-rule-history.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Side panel | Runs the unsaved rule over the last 12 months; changes nothing |
| 2 | Summary chips | Would match / won by a higher-priority rule / skipped |
| 3 | Results | Per line: the coding it would get, or why not — no match (which condition), a higher rule wins (named), matched or locked-period lines are never touched |
| 4 | Split preview | How the allocation would split a sample line, with the tax per line |

## 52. Tax registrations and settings — one page (G-06-T01)

![Tax settings](wireframes/53-tax-settings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | History | Opens the history drawer (9) |
| 2 | Anchor nav | Business number · Registrations · Tax basis · Default codes · Quick method · Restricted ITCs; deep links from Sales, Purchases, Reports and the G-03 worksheet land on the anchor |
| 3 | Card, read mode | Each card shows its values with an Edit action; no other page edits tax settings |
| 4 | Card, inline edit | Validation names the format with an example: BN 9 digits, program account `123456782RT0001`, QST `1234567890TQ0001` |
| 5 | Registrations | GST/HST, QST, PST BC/MB/SK: number, start date, status, filing cycle (link to the G-03a timeline), stop / restart |
| 6 | Tax basis | Accrual or cash; the default for reports, which can override it and say so ("Basis: Cash (organisation default)") |
| 7 | Mid-year change | Changing the basis during the year warns and needs a reason |
| 8 | Defaults | Sales and purchase codes per account type, rounding mode, quick-method election, restricted-ITC accounts |
| 9 | History drawer | Every change with who (a person, or a job with its id — never just "System"), when, old → new value and the reason |

## 53. Tax settings — not registered and missing BN (G-06-T01)

![Tax settings empty state](wireframes/54-tax-settings-empty.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Empty state | "Not registered for GST/HST?" explains the small-supplier rule; new documents default to the out-of-scope code; one action to add a registration |
| 2 | Missing BN | A GST/HST registration without a business number is flagged inline (and in the exceptions engine) |

## 54. Reports home — search, categories, favourites, tabs (K-01-T01)

![Reports home](wireframes/55-reports-home.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search | Finds reports by name, description and words in them; the same index as the global search (A-09, K-01-T18) |
| 2 | Categories | All, Favourites, Financial, Tax, Sales, Purchases, Banking, Payroll — reports whose product the package lacks are shown with the product name (gated, never hidden) |
| 3 | Tabs | Standard · Drafts · Published · Custom (saved layouts, K-01-T08) |
| 4 | Descriptions | One-line description under each report; the toggle is remembered per person |
| 5 | Report card | Opens the runner; ★ toggles the favourite (per person, first in search) |

## 55. Report runner — parameter bar and results (K-01-T01)

![Report runner](wireframes/56-report-runner.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Date range | Presets — this/last month, quarter, financial year (FYE-aware), MTD/QTD/YTD — or custom dates; the resolved dates show beside it |
| 2 | Compare | None, N previous periods or prior year; variance and % columns are added (up to 12 columns) |
| 3 | Basis chip | Accrual or cash; says "(organisation default)" when it comes from tax settings (G-06), "(chosen for this report)" when overridden |
| 4 | Book | Accounting or tax book; tax-book reports are populated in Phase 2 (K-07), the switch and filter exist now |
| 5 | Tracking | Filter by tracking options, or show them as columns |
| 6 | Report header | Display name and legal name, period label, "Year to date — unaudited" when the period ends in the future, basis and book labels (K-01-T06) |
| 7 | Export / Edit layout | Export menu (59); layout editor panel (58) |
| 8 | Figure | ⤢ on hover opens the drill drawer (57); every figure is reproducible from its lines |
| 9 | No activity | "No activity in this period" instead of "–" or 0.00 (K-01-T16) |

## 56. Report drill-down drawer (K-01-T01)

![Report drill drawer](wireframes/57-report-drill-drawer.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Drawer header | The account and period of the figure; the line count and total, equal to the figure |
| 2 | Lines | Date, source document, description, amount; Source opens the document |
| 3 | Pages | 50 lines a page; Export lines downloads the drawer's lines (CSV) |

## 57. Report layout editor panel (K-01-T01)

![Report layout editor](wireframes/58-report-layout-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Rows | Drag to reorder sections, account rows and totals |
| 2 | Text block | Free text between rows, printed with the report |
| 3 | Rename | The selected row's name (account names stay in the chart; the layout keeps the label) |
| 4 | Note | A note on one cell (row × column), kept when the report is run again (K-01-T09) |
| 5 | Save | Save as draft · Publish (an immutable snapshot: later postings never change it) · Save as custom (per organisation or per practice) |

## 58. Report export menu (K-01-T01)

![Report export menu](wireframes/59-report-export-menu.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Formats | PDF (Letter, 1 in margins, report header), Excel with formulas for totals, Google-Sheets-compatible XLSX, CSV |
| 2 | Same as screen | Exports use the screen's parameters, layout, notes and header — the values match the screen (K-01-T10 snapshot) |

## 59. Report empty and no-activity states (K-01-T01)

![Report empty states](wireframes/60-report-empty-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | No activity | The period has no postings: say so and offer the financial year |
| 2 | Empty books | A new organisation: point to opening balances (C-05) |
| 3 | Zero cells | "No activity" in a cell; rows with no activity in any column are hidden unless "Show zero rows" is on |

## 60. Reconcile a bank account — two panes (F-05-T01)

![Reconcile two panes](wireframes/61-reconcile-two-pane.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Optional banner | Reconciliation is opt-in per account and never blocks posting, reports, payroll or payments; "Mark account as not reconciled" hides this screen for the account (F-05-T03) |
| 2 | Progress | "38 of 52 lines reconciled" for the statement lines imported (F-02) |
| 3 | Statement line (left) | Date, bank description, reference, amount; the focused line has the heavy border |
| 4 | Tabs (right) | Match (suggestions) · Create (spend / receive / transfer, rule-assisted) · Find & match · Split |
| 5 | Confidence chip | Suggestion score from amount, date ±7 days, contact similarity and reference (F-05-T04): "98 % match", "Rule", "Exact total" (many-to-one) |
| 6 | OK | Confirms the suggested match; amounts must be equal to the cent |
| 7 | Undo snackbar | Each match can be undone for 10 s (Ctrl+Z); later, Unreconcile asks for a reason and is audited |

**Keyboard map**

| Key | Action |
|---|---|
| J / K | Next / previous statement line |
| Enter | OK — accept the focused suggestion |
| 1 · 2 · 3 · 4 | Match · Create · Find & match · Split tab |
| F | Open Find & match |
| S | Open Split |
| Ctrl+Z | Undo the last match |
| Esc | Close a modal without saving |

## 61. Find & match modal (F-05-T01)

![Find and match](wireframes/62-reconcile-find-match.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and filters | Contact, number, reference or amount; open invoices, bills and existing transactions; date window ±7 days (configurable) |
| 2 | Candidates | Tick one or many (one deposit paying three invoices = many-to-one); Space ticks the focused row, ↑/↓ moves |
| 3 | Totals | Selected vs statement line and the difference; Match is enabled only at $0.00 difference (a mismatch shows the difference, never a partial match) |

## 62. Split a statement line (F-05-T01)

![Split](wireframes/63-reconcile-split.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Part matched | A part matched to a document (a payout paying INV-0230) |
| 2 | Part created | A part created on an account — a bank fee netted from a deposit creates a fee line |
| 3 | Left to split | The parts add up to the line; Split and match is enabled at $0.00 left |

## 63. Reconciliation report (F-05-T01)

![Reconciliation report](wireframes/64-reconciliation-report.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Summary | Statement balance ± outstanding items = adjusted statement balance, against the reconciled ledger balance (opening reconciled balance + matched ledger lines); the difference chip is green at $0.00 |
| 2 | Unreconciled items | Ledger lines not on a statement and statement lines not matched, by date |
| 3 | Footnote | Started mid-history from the opening reconciled balance; unreconciling asks for a reason and is audited; reconciled lines in a locked bank period need the permission |

## 64. Filing periods timeline (G-03a-T02)

![Filing periods timeline](wireframes/65-filing-timeline.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Actions | Change frequency (wizard, 65) · Add out-of-cycle period (dialog, 66); both preview before saving |
| 2 | Period blocks | One block per period of the registration, coloured by status: filed green, open blue, due soon amber (≤ 14 days), overdue red; no gaps, no overlaps |
| 3 | Switch marker | Where a filing cycle takes effect, with its frequency |
| 4 | Hover card | Dates, sequence number, return and payment due dates (a rolled due date has an asterisk), status |
| 5 | Legend | Status colours; the asterisk explains the holiday roll (next business day) |

## 65. Change filing frequency wizard (G-03a-T02)

![Change filing frequency](wireframes/66-filing-change-frequency.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Steps | Frequency → effective date → CRA approval reference and date → preview |
| 2 | Warning | An effective date that isn't a financial year start warns; a mid-year switch without the approval reference is refused; a date inside a filed period is refused |
| 3 | Diff | Periods before and after: filed periods unchanged, unfiled periods removed (dashed grey) and added (dashed black) |
| 4 | Summary | Counts of removed and added periods; tax postings stay on their dates. Confirm saves exactly the previewed result |

## 66. Out-of-cycle period dialog (G-03a-T02)

![Out-of-cycle period](wireframes/67-filing-out-of-cycle.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Dates and note | The custom period's start and end, and why (kept in the history) |
| 2 | Overlap preview | Unfiled periods it overlaps are removed; regular periods realign from the day after its end |
| 3 | Check | Green when no filed period overlaps; an overlap with a filed period is refused with the period named |

## 67. Stop filing — danger zone (G-03b-T01)

![Stop filing](wireframes/68-filing-stop.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Danger-zone card | On the registration's filing page, below the timeline: last day registered (≥ the end of the last filed period), reason (deregistration, small supplier, suspension, other) and a note |
| 2 | Impact preview | From the server's preview (the same result as saving): the open period cut to end on the stop date (the final return), the unfiled periods after it removed, the documents dated after it that use the registration's tax codes (link to review), the out-of-scope default for new sales |
| 3 | Typed confirmation | Stop filing stays disabled until the registration number is typed exactly; the action is audited with the person and the reason |

## 68. Restart filing wizard (G-03b-T01)

![Restart filing](wireframes/69-filing-restart.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Steps | Date (after the stop date) and frequency → preview → confirm; shown only while the registration is stopped |
| 2 | Preview | The G-03a diff list: filed periods unchanged, the "Not registered" gap, periods added from the restart date (a stub up to the next regular boundary when the date is mid-period) |
| 3 | Confirm | Saves exactly the previewed result; audited with the person, the date and the frequency |

## 69. Timeline gap band and event markers (G-03b-T01)

![Timeline gap band](wireframes/70-filing-gap-band.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Final period | The period crossing the stop date ends on it (a stub) and is the final return |
| 2 | Gap band | Dashed grey "Not registered" band from the day after the stop to the day before the restart (open-ended while stopped); no period in it |
| 3 | Event markers and history | A stop (red) and restart (green) marker at their dates; the list names the reason, note, person and time — never "System" |
| 4 | Editor warning | A document dated in the gap that uses the registration's tax codes warns `REGISTRATION_STOPPED` inline (G-03b-T12) |

## H-01 · Items catalog (H-01-T01)

Phase 2, deliverable H-01 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-01
card, §3.1–§3.5). Low-fidelity frames for the items list, the item editor with all its sections,
the account auto-create preview, the empty states and the bulk-edit drawer. Same conventions as
above: yellow numbered markers are annotations, the legend is under each frame, sample data is
Canadian (Ontario organisation, CAD, GST/HST). Screens are built from `@numo9/ui` only (H-01-T16
… T19, T22). The design is original: Xero's item screens were not copied (§2.3 of the plan).

**Sign-off: pending — review with project lead.** No Figma access was available for this task;
as for the earlier wireframe tasks, the SVG frames import into Figma as editable layers. The frames
are approved when the project lead signs off the H-01 pull request.

Rules fixed here (binding for H-01-T16 … T23):

- **Progressive form.** A new item asks for four things — name, type, sale price, sales tax code;
  identifiers, accounts, stock & costing, suppliers, pricing, image and custom fields are
  collapsible sections with defaults. A collapsed section shows a one-line summary of its values.
- **Three separate identifiers.** Code (required), SKU and barcode are different fields; code and
  SKU are unique in the organisation with case ignored (SKU trimmed); a barcode is kept as text
  (leading zeros) and unique when present.
- **No chart-of-accounts prerequisite** (gap #18). Choosing *Tracked stock* on the first tracked
  item shows which Inventory and COGS accounts will be created or reused, before saving.
- **Explain the price.** Price precedence is spelled out wherever prices are shown: customer price
  → the contact's price list → the default price list → the item's base price.
- **Microcopy** follows §3.5: say what happened, why and how to fix it, name the record.

### H-01.1 Items list

![Items list](wireframes/h01-71-items-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Category tree | Hierarchical categories (up to 5 levels) with item counts; selecting a category filters its whole subtree; "+ New category"; drag or "Move to…" from the keyboard |
| 2 | Search and chips | Search on name, code, SKU and barcode (exact SKU/barcode match first); type chips (Tracked / Untracked / Service) and status chips (Active / Archived) |
| 3 | Views and columns | Saved views (personal and shared) and the column chooser of `DataTable` |
| 4 | Stock and margin badges | On hand (green, amber at zero or negative) and margin % — placeholders until H-03 and H-12; `—` for services and untracked goods, which never hold stock |
| 5 | Rows | Code, name, SKU, type badge, category path, base sale price, base cost; `Enter` opens the editor |
| 6 | Bulk bar | Appears with a selection: "Select all N matching"; Category, Tax codes, Accounts, Archive open the bulk-edit drawer (H-01.5) |
| 7 | Actions | Import (H-01-T21) and "+ Add item" (`n`, or `Alt+Shift+I` anywhere) |

States: loading skeleton, teaching empty state and gated state (H-01.4), read-only when the package
was downgraded (rows open read-only, no Add / Import / bulk actions).

**Keyboard map**

| Key | Action |
|---|---|
| / | Focus search |
| n | New item |
| j / k | Next / previous row |
| x | Select the focused row |
| Enter | Open the item |
| Shift+B | Bulk edit the selection |

### H-01.2 Item editor — all sections

![Item editor](wireframes/h01-72-item-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Type chooser | Three cards with plain descriptions: *Tracked stock* — "Numo9 counts it and posts cost of goods sold"; *Untracked goods* — bought and sold, not counted; *Service* — never touches stock. A tracked item with stock or posted movements can't change type (archive instead, H-01-T09) |
| 2 | Prices and tax | Base sale price and base cost (`MoneyInput`); sales tax code defaults from the organisation's province (G-02); "We sell this" / "We buy this" switch the item in or out of sales and purchase pickers |
| 3 | Account auto-create card | Shown when *Tracked stock* is chosen and the organisation has no Inventory/COGS accounts yet; opens the preview (H-01.3) |
| 4 | Identifiers | Code, SKU, barcode with camera scan (`BarcodeDetector`, fallback `@zxing/browser`, H-01-T18); a duplicate is flagged while typing, before save |
| 5 | Accounts & tax | Sales, purchase, inventory and COGS account pickers filtered by side and type; purchase tax code; an expired tax code (G-01) shows a warning and suggests its replacement |
| 6 | Stock & costing | Collapsed; units (H-02), locations and reorder point (H-03, H-07), costing (H-05) |
| 7 | Suppliers | Supplier, supplier SKU, last cost and currency, lead time, minimum order; exactly one preferred supplier per item |
| 8 | Pricing | The item's rows in each price list (currency, tax-inclusive or not, minimum quantity, validity dates) and customer-specific prices; the precedence line |
| 9 | Image & custom fields | Image up to 5 MB (images only, H-01-T13); the organisation's custom fields |
| 10 | Save bar | Sticky; `Ctrl+Enter` saves, `Esc` cancels; leaving with unsaved changes asks first |

### H-01.3 Account auto-create preview

![Account auto-create preview](wireframes/h01-73-account-auto-create.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Account to create | Not found → will create *1500 Inventory* (Inventory type, GIFI 1121); code and name editable |
| 2 | Account found | An existing account of the right type is reused (*5000 Cost of goods sold*, GIFI 8518); "Use another account" picks a different one |
| 3 | Rules | A taken code moves to the next free one and says so; nothing is created before confirming; later tracked items reuse the accounts; audited (H-01-T08) |
| 4 | Actions | Back keeps the form as it was; "Create and save" creates the accounts and saves the item in one step |

### H-01.4 Empty, gated and no-result states

![Items empty states](wireframes/h01-74-items-empty-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Teaching empty state | "No items yet — add your first item, import a list, or scan a barcode"; says no inventory accounts are needed first |
| 2 | Actions | Add item, Import items, Scan a barcode (opens the editor with the scanned barcode filled) |
| 3 | Gated | Package without Inventory: an explicit card naming the package and what it includes, with "See packages" — never a silent redirect; services and untracked goods stay available (`accounting.items_basic`) |
| 4 | No results | Names the search and the filters, with "Clear filters" and "Search all categories" |

### H-01.5 Bulk-edit drawer

![Items bulk edit](wireframes/h01-75-items-bulk-edit.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Scope | How many items and which selection ("214 matching Fasteners · Active") |
| 2 | What to change | One of Category, Tax codes, Accounts (pickers filtered as in the editor) or Archive |
| 3 | New value | The category path, tax code or account |
| 4 | Preview | Counts (will change / already set / can't change, with the reason per row), first 50 rows current → new, full list as CSV |
| 5 | Progress and results | Runs as a background job with per-row results (V-03 pattern, H-01-T22); every change is audited |

## K-07 · Two-book engine (K-07-T02)

Phase 2, deliverable K-07 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, K-07
card, §3; ADR-0008). Low-fidelity frames for the book switch in report headers, the side-by-side
layout, the Book Reconciliation report and the adjustment category picker of tax-adjustment
journals. Same conventions as above (yellow numbered markers, Canadian sample data). The tax book
has its own accent colour (`#7A2E8E`, purple — never conveyed by colour alone: the label "Tax book"
always goes with it). Built from `@numo9/ui` only (K-07-T15 … T19).

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. They are approved when the project lead signs off
the K-07 pull request.

Rules fixed here (binding for K-07-T15 … T19):

- **The book is always visible.** Every report header has the switch *Accounting book · Tax book ·
  Side by side*; the choice is remembered per person per report. Accounting is the default.
- **The tax book looks different.** Accent border and a "Tax book" label on the report body, the
  journal editor of tax adjustments and any journal shown in the tax book.
- **Every difference is explained.** Side by side shows Adjustments = Tax − Accounting per row; the
  reconciliation names the journals and the Schedule 1 category of each difference.
- **Difference is a check, not a number to read.** The summary card shows `0.00 ✓` in green, or the
  amount in red with "The books don't reconcile — see the accounts below".

### K-07.1 Book switch

![Book switch](wireframes/k07-81-book-switch.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Book switch | Segmented control; `Alt+1` / `Alt+2` / `Alt+3`; remembered per person per report (K-07-T15) |
| 2 | Tax-book label | "Tax book" tab label on the accent border of the report body (K-07-T17) |
| 3 | Same report, tax book | Same rows and drill-downs, tax-book figures |

### K-07.2 Side by side

![Side by side](wireframes/k07-82-side-by-side.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Side by side selected | One period; comparison columns are off in this layout |
| 2 | Adjustments column | Tax − Accounting per row; a non-zero value opens the causing journals |
| 3 | Tax column | Tax-book accent; ⓘ shows the adjustment category of the difference |

### K-07.3 Book Reconciliation report

![Book reconciliation](wireframes/k07-83-book-reconciliation.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Summary card | Accounting NI · Adjustments · Tax NI · Difference (0.00 ✓ green, else red with the amount) |
| 2 | By account | Accounting balance, accounting-only, tax-only, tax balance; drill-down to each journal |
| 3 | Schedule 1 | Additions and deductions grouped by adjustment category, ending with tax NI |

### K-07.4 Adjustment category picker

![Adjustment category picker](wireframes/k07-84-adjustment-category-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Journal type | Tax adjustment: banner "Tax book only" with the accent |
| 2 | Category column | Required on revenue and expense lines; not offered on balance-sheet lines |
| 3 | Picker | Name, plain-language description and Schedule 1 line; type to filter, `Enter` selects |

## H-02 · Units of measure (H-02-T01)

Phase 2, deliverable H-02 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-02
card, §3.1 "Forgiving inputs", §3.5). Low-fidelity frames for the unit catalogue, the units section
of the item editor, the unit picker and quantity parsing in the document grid, and the add-conversion
dialog with its tester. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data). Screens are built from `@numo9/ui` only (H-02-T11 … T13). The design is
original: Xero has no unit of measure (gap #18).

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-02 pull request.

Rules fixed here (binding for H-02-T04 … T14):

- **Stock is held in the base unit.** Every stock item has one base unit; purchase and sales units
  are defaults for lines. The base unit can't change once the item has movements (H-02-T09).
- **Exact conversions.** A factor is a decimal with 6 places, always above zero; item conversions
  are tried before global ones (1 kg = 1,000 g); chains are followed (case → box → each); a loop
  is refused.
- **Codes are not translated, names are.** `ea`, `box`, `kg` stay the same in French; "Each" becomes
  "Unité" in Phase 6 (H-02-T14).
- **Forgiving quantity input.** "2 box", "2bx" and "24" are all accepted in a quantity cell.
- **Microcopy** follows §3.5: a missing conversion names both units and says where to add it.

### H-02.1 Unit catalogue

![Unit catalogue](wireframes/h02-76-unit-catalogue.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and dimension chips | Search on code and name; chips filter by dimension (count, mass, volume, length, time) with counts |
| 2 | Actions | "+ Add unit" (code, name, dimension) and Import |
| 3 | Grouped table | One table per dimension; System units (the 14 en-CA defaults every organisation gets) and Custom ones |
| 4 | In-use badge | How many items use the unit; an in-use unit can be renamed but not deleted |
| 5 | In-use guard | Deleting a unit in use is refused with the counts and the alternative (archive) — H-02-T09 |

### H-02.2 Item editor — Units section

![Item units section](wireframes/h02-77-item-units-section.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Units | Base unit (required for tracked stock), purchase unit and sales unit; quantity precision (default 4 decimals; the frame shows an item set to 0) |
| 2 | Lock | With stock movements the base unit is locked and says why |
| 3 | Conversions | This item's conversions plus the global ones that apply; add and remove inline |
| 4 | Live tester | "2 case = 96 ea" with the path used, updated while typing |
| 5 | Rules | Precision, order of lookup, chains, loops, rounding residual |

### H-02.3 Document grid — unit picker

![Grid unit picker](wireframes/h02-78-grid-unit-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Quantity | Accepts "2 box", "3bx" or "24"; a recognised unit moves into the Unit column |
| 2 | Unit and base quantity | Unit picker next to the quantity; base quantity shown in the item's base unit; the unit price is per entered unit |
| 3 | Picker | The units the item can be converted to, with the conversion; units without a path are shown disabled |
| 4 | Missing conversion | §3.5 message naming both units and where to add the conversion |
| 5 | Typing rules | What the quantity cell accepts; keyboard as in every grid |

### H-02.4 Add conversion and tester states

![Conversion tester](wireframes/h02-79-conversion-tester.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Conversion | 1 *from* = factor *to*; the factor is above zero |
| 2 | Scope | This item only, or all items (global) |
| 3 | Tester states | Result with path; zero or negative factor refused; a loop with different factors refused; no path found |
| 4 | Actions | Add saves the conversion; Cancel keeps nothing |

## J-01 · Projects (J-01-T01)

Phase 2, deliverable J-01 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, J-01
card, §3.1, §3.5, §3.6). Low-fidelity frames for the project list (cards and table), the project
page with budget vs actual and the drill-down to lines, and the optional Project column of the
shared line grid with its picker. Same conventions as above (yellow numbered markers, legend under
each frame, Canadian sample data). Screens are built from `@numo9/ui` only (J-01-T08, T09).
Projects are part of the Accounting product (gap #51) — no add-on prompt. The design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the J-01 pull request.

Rules fixed here (binding for J-01-T02 … T12):

- **One project per line.** The project is a dimension of every transaction line (invoice, bill,
  expense claim, journal; time entries with J-02). A line split across two projects is two lines.
- **Margin health colour is never alone.** Green at or above the target margin, amber below it, red
  below zero — always with the percentage printed next to the colour.
- **Every figure drills.** Revenue and direct costs open the lines behind them; each line opens its
  invoice, bill, claim or journal.
- **Projects are archived, never deleted** once a line uses them. A completed project takes no new
  costs or time until it is reopened (the message says how).
- **Microcopy** follows §3.5: the "requires a project" refusal names the line and the account; the
  completed-project refusal names the project and the way out.

### J-01.1 Projects list — cards and table

![Projects list](wireframes/j01-85-projects-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and status chips | Search on code, name and customer; chips filter by status (Active, On hold, Completed, Archived) with counts; Active is the default |
| 2 | View toggle | Cards or table; the choice is remembered on the device |
| 3 | New project | Code (unique in the organisation), name, customer (optional — internal projects have none), dates, budget, target margin |
| 4 | Project card | Code, name, customer, status, revenue, costs, margin chip, target and budget used |
| 5 | Margin health | Green ≥ target, amber below target, red below zero; the percentage is always printed |
| 6 | Table | Same figures as columns; a row opens the project |
| 7 | Empty and gated states | First-run explanation with the action; read-only people don't see New project; no-result message names the search |

### J-01.2 Project page — budget vs actual and drill-down

![Project page](wireframes/j01-86-project-page.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status and actions | Status menu (Active, On hold, Completed, Archived), Edit, Archive |
| 2 | Header figures | Budget · Actual · Remaining · Margin % — the margin card takes the health colour |
| 3 | Date range | The P&L for a range (this month by default); the same numbers as the Project P&L report |
| 4 | Budget vs actual | Revenue, direct costs, time at cost (0.00 until timesheets, J-02), margin; actual figures are links |
| 5 | Drill-down | The lines behind a figure, each linking to its source document; the panel total equals the figure |
| 6 | Tasks | Name, estimate hours, rate and estimate value; add and edit inline |
| 7 | Completed project | A cost posted to a completed project is refused with the reopen hint |

### J-01.3 Line grid — Project column and picker

![Line grid project column](wireframes/j01-87-line-grid-project-column.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Column chooser | Project is an optional column, hidden by default; ticking it shows it and the choice is remembered per person and document type |
| 2 | Project column | Between Unit price and Account; empty means no project |
| 3 | Picker | Type the code or name; only active and on-hold projects are offered |
| 4 | Required project | An account set to "Require a project" refuses a line without one, naming the line and the account |
| 5 | Rules | Keyboard as in every grid; split a line to split its cost between projects |

## H-03 · Locations & stock on hand (H-03-T01)

Phase 2, deliverable H-03 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-03
card, §3.1, §3.5, §3.6). Low-fidelity frames for the locations tree, the on-hand pivot (items ×
locations), the stock card of an item and the location switcher used on every stock screen, with
the insufficient-stock and back-dated messages. Same conventions as above (yellow numbered markers,
legend under each frame, Canadian sample data). Screens are built from `@numo9/ui` only (H-03-T09
… T12). The design is original: Xero has no multi-location stock (gap #18), and its item screens
were not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-03 pull request.

Rules fixed here (binding for H-03-T02 … T15):

- **A tree of locations.** Warehouse → zone → bin (three levels shown); each location has a code
  (unique in the organisation, case ignored), a name and an optional address. Exactly one location
  is the default (★) — new documents start there; the first one, "Main", is created when Inventory
  is turned on.
- **On hand is never typed.** On hand per item × location is the sum of stock movements up to the
  "as at" date; the cached level row is updated in the same transaction as each movement.
  Available = on hand − reserved; on order = approved purchase orders not yet received.
- **Negative stock is refused** unless back-ordering is on for the item (its own setting, else the
  organisation's default). The message names the quantity and the location (§3.5).
- **Archive only at zero stock.** A location holding stock can't be archived; archiving the
  default asks for the new default first.
- **Quantities in the base unit** of each item (H-02).

### H-03.1 Locations tree

![Locations tree](wireframes/h03-88-locations-tree.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and status chips | Search on code and name; Active / Archived chips with counts |
| 2 | Actions | "+ Location" (code, name, parent, address) and Import |
| 3 | Tree | Drag handle to re-parent (H-03-T09); expand/collapse; items in stock and on-hand totals include the locations inside |
| 4 | Default | ★ marks the one default location; "Make default" moves it in one step |
| 5 | Row menu | Edit, add a location inside, make default, archive |
| 6 | Archive guard | A location with stock is refused with its quantity and what to do (transfer or adjust to zero); archiving the default asks for the new default |
| 7 | Rules | Levels, unique code, one default, zero-stock archive, base unit, audit history |

### H-03.2 On-hand pivot

![On-hand pivot](wireframes/h03-89-on-hand-pivot.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Location switcher | All locations or one location (with what is inside it) — see H-03.4 |
| 2 | As at | Any past date: the quantities are the movements up to that date |
| 3 | Chips | Low stock, out of stock, negative (back-ordered) filters with counts |
| 4 | Columns | One column per location (a parent includes its zones), then total on hand, reserved, available, on order |
| 5 | Stock chips | Low (at or below the reorder point, H-07), Out (zero), Back-order (below zero) |
| 6 | Rows | Virtualised list; a quantity opens the stock card for that item and location; Export (CSV, XLSX) of what is shown |

### H-03.3 Stock card

![Stock card](wireframes/h03-90-stock-card.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tiles | On hand, reserved, available, on order in the item's base unit; the item's back-ordering setting and where to change it |
| 2 | Filters | Location switcher, date range, movement type chips; Export |
| 3 | Source | Each row links to its document (receipt, invoice, transfer, adjustment) and back |
| 4 | Running qty | Opening + in − out, row by row — the same values the API returns |
| 5 | Rules | Order, drill, location scope, base unit, cost columns arriving with H-05, empty state |

### H-03.4 Location switcher and stock messages

![Location switcher](wireframes/h03-91-location-switcher.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Switcher | Same control on every stock screen; remembered per person and organisation; one-location organisations see a label only |
| 2 | Options | Searchable tree with codes; the default is starred; archived locations are hidden |
| 3 | Include inside | Whether zones and bins are included in a parent's figures |
| 4 | Insufficient stock | "Only 6 units of SKU CH-100 are in Montréal Store. Reduce the quantity to 6, choose another location, or turn on back-ordering for this item." with where else the item is |
| 5 | Back-dated | A back-dated issue is checked at its date and against later movements, with a message naming the date, quantity and location |

## FN-01 · Loan register (FN-01-T02)

Phase 2, deliverable FN-01 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, §6.3
FN-01 card, §3.1 principles 3 and 5, §3.4 flow F4, §3.5). Low-fidelity frames for the loans list
(with its teaching empty state), the loan editor's type cards and five-field quick form, "More
terms" with inline validation, the existing-loan (mid-life) mode, the account auto-create preview
and the loan detail shell. Same conventions as above (yellow numbered markers, legend under each
frame, Canadian sample data). Screens are built from `@numo9/ui` only (FN-01-T13, T14). The design
is original: Xero has no loan module (beyond Xero, Quotation §4 ★); the rate and rounding
conventions are ADR-0010 (the plan's "ADR-007").

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the FN-01 pull request.

Rules fixed here (binding for FN-01-T03 … T16):

- **Five numbers first.** A loan starts with the numbers on the lender's paper — amount, annual
  rate, term, payment frequency, first payment date — plus type, direction and lender. Everything
  else (disbursement date, compounding, payment type, balloon, fees, security, currency, business
  day roll, rate-change basis, daily-balance interest) is under "More terms" with defaults.
- **Forgiving rate input.** "6.99", "6.99%" and "0.0699" are the same rate; the stored value is
  the nominal annual percentage (ADR-0010 §1).
- **Preview before commit.** Accounts are created only when the loan is saved, after the preview
  lists them (new or existing, with GIFI and parent). One liability (or receivable) sub-account per
  loan.
- **Terms are a draft's.** Once active a loan changes only through events (rate change, extra
  payment, restructure — FN-02); the editor is read-only and says so.
- **Never posted twice.** The disbursement is posted by Numo9 or linked to the entry that already
  holds it; an existing loan opens through the conversion balances when it predates the
  conversion date.
- **Microcopy** follows §3.5: each refusal names the values and says how to fix them.

### FN-01.1 Loans list and empty state

![Loans list](wireframes/fn01-92-loans-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and status chips | `/` searches lender, reference and type; chips filter by status with counts (all, active, draft, paid off, refinanced, written off) |
| 2 | Filters and saved views | Type and direction filters; saved views on the list views API (list key `finance.loans`) |
| 3 | Balance and next payment | Balance in the loan's currency, right-aligned, tabular figures; next payment date and amount (FN-02 fills the amount) |
| 4 | Status chip | Colour and text (never colour alone): Draft, Active, Paid off, Refinanced, Written off |
| 5 | Add loan | Opens the editor; `Alt+Shift+L` from anywhere, `n` on the list; `j/k`, `Enter` as in every list |
| 6 | Empty state | "Record a car, equipment or shareholder loan — Numo9 splits every payment into principal and interest for you." with Add loan and Add an existing loan |

### FN-01.2 Loan editor — type cards and quick form

![Loan quick form](wireframes/fn01-93-loan-quick-form.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Type cards | Vehicle, equipment, term, line of credit, shareholder, mortgage, lease-type financing — icon, name, one plain line; the type sets defaults (mortgage → semi-annual compounding, line of credit → revolving, daily balance) |
| 2 | Direction, contact, reference | Borrowed / lent; lender or borrower picked from contacts; contract number (searchable) |
| 3 | The five numbers | Amount, annual rate, term, payment frequency, first payment date |
| 4 | Live preview | Payment, total interest and payoff date from the FN-02 engine; `ⓘ Explain` shows the formula |
| 5 | More terms | Collapsed by default (FN-01.3) |
| 6 | Existing loan and accounts | The existing-loan toggle (FN-01.4) and the accounts card (FN-01.5) |

### FN-01.3 More terms and inline validation

![More terms](wireframes/fn01-94-more-terms.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Terms | Disbursement date, compounding, payment type, rate type, amortization (longer than the term → renewal balance) |
| 2 | Inline error | A field-level message on the field it concerns, naming both values |
| 3 | Fees | Name, amount, date and treatment: add to the loan (capitalise) or expense it |
| 4 | Security and asset | Free-text security note; the financed-asset picker is shown disabled until Fixed assets (I-01) is merged |
| 5 | Cross-field checks | Disbursement after first payment, a term that isn't a whole number of payments, daily-balance interest with periodic compounding — each with the fix |

### FN-01.4 Existing loan (mid-life)

![Existing loan](wireframes/fn01-95-existing-loan.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Toggle | "This loan already exists" switches the editor to existing-loan mode |
| 2 | Where it stands | Balance owed as at a date, next payment date and payments left; the conversion date is shown as a hint |
| 3 | Opening balance | Before the conversion date: added to the conversion balances (C-05); on or after it: posted from an offset account or linked to an existing entry |
| 4 | Remaining schedule | Next payment, payments left, payoff date; compares with the lender's statement (§3.5 "Loan schedule mismatch") |

### FN-01.5 Account auto-create preview

![Account preview](wireframes/fn01-96-account-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Preview | Every account the loan will use, before anything is created |
| 2 | Roles | Loan liability (or receivable), interest expense (or income), accrued interest, paid-from bank account |
| 3 | Action | New (with code, name, GIFI, parent) or Existing; each can be swapped for an existing account |
| 4 | Defaults | GIFI 3140 / 2780 / 2701 and 8710; one sub-account per loan under the Loan or Line-of-credit parent |
| 5 | Parent refused | A parent with transactions can't take sub-accounts (C-01 post-to-leaf rule): a new parent is proposed instead |

### FN-01.6 Loan detail shell

![Loan detail](wireframes/fn01-97-loan-detail-shell.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Name, status chip, reference, direction, currency; Record event, Documents, More (status changes with a reason) |
| 2 | Summary tiles | Balance, next payment, interest this year, payoff date |
| 3 | Tabs | Summary · Schedule · Payments · Postings · Documents (Schedule, Payments and Postings are FN-02 / FN-03) |
| 4 | Terms | The terms as agreed, the disbursement entry, security, financed asset (I-01) |
| 5 | Accounts and history | Linked accounts and the audit trail of the loan |

## FN-02 · Payment calculator & amortisation schedule (FN-02-T01)

Phase 2, deliverable FN-02 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, FN-02
card, §3.1 "Explain every number" and "Preview before commit", §3.5, EXTRA X7). Low-fidelity frames
for the loan detail's Schedule tab with its summary tiles, the principal-vs-interest chart with its
table alternative, the rate-change and extra-payment dialogs with their before/after diff, and the
"what if I pay extra" slider. Same conventions as above (yellow numbered markers, legend under each
frame, Canadian sample data). Every number in the frames is the real schedule of the reference car
loan (35,000.00 at 6.99 % for 60 monthly payments from 1 Dec 2026 → 692.88; FN-02-T02 fixture
`car_loan`). Screens are built from `@numo9/ui` only (FN-02-T15 … T18). The design is original:
Xero has no loan module.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the FN-02 pull request.

Rules fixed here (binding for FN-02-T15 … T18):

- **Posted lines never move.** Every recalculation dialog says so, shows posted rows unchanged and
  highlights only the rows that change; saving creates a new schedule version with its reason.
- **The last payment absorbs the rounding.** Each line is rounded to the cent; the final payment
  differs by the residual and the row says so ("Last payment adjusted −0.24 for rounding").
- **Every tile explains itself.** Payment, total interest, interest this year (calendar and fiscal)
  and payoff date carry `ⓘ Explain` with the formula and inputs (§3.1 rule 4).
- **Charts are never the only way.** The chart has a Chart/Table switch and a table with the same
  numbers (`role="table"`); interest is hatched as well as coloured.
- **Preview is free, saving is explicit.** The slider and the dialogs calculate as you type; only
  "Save version" / "Make it a plan" change anything, and the server confirms the numbers.

### FN-02.1 Schedule tab and summary tiles

![Schedule tab](wireframes/fn02-98-schedule-tab.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Summary tiles | Payment (frequency, count, last payment), total interest (and total cost), interest this year (calendar and fiscal year to date), payoff date (and interest remaining) — FN-02-T09 values |
| 2 | Version | Active schedule version with its reason and date; the menu lists earlier versions and opens their diff (FN-02-T12) |
| 3 | Actions | Change rate, Extra payment, Payment holiday (dialogs FN-02-T17); Export PDF / XLSX (FN-02-T19) |
| 4 | Table | #, date, opening, payment, interest, principal, closing, cumulative interest, status; sticky header; virtualised (360 rows scroll smoothly); numbers right-aligned in tabular figures |
| 5 | Status chips | Posted (links to its journal entry) or Scheduled; posted rows are read-only |
| 6 | Final line | Payment adjusted by the rounding residual so the closing balance is exactly 0.00 |

### FN-02.2 Principal vs interest chart

![Principal vs interest chart](wireframes/fn02-99-principal-interest-chart.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Chart / Table switch | Segmented control; the choice is remembered per person |
| 2 | Stacked area | Principal (solid) and interest (hatched) per payment; y axis in dollars, x axis payment dates |
| 3 | Legend | Pattern and label, never colour alone |
| 4 | Tooltip | Payment number and date, interest, principal, balance after; keyboard: arrow keys move between payments |
| 5 | Table alternative | Interest and principal by year (and by payment when expanded), same data as the chart (FN-02-T16, axe) |

### FN-02.3 Rate-change dialog with diff

![Rate change dialog](wireframes/fn02-100-rate-change-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Change | New annual rate (accepts "7.49", "7.49 %" or "0.0749"), effective date, reason (required, kept in the version history) |
| 2 | Then | Recalculate the payment and keep the payoff date (default), or keep the payment and move the payoff date |
| 3 | Diff | Before/after payment and interest per row; changed rows highlighted with a bar (not colour alone); posted rows shown unchanged; long runs collapsed |
| 4 | Totals delta | Payment, total interest and payoff date before → after with the difference |
| 5 | Save | Creates schedule version 2 (FN-02-T10); Cancel keeps nothing |

### FN-02.4 Extra-payment dialog with diff

![Extra payment dialog](wireframes/fn02-101-extra-payment-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Kind | One-time (lump sum) or every payment (recurring extra) |
| 2 | Amount and timing | Amount, the payment it goes with, and whether the payment or the end date stays; an amount above the balance owing is capped and pays the loan off |
| 3 | Diff | Changed rows highlighted; rows no longer needed are listed as removed |
| 4 | Effect | Interest saved, new payoff date, payments left |
| 5 | Save | New schedule version; the bank line is matched to the split when it arrives (FN-03) |

### FN-02.5 What-if slider and its states

![What-if slider](wireframes/fn02-102-what-if-slider.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Card | On the loan's Summary tab; nothing is saved while trying amounts |
| 2 | Slider and amount | Drag or type; arrow keys ±$10, Page Up/Down ±$100; the slider stops at the balance owing |
| 3 | Results | Interest saved, new payoff date, new monthly outflow — computed in the browser (< 100 ms, FN-02-T13/T18) |
| 4 | Actions | Reset; "Make it a plan" opens the extra-payment dialog (FN-02.4) pre-filled with the recurring extra, where the server confirms the numbers |
| 5 | States | Zero, pays off in one go, loan with posted payments (extra starts at the next unposted payment), line of credit (no slider) |

## FN-03 · Automatic loan posting (FN-03-T01)

Phase 2, deliverable FN-03 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, FN-03
card, §3.1 "Preview before commit", §3.5 "Loan schedule mismatch" and "Posting into a locked
period", EXTRA X8 and X13). Low-fidelity frames for the loan's Postings tab (posted, upcoming and
overdue payments), the "looks like a loan payment" suggestion card on a bank statement line with its
split preview and the difference prompt, the overdue / held / due-this-week states (loans list,
dashboard tile, notification, late fee) and the lender-statement match screen. Same conventions as
above (yellow numbered markers, legend under each frame, Canadian sample data). The numbers are the
reference car loan's real schedule (35,000.00 at 6.99 % for 60 monthly payments from 1 Dec 2026 →
692.88; payment 1 = interest 203.88 + principal 489.00; payment 14 = 165.52 + 527.36). Screens are
built from `@numo9/ui` only (FN-03-T14, T15, T17). The design is original: Xero has no loan module
and posts loan payments as manual journals.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the FN-03 pull request.

Rules fixed here (binding for FN-03-T03 … T17):

- **A schedule line posts once.** Whether the daily job, a bank match or "Post now" gets there
  first, payment *n* of a loan has one journal; every other path shows that journal instead of
  posting again.
- **The split is shown before it posts.** The suggestion card lists the three lines (principal to the
  loan account, interest to the interest account, payment from the bank) and the balance after,
  which equals the schedule's closing balance.
- **Differences are never silent.** A bank amount that differs from the scheduled payment opens the
  difference prompt — extra principal (a new schedule version), a loan fee, or a variance account —
  and nothing posts until one is chosen.
- **Locked periods hold, never move.** A payment dated on or before a lock date is *held* with the
  lock's own message and posts by itself once the lock moves; Numo9 never changes its date.
- **Status is text, not colour.** Overdue, held, scheduled, posted and accrual chips carry words; the
  lender-statement differences have a bar and a text column as well as a tint.

### FN-03.1 Postings tab

![Postings tab](wireframes/fn03-107-postings-tab.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Posting settings | Posts: automatically on the due date / when the bank line is matched (default) / only when someone confirms; overdue grace days; late fee; the organisation's month-end accrual setting |
| 2 | Tie-out strip | Loan account balance in the ledger vs the schedule's closing balance after the last posted payment; red with the difference when not 0.00 (`loan_schedule_mismatch`) |
| 3 | Overdue | Scheduled payments not posted N days after their date, with the days overdue |
| 4 | Posted | Payments and month-end accruals with their journal, how they were posted (daily job, bank match, post now) and the accrual's automatic reversal |
| 5 | Drill | Journal numbers open the journal entry (source `finance.loan`) |
| 6 | Post now | Posts the line at once through the same service as the job (one journal per line); a held line shows its lock message instead |

### FN-03.2 Bank line suggestion card

![Bank line suggestion card](wireframes/fn03-108-bank-suggestion-card.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Suggestion | "Looks like a payment on <loan> (#n of N)" above the ordinary match suggestions of the Reconcile screen |
| 2 | Evidence | Amount (within the tolerance), days from the due date (within the window), payee = the lender, reference — the same scoring parts as the F-05 suggestions |
| 3 | Split preview | Principal, interest (and fee) debits, bank credit; balance after = schedule closing |
| 4 | Confirm | Posts the loan payment instead of a single expense line and matches the statement line to it; "Not a loan payment" hides the card for this line |
| 5 | Difference prompt | Amount above or below the payment: extra principal (FN-02 extra payment → new version), loan fee (interest expense) or a variance account; the split updates before confirming |

### FN-03.3 Overdue, held and due-this-week states

![Overdue and held states](wireframes/fn03-109-overdue-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Loans list chip | Overdue N days, Due this week, Held (with the lock) next to the status |
| 2 | Dashboard tile | Loan payments due this week (count, amount) and overdue (count, amount); 0 state in one sentence (K-05 widget) |
| 3 | Held posting | The lock's message (§3.5) and that it posts by itself once the lock moves |
| 4 | Notification | Sent once per overdue payment to the organisation's owners, admins and accountants (A-07) |
| 5 | Late fee | Optional per loan: added as a fee line when the overdue payment posts |

### FN-03.4 Lender statement match

![Lender statement match](wireframes/fn03-110-lender-statement-match.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Statement source | CSV or XLSX upload with column mapping, or typed in from a PDF statement |
| 2 | Summary | Number of differences and the first one in the §3.5 wording ("The lender's statement shows a balance of …, but the schedule shows … after the … payment. Review the payment or record a rate change.") |
| 3 | Comparison grid | Lender vs schedule per payment date: interest, principal, balance; rows that differ by more than 0.01 have a bar, a tint and a difference text |
| 4 | Next steps | Record a rate change (FN-02 dialog), open the payment, mark reviewed; nothing posts from this screen |
| 5 | Notes | Rows only one side has are listed separately |

## H-04 · Stock movements (H-04-T01)

Phase 2, deliverable H-04 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-04
card, §3.1, §3.5). Low-fidelity frames for the stock adjustment editor, the transfer editor (with
its reversal dialog), the movement list and the drill links between a movement, its journal and
its source document. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data that continues the H-03 frames: CH-100 Oak dining chair at 57.95, Main
Warehouse, Bin A-01, Montréal Store). Screens are built from `@numo9/ui` only (H-04-T15, T16). The
design is original: Xero has no stock adjustments, transfers or locations (gap #18), and its
inventory screens were not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-04 pull request.

Rules fixed here (binding for H-04-T02 … T20):

- **Every change of stock is a movement.** Receipts (goods receipt, bill without a PO), issues
  (invoice; a credit-note return is a negative issue), adjustments (+/−, with a reason) and
  transfers (out + in pair). Movements are append-only: never edited or deleted, corrected by a
  reversal that names the movement it reverses (↺).
- **Every movement with value posts its journal** through the posting engine in the same
  transaction: receipt Dr Inventory / Cr GRNI (or the bill line's account), issue Dr COGS /
  Cr Inventory, adjustment Dr/Cr Inventory against the reason's account. A transfer posts nothing
  while both locations use the same inventory account.
- **Draft, then Post.** An adjustment or transfer is a draft until posted; posting checks the lock
  dates (the message names the lock and the date) and on hand at the date and every later date.
- **Reason required** on adjustments and on every reversal.
- **Quantities in any unit, stock in the base unit** (H-02): "2 box" is 24 ea on the movement.
- **Drill both ways:** document ⇄ movement ⇄ journal; an invoice revision's stock follows the
  current revision (D-03b).

### H-04.1 Adjustment editor

![Adjustment editor](wireframes/h04-103-adjustment-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Reason | Required picker: stock count, damage, expiry, write-down, opening stock, other — each shows the account it posts against |
| 2 | Location | Location switcher (H-03.4); the default (★) is preselected |
| 3 | Quantity | Typed + or − in any of the item's units ("2 box"); on hand at the location shown for reference; zero refused |
| 4 | Unit cost | Positive lines take the typed cost (else the item's cost); negative lines are valued by costing (a fixed cost until H-05) |
| 5 | Journal preview | Net change in value and the journal the posting will make |
| 6 | Messages | Insufficient stock names the line, quantity and location (§3.5); a locked date names the lock |
| 7 | Actions | Save draft, Post, Cancel; a posted adjustment shows Reverse instead |

### H-04.2 Transfer editor and reversal

![Transfer editor](wireframes/h04-104-transfer-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | From / To | Two location switchers; the same location twice is refused |
| 2 | Lines | Item, quantity on hand at the source, quantity in any unit, base quantity, cost and value |
| 3 | Movements | One out and one in per line; the transfer nets to zero; no journal with one inventory account |
| 4 | Actions | Reverse (posted transfer) and View movements (the movement list filtered to the transfer) |
| 5 | Reverse dialog | Date and required reason; moves the stock back if the destination still holds it |

### H-04.3 Movement list

![Movement list](wireframes/h04-105-movement-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search | Item, SKU, document or journal number |
| 2 | Type chips | All, receipts, issues, adjustments, transfers, reversals, with counts |
| 3 | Filters | Location (with what is inside) and date range |
| 4 | Links | Source opens the document; Journal opens the journal (none for a transfer) |
| 5 | Rows | Read-only; base-unit quantity, unit cost and value; ↺ marks a reversal |

### H-04.4 Drill links and revisions

![Drill links](wireframes/h04-106-drill-links.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Document | The invoice revision (or receipt, bill, credit note, adjustment, transfer) lists its movements and journal |
| 2 | Movement | Links to its source and its journal, and to its reversal when reversed |
| 3 | Journal | The journal viewer lists the movements it posted and opens them |
| 4 | Revisions | Saving a revision reverses the superseded revision's movements and COGS and issues the current one's, in one transaction |
| 5 | Rules | Transfers have no journal link; append-only; permission-aware links |

## J-02 · Timesheets (J-02-T01)

Phase 2, deliverable J-02 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, J-02
card, §3.1, §3.5, §3.6). Low-fidelity frames for the weekly timesheet grid with keyboard entry, the
timer chip in the top bar (start popover, running state, overnight prompt) and the time approval
inbox with bulk approve and per-row reject reason. Same conventions as above (yellow numbered
markers, legend under each frame, Canadian sample data). Screens are built from `@numo9/ui` only
(J-02-T08 … T10). Timesheets are part of the Accounting product with projects (gap #51). The design
is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the J-02 pull request.

Rules fixed here (binding for J-02-T02 … T13):

- **Durations are typed freely.** "1:30", "1.5", "1h30" and "90m" all store 90 minutes; the grid
  shows hours:minutes. A cell holds the person's time for one project, task and day.
- **A day has 24 hours.** An entry that would take a person's day past 24:00 is refused on the cell,
  naming the day; days on or before a lock date are read-only and the lock is named.
- **One running timer per person** (in the organisation), started from the chip on every page; a
  second start stops the first. The chip reads the start time from the server, so a reload keeps the
  timer. A timer that crosses midnight or runs 10 hours asks to split at midnight, adjust or keep;
  the 10-hour reminder is sent once.
- **Approver ≠ submitter.** A person's own time is listed in the inbox but never approvable by them.
  Rejecting needs a reason, shown on the timesheet until the entry is edited and sent again.
- **Approved time is recorded once.** Approving again changes nothing; an approved entry is edited
  only after an approver unapproves it; billed time can't be unapproved.
- **Rates** are resolved task → project → person and kept on the entry; the cost rate is the
  person's. Approved time at cost is the project's "time at cost".

### J-02.1 Week grid

![Timesheet week grid](wireframes/j02-111-week-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Week navigation | Previous, next and this week; weeks start on Monday |
| 2 | Row | Project and task with the billable flag; the rate is resolved task → project → person |
| 3 | Cell | Free duration entry; saving creates, changes or (at 0) removes the draft entry |
| 4 | Rejected row | The approver's reason stays visible until the row is edited and sent again |
| 5 | Totals | Per row, per day and for the week; a day never passes 24:00 |
| 6 | Add a row | Only active and on-hold projects are offered |
| 7 | Submit week | Sends every draft and rejected entry of the week once; submitted cells become read-only |

### J-02.2 Timer chip and overnight prompt

![Timer chip](wireframes/j02-112-timer-chip.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Timer chip | In the top bar of every organisation page |
| 2 | Idle | Start timer opens the popover |
| 3 | Start popover | Project, task, notes, billable |
| 4 | Running | Elapsed time from the server's start time; a reload keeps it |
| 5 | One timer | A second start stops the first and keeps its time as a draft entry |
| 6 | Overnight prompt | Split at midnight, adjust the time or keep it (refused past 24 h a day) |
| 7 | 10-hour reminder | One notification per timer (in-app, email by preference) |

### J-02.3 Time approval inbox

![Time approval inbox](wireframes/j02-113-approval-inbox.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Filters | Waiting (default), approved, rejected; search on person, project and notes |
| 2 | Bulk bar | Select the page (50) and approve in one action; Reject asks one reason for all |
| 3 | Per-row reject | The reason is required and shown to the person |
| 4 | Own time | Listed, never approvable by its author |
| 5 | Recorded once | Repeated approvals change nothing; unapprove before editing |

## I-01 · Asset register (I-01-T01)

Phase 2, deliverable I-01 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, I-01
card, §3.1 "Explain every number" and "Preview before commit", §3.5). Low-fidelity frames for the
fixed-asset register list with its reconciliation strip, the asset form with the Accounting book and
Tax book (CCA) columns and the live five-year schedule preview, the empty / loading / error / gated /
read-only states, and the register ↔ GL reconciliation strip in every state with its drill-down.
Same conventions as above (yellow numbered markers, legend under each frame, Canadian sample data:
the Ontario organisation Maple & Pine Supply Co., accounts of the `ca_v1` chart template — 1620 /
1621 Furniture and fixtures, 1630 / 1631 Computer equipment, 1640 / 1641 Vehicles, 6500
Amortization of tangible assets). The schedule preview figures are the I-01-T09 fixture: Class 8,
10,000.00, in service mid-year → CCA 1,000.00 in year 1 and 1,800.00 in year 2. Screens are built
from `@numo9/ui` only (I-01-T16 … T19). The design is original: Xero's fixed-asset screens (behind
a "start date" wall, gap #34) were not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the I-01 pull request.

Rules fixed here (binding for I-01-T08 … T22):

- **No set-up wall.** The register opens on a fresh organisation; the default start date is the
  conversion date (C-05). `/fixed-assets` and legacy-style URLs redirect to the register, never 404.
- **Two books side by side.** Every asset has an accounting book (straight-line or declining
  balance, life or rate, residual, full-month / half-month convention) and a tax book (CCA class
  from the effective-dated Schedule II table, half-year rule, AII, immediate expensing). Canadian
  terms: *amortization* for the book, *CCA* for tax.
- **Tied to the chart.** An asset type names one cost, one accumulated-amortization and one
  amortization-expense account; the reconciliation strip compares the register with those
  accounts by asset type every time the list opens.
- **Preview before commit.** The schedule preview recalculates as you type (debounced, < 300 ms)
  and posts nothing; registering posts nothing either (the cost is already in the GL).
- **Never a silent rewrite.** Edits to a registered asset with posted amortization are audited and
  end with a "Recalculate from period …" prompt.
- **Every state drawn.** Empty (one sentence, three buttons), loading skeleton, error with Retry,
  gated (product named, API 402), read-only (changing actions not rendered).

### I-01.1 Register list

![Register list](wireframes/i01-117-asset-register-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Reconciliation strip | "Register · GL · Difference" with ✓ when 0.00, red ✕ and a drill-down otherwise (frame I-01.4) |
| 2 | Tabs | Draft, Registered, Disposed, All — each count equals the rows its tab lists |
| 3 | Search | Number, name, serial or location |
| 4 | Filters, saved views, columns | Asset type and CCA class filters; saved views remember tab, filters and columns; the column chooser adds serial, location, purchase date, residual, method |
| 5 | Amounts | Cost, accumulated amortization, book value, right-aligned; totals row for the tab |
| 6 | Source | Opens the bill line, journal line or import the asset came from |
| 7 | Actions | Add asset, Create from a bill, Import register (hidden for read-only roles) |

### I-01.2 Asset form with accounting and tax books

![Asset form](wireframes/i01-118-asset-form.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Asset type | Picker of the organisation's asset types; shows the cost, accumulated-amortization and expense accounts and fills the book and tax defaults |
| 2 | Header | Number (auto, editable), name, serial, location, purchase and in-service dates, cost, source link |
| 3 | Accounting book | Method straight-line / declining balance; useful life (months) for SL, rate for DB (the other is disabled); residual; convention; opening accumulated amortization only for assets bought before the conversion date |
| 4 | Tax book (CCA) | CCA class picker with number, description, rate and method badge, filtered to classes in force on the in-service date; half-year rule (class default), AII, immediate expensing; cost-cap notice for capped classes (10.1) |
| 5 | Schedule preview | Five years of amortization, book value, CCA, UCC and their difference; formula notes; recalculates as you type |
| 6 | Preview states | Loading skeleton; "can't calculate" names the missing input |
| 7 | Field errors and actions | Each rule answers with its own named field error under the field; Save draft, Register asset, Cancel |

### I-01.3 Empty, loading, error, gated and read-only states

![Register states](wireframes/i01-119-asset-register-empty-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | First run | One sentence, three buttons (Add asset, Import register, Create from a bill); start date = conversion date |
| 2 | Loading | Skeleton strip, tabs and rows; "Loading fixed assets" in the live region |
| 3 | Error | Message, Retry and a support reference; the page frame stays |
| 4 | Gated | Package without the feature key `assets.register`: card names the product, "See packages"; the API answers 402 with the product name |
| 5 | Read-only | Explanation banner; add / import / register / row actions not rendered; rows open read-only forms |

### I-01.4 Reconciliation strip

![Reconciliation strip](wireframes/i01-120-reconciliation-strip.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Balanced | Green with ✓ and the date checked; "By asset type" opens the breakdown |
| 2 | Checking | Skeleton while the GL balances load; the list is usable meanwhile |
| 3 | Failed | Amber message with Retry; only the strip is affected |
| 4 | No access to balances | Register total only, GL figures hidden for roles without balance access |
| 5 | Out of balance | Red with ✕, the total difference and "Show what differs" |
| 6 | By asset type | Register vs GL for cost and accumulated amortization, with the accounts |
| 7 | Offending lines | Journal lines on the asset accounts not tied to an asset, each opening its source, with "Create asset from this line" |

## H-05 · Costing (H-05-T02)

Phase 2, deliverable H-05 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-05
card; ADR-0011). Low-fidelity frames for the costing card of the inventory settings, the
landed-cost dialog on a bill line and the "Why this cost?" popover of the stock card. Same
conventions as above (yellow numbered markers, legend under each frame, Canadian sample data that
continues the H-03 / H-04 frames: CH-100 Oak dining chair, Main Warehouse). Screens are built from
`@numo9/ui` only (H-05-T13 … T15). The design is original: Xero costs inventory at average only,
with no FIFO, landed cost or cost explainer (gap #18), and its screens were not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-05 pull request.

Rules fixed here (binding for H-05-T03 … T18):

- **Method and scope are organisation settings** — moving average (default) or FIFO; one cost per
  item, or per location. A change takes effect on the **first day of a fiscal year**, never on a
  date that already has movements, and is audited; the card says what is in force and what is
  scheduled in plain words.
- **Landed cost is allocated from a posted bill line** to goods-receipt lines by value (default),
  quantity or weight, **exactly to the cent** (penny to the largest line). The preview shows the
  on-hand part (→ Inventory) and the sold part (→ COGS) before anything posts.
- **Every cost is explainable** — the popover shows the numbers the API returns: the average
  arithmetic before the movement, or the FIFO layers consumed, plus the corrections linked to the
  movement (back-dated receipt, back-order filled).
- **History never changes** — corrections appear as their own "Cost correction" rows, linked to
  the movement they correct.

### H-05.1 Costing settings card

![Costing settings card](wireframes/h05-114-costing-settings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Card | Costing card on Inventory settings; editing needs `inventory.items.write` |
| 2 | Method | Moving average (recommended, default) or FIFO, each explained in one line |
| 3 | Scope | Location costing on / off; off = one cost per item, transfers move quantity not value |
| 4 | Effective from | First day of a fiscal year only; never a date that already has movements |
| 5 | Summary | Setting in force and the scheduled one, with what happens at the change |
| 6 | Messages | The server's refusal as sent (mid-year date, date with movements) |
| 7 | Actions | Save, Cancel |
| 8 | History | Dated settings with who and when; changes are in the audit log |

### H-05.2 Landed-cost dialog

![Landed-cost dialog](wireframes/h05-115-landed-cost-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Entry point | "Allocate to receipts" on a posted bill line (not a tracked item line) |
| 2 | Receipts | Goods-receipt lines with quantity and value; choose one or more |
| 3 | Basis | By value (default), by quantity, by weight (a weight entered per receipt in the dialog) |
| 4 | Preview | Per receipt line: allocated amount, on-hand part to Inventory, sold part to COGS |
| 5 | Exactness | Allocation sums to the line amount; penny remainder to the largest line |
| 6 | Actions | Apply posts revaluations and one journal; Cancel leaves nothing |

### H-05.3 "Why this cost?" popover

![Why this cost popover](wireframes/h05-116-why-this-cost.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Trigger | On each stock-card row with a value; keyboard accessible (Enter opens, Esc closes) |
| 2 | Title | The unit cost, the method and scope in force on the movement's date |
| 3 | Average | Quantity and value before the movement, the division and the multiplication |
| 4 | Corrections | Each correction of the movement with its date, amount and cause; effective cost |
| 5 | FIFO | The layers consumed, oldest first: receipt, quantity × cost, what is left |

## J-03 · Time & expense to invoice (J-03-T01)

Phase 2, deliverable J-03 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, J-03
card, §3.1, §3.5, §3.6). Low-fidelity frames for the billable-items picker drawer inside the invoice
editor (grouped list, select all, grouping options, mark-up on expenses, running total) and for the
project page's "Invoice unbilled" action with the unbilled work-in-progress report and the billed
badge in the time list. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data). Screens are built from `@numo9/ui` only (J-03-T08, T09). The design is
original: Xero's "Assign expenses to a customer" and its project invoicing screens were not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the J-03 pull request.

Rules fixed here (binding for J-03-T02 … T11):

- **What can be billed.** Approved billable time (J-02) and billable expenses — a posted bill's line
  or an approved expense claim's line flagged billable with the customer and project (J-03-T03) —
  that are on no invoice. Only the invoice customer's entries are offered: time through its
  project's customer, expenses through the customer on the line.
- **Billed at most once.** Each entry has at most one active link to an invoice line (a database
  rule). Two people pulling the same entry at the same time: the first wins, the second is told it
  is already billed and nothing of theirs is added.
- **One currency.** Time is valued in the organisation's base currency; an expense in its document's
  currency. An entry in another currency than the invoice's is listed with the reason and can't be
  added (invoice it in that currency).
- **Grouping** makes the lines: one per entry, per task (expenses: per project), per day, or one
  summary line — time and expenses on separate lines. A group at one rate is "hours × rate"; a group
  mixing rates is one line of 1 × the sum. **Mark-up %** applies to expenses only (cost × (1 +
  mark-up)).
- **Running total** is the server's figure for the lines the selection would add (before tax): it
  equals the lines added.
- **Release and re-link.** Deleting a billed line on a draft, removing it in a revision (D-03b),
  deleting the draft or voiding the invoice puts its entries back to Approved; lines kept in a
  revision stay linked to the new revision. Credit notes that credit the invoice in full release
  its entries; a partial credit note leaves them billed (credit notes have no void).

### J-03.1 Billable items picker drawer

![Billable items picker](wireframes/j03-121-billable-items-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Add billable items | On a draft invoice once the customer is chosen; the editor is saved first |
| 2 | Filters | Project, entries up to a date, time and/or expenses |
| 3 | Grouped list | Project › task › entries with select all (whole list or a project); time shows person, notes and hours, expenses the supplier or claim |
| 4 | Not addable | Another currency, named with the way out; entries on another invoice are never listed |
| 5 | Grouping and mark-up | Per entry / task / day / summary; mark-up % on expenses |
| 6 | Running total | Entries, hours, lines and the total the lines add (server figure) |
| 7 | Billed badge | Lines carrying entries are marked; removing one releases its entries |

### J-03.2 Invoice unbilled, unbilled WIP and the billed badge

![Invoice unbilled and WIP](wireframes/j03-122-invoice-unbilled-wip.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Invoice unbilled | Opens a new draft invoice for the project's customer with the picker on the project |
| 2 | Unbilled figures | Unbilled time (hours, value) and expenses of the project — the WIP report's numbers |
| 3 | Billed badge | A billed entry links to its invoice; billed time can't be unapproved |
| 4 | Unbilled WIP report | K-01 report as at a date, grouped by project or customer |
| 5 | Totals | Equal the unbilled entries; mark-up isn't applied (expenses at cost) |

## H-06 · Batch/serial & expiry (H-06-T01)

Phase 2, deliverable H-06 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-06
card; gap #18 lot/serial). Low-fidelity frames for the tracking settings of an item (with the
organisation's expired-batch and expiry-alert settings), the batch / serial picker of the stock
line grid and the traceability report. Same conventions as above (yellow numbered markers, legend
under each frame, Canadian sample data continuing the H-03 … H-05 frames). Screens are built from
`@numo9/ui` only (H-06-T11, T12). The design is original: Xero has no lot, serial or expiry
tracking (gap #18), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-06 pull request.

Rules fixed here (binding for H-06-T02 … T13):

- **Tracking mode per item** — none (default), batch / lot, or serial number; only tracked stock
  can be batch- or serial-tracked. The mode **can't change once the item has stock movements**
  (409 with the reason).
- **Batches** have a number (unique per item), a manufacture date and an expiry date; quantity per
  batch and location never goes below zero. **Serials** are unique per item (the same number on
  two items is allowed), quantity 1, in **one location at most**, issued once; a returned serial
  re-enters stock.
- **Every movement of a batch or serial item says which** — receipts name new or existing batches
  (with dates) or serials; issues pick batches or serials in stock at the location. The count must
  equal the line quantity.
- **First-expiry-first-out suggestion** — earliest expiry with stock at the location, expired
  batches skipped. Issuing an expired batch **warns** (default) or is **blocked** (organisation
  setting).
- **Expiry chips** — amber when the batch expires within 30 days, red once expired. A daily job
  notifies the bookkeepers N days (default 30) before a batch with stock expires.
- **Traceability both ways** — where a batch or serial came from (receipt, supplier) and where it
  went (documents, customers, transfers, adjustments), every row linking to its document.

### H-06.1 Tracking settings on the item

![Tracking settings](wireframes/h06-117-item-tracking-settings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Card | Tracking card on the item's Details tab (tracked stock only); editing needs `inventory.items.write` |
| 2 | Mode | None / batch / serial, one line of help each |
| 3 | Lock | Refused (409 `inventory.item.tracking_locked`) once the item has stock movements |
| 4 | Organisation setting | Issuing an expired batch: warn and allow (default) or block |
| 5 | Expiry alerts | Days before expiry (default 30); daily notification to owners, admins, accountants |
| 6 | Item tab | Batches/Serials tab: batch × location (or serial) with expiry chip and Trace link |

### H-06.2 Batch / serial picker in the line grid

![Batch serial picker](wireframes/h06-118-batch-serial-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Picker cell | On lines of batch / serial items; `Ctrl+B` from any cell of the line opens it |
| 2 | Count | Serials chosen against the line quantity; the line can't post until they match |
| 3 | Paste many | One per line, or comma / tab / space separated; duplicates dropped and named |
| 4 | Range | Prefix, from, to, digits → `SN-001 … SN-100` |
| 5 | Scan | The item barcode scanner (camera); each read adds one serial |
| 6 | Suggest | First-expiry-first-out from the location's batch stock (API), expired skipped |
| 7 | Batch rows | Batch, expiry chip, quantity at the location, quantity to take; new batch on receipts |

### H-06.3 Traceability report

![Traceability report](wireframes/h06-119-traceability-report.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Find | Batch or serial number (with its item); opened from the item tab too |
| 2 | Header | Dates, expiry chip, received and on hand per location (serial: status and location) |
| 3 | Backward | Receipts with the supplier and a link to the document |
| 4 | Forward | Every movement out: document, customer or destination, quantity |
| 5 | Customers | Who received the batch and how much — the recall list |
| 6 | Serial chain | In date order, including a return and the re-sale |

## I-02 · Book depreciation runs (I-02-T01)

Phase 2, deliverable I-02 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, I-02
card, §3.1 "Preview before commit" and "Explain every number"). Low-fidelity frames for the
depreciation run wizard (period → preview → post), the rollback dialog and the fixed-asset
continuity report. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data: Maple & Pine Supply Co., `ca_v1` accounts — 1621 / 1631 / 1641 accumulated
amortization, 6500 Amortization of tangible assets). The run screens live under the register's
area (`/assets/depreciation-runs`, `/assets/continuity`) and use `@numo9/ui` only (I-02-T12, T13).
The design is original; Xero's "Run depreciation" screen was not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the I-02 pull request.

Rules fixed here (binding for I-02-T02 … T15):

- **Preview before commit.** Choosing a period end previews every registered asset's charge
  (catch-up months included) by asset type with per-asset expand; nothing posts until "Post".
- **JE = preview = schedule.** The posted journal (type Depreciation, Accounting book) has one
  debit to the amortization expense and one credit to the accumulated amortization account per
  asset type, and its total equals the preview total and the per-asset schedules.
- **One run per period.** A second post for the same period end — a double click, a second person,
  the scheduled monthly run — answers "already run" with the existing journal; never two journals.
- **Locks are named.** A period end on or before the GL lock is refused with "GL locked to
  30 Jun 2026"; rollback of a run in a locked period is refused the same way.
- **Rollback is explicit and reasoned.** Latest posted run only, reason required, by reversal
  journal; book values return to what they were before the run; the reason is audited.
- **Continuity ties to the GL.** Opening + additions − disposals = closing for cost and for
  accumulated amortization, and the closing columns equal the GL balances at the To date.

### I-02.1 Run wizard

![Run wizard](wireframes/i02-121-depreciation-run-wizard.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Last run badge | Period end and journal of the latest posted run (also on the register header); none → "No run yet" |
| 2 | Steps | Period → Preview → Post; Back keeps the chosen period |
| 3 | Period end | Month-end picker defaulting to the last month end; explains what the run covers (the month, catch-up months) |
| 4 | Refusals | GL lock ("GL locked to 30 Jun 2026") and "already run" (with the journal, date and person); nothing posts |
| 5 | Preview grid | By asset type with ▸ expand per asset: months, opening accumulated, charge, closing accumulated, book value, accounts; virtualised for 5,000 assets |
| 6 | Totals | Per type and overall; the total equals the sum of the per-asset schedules |
| 7 | Post | One click, labelled with the amount; disabled while posting; one journal, type Depreciation, Accounting book |
| 8 | Success toast | "Posted JNL-0419 — 9,809.61" with a link to the journal |

### I-02.2 Rollback dialog

![Rollback dialog](wireframes/i02-122-rollback-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Runs list | Period end, status chip (Posted / Rolled back, text not colour only), journal and its reversal, charge, who and when; "Roll back…" only on the latest posted run |
| 2 | Reason | Required (10 characters at least); kept in the audit log |
| 3 | Locked period | "GL locked to …" when the run's period end is on or before a lock; the action is refused |
| 4 | Actions | Cancel / Roll back run; the run becomes Rolled back and the period can be run again |

### I-02.3 Continuity report

![Continuity report](wireframes/i02-123-continuity-report.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Filters | From and To dates (defaults: fiscal year start → last month end); by asset type or by asset |
| 2 | Export | PDF and XLSX through the report engine (K-01) — same rows and totals as the screen |
| 3 | Roll-forward | Cost (opening, additions, disposals, closing) and accumulated amortization (opening, charge, disposals, closing), NBV; totals row |
| 4 | Ties to the GL | Closing cost and accumulated equal the GL balances of the types' accounts at the To date (✓, or the difference in red with the reconciliation drill-down) |
| 5 | Drill-down | Asset type → its assets; amounts → the journals behind them |

## H-07 · Reorder & stock reports (H-07-T01)

Phase 2, deliverable H-07 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-07
card; gap #18 reorder, EXTRA X3 mobile stock-take, X4 grouped suggestions). Low-fidelity frames for
the reorder fields on the item's Stock tab with the items list's low-stock badges, the reorder
suggestions screen, the stock take (desktop variance review and the 375 px counting layout) and
the stock report layouts. Same conventions as above (yellow numbered markers, legend under each
frame, Canadian sample data continuing the H-03 … H-06 frames). Screens are built from `@numo9/ui`
only (H-07-T12 … T15). The design is original: Xero has no reorder level, no suggestions, no
stock take and only basic item reports (gap #18), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-07 pull request.

Rules fixed here (binding for H-07-T02 … T17):

- **One reorder rule per item × location** — reorder point, reorder quantity, optional max level,
  "use EOQ" (H-11; until the EOQ engine exists the reorder quantity is used and the row says so)
  and what the alert compares: on hand (default) or available (on hand − reserved). A reorder
  point of 0 means no alerts.
- **Low-stock alert** when the compared quantity is **below** the reorder point, evaluated after
  every stock change (on commit) and nightly; **one open alert per item × location**, resolved when
  stock is back at or above the point. The nightly job sends one digest of new alerts.
- **Suggested quantity** = max(reorder qty or EOQ, max level − (on hand + on order)), rounded up to
  the preferred supplier's minimum order quantity; rows are grouped by preferred supplier; an item
  without one shows "Choose supplier". "Create draft POs" makes one draft PO per supplier at the
  supplier's last cost (else the item's purchase price).
- **Stock take** — draft → counting (snapshot of the system quantity at the start; nothing is
  frozen) → submitted → approved. Expected = snapshot + movements since the start; variance =
  counted − expected; approval posts one adjustment with reason **Stock count**. With "separate
  approver" on (default) the person who counted can't approve. Blind count hides the snapshot
  until the count is submitted.
- **Stock reports** in the K-01 engine: valuation (as at, by item / category / location, the
  costing method shown, total tied to the GL inventory balance in a tie-out footer), movement
  summary and detail, stock aging (0–30 / 31–90 / 91–180 / 181–365 / > 365 days by receipt date).
  No book selector: inventory isn't book-specific. Exports PDF / XLSX / CSV are the screen.

### H-07.1 Reorder fields and low-stock badges

![Reorder fields](wireframes/h07-124-reorder-fields.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Reorder card | On the item's Stock tab (tracked items); editing needs `inventory.items.write` |
| 2 | Rule row | Location, reorder point, reorder qty, max level; reorder point 0 = no alerts |
| 3 | Use EOQ / alert on | EOQ from H-11 (fallback: reorder qty, flagged); compare on hand or available |
| 4 | Low-stock chip | Red chip per location below its point; open since; resolves itself |
| 5 | Items list | "Low stock" badge with the number of locations below their point |

### H-07.2 Reorder suggestions

![Reorder suggestions](wireframes/h07-125-reorder-suggestions.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Filters | Location; below the reorder point (default) or every rule |
| 2 | Suggested qty | max(reorder qty or EOQ, max level − (on hand + on order)), MOQ rounding shown |
| 3 | No supplier | "Choose supplier" picker; the row can't go on a PO until one is chosen |
| 4 | Create draft POs | `Space` selects, `p` creates — one draft PO per supplier |
| 5 | Review drawer | The drafts with links to the PO editor; submit for approval |
| 6 | Empty state | "Every item is above its reorder point." |

### H-07.3 Stock take (desktop and 375 px)

![Stock take](wireframes/h07-126-stock-take.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Location, status, snapshot time, blind count flag |
| 2 | Expected | Snapshot + movements since the start (sales continue during the count) |
| 3 | Variance | Counted − expected; batch / serial lines name their batch or serial |
| 4 | Approve | Posts the count adjustment; refused for the counter when "separate approver" is on |
| 5 | Scan | Camera or wedge scanner, or type an item code / SKU / barcode |
| 6 | Mobile card | 44 px targets, +/− steppers, numeric keypad |

### H-07.4 Stock reports

![Stock reports](wireframes/h07-127-stock-reports.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Parameters | As at (valuation, aging) or period (movements); group by; location |
| 2 | Header | Costing method named; no book selector |
| 3 | Tie-out footer | Total stock value, GL inventory balance, difference (green 0.00 or a warning) |
| 4 | Other reports | Movement summary / detail; aging buckets by receipt date |
| 5 | Export | PDF / XLSX / CSV through the shared runner — same rows as the screen |

## K-04 · Budgets (K-04-T01)

Phase 2, deliverable K-04 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, K-04
card). Low-fidelity frames for the budget grid with its fill helpers and for the Budget vs actual
report in the K-01 report engine. Same conventions as above (yellow numbered markers, legend under
each frame, Canadian sample data: Maple & Pine Supply Co., `ca_v1` accounts). The grid lives under
Accounting (`/accounting/budgets/<id>`) and reuses the LineGrid of `@numo9/ui` in **constrained
mode** (fixed rows, no add / delete / reorder); the report runs in the K-01 runner
(`/reports/budget-vs-actual`). The design is original; Xero's budget manager was not copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the K-04 pull request.

Rules fixed here (binding for K-04-T02 … T09):

- **One row per account × project** (the project is the tracking dimension, J-01; "—" = no
  project), one column per month of the budget's fiscal year, a row total. A cell is unique per
  (budget, account, project, month).
- **Budgets per book.** A budget belongs to the Accounting book by default, or the Tax book (K-07);
  its actuals come from that book only.
- **Versions.** Several budgets per fiscal year: Original and Revised; a Draft is editable, an
  Approved budget is read-only (it feeds the report default and the commitment report), Archived is
  kept for history. One approved budget per fiscal year, book and version.
- **Fill helpers** act on the selected rows: copy last year's actuals (same months a year earlier),
  change by ± %, spread an annual amount evenly (12,000 → 1,000 a month; cents left over go to the
  last month so the total is exact) or by last year's monthly pattern (even when last year had no
  activity). Nothing is saved until Save.
- **Variance = actual − budget**, both in the account's natural sign (revenue and expenses shown
  positive). Revenue above budget and expenses below budget are **Favourable**, the opposite
  **Unfavourable**, zero **On budget** — always as words with an icon, colour only repeats them.
- **Drill-down.** An actual figure opens the K-01 drill drawer (ledger lines → source document); a
  budget figure opens the budget lines behind it; a variance has no drill.

### K-04.1 Budget grid with fill helpers

![Budget grid](wireframes/k04-124-budget-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Name, version chip (Original / Revised), status chip (Draft / Approved / Archived, text), book |
| 2 | Actions | Import / export XLSX (the export re-imports to the same budget: round-trip equal); Approve makes it read-only |
| 3 | Fill helpers | Act on the selected rows; copy actuals, ± %, spread even, spread by last year's pattern |
| 4 | Grid | LineGrid, constrained: fixed rows, 12 money columns, row total, month totals in the footer |
| 5 | Keyboard | Tab / Shift+Tab across months, Enter and ↓ to the next row, ↑ back; forgiving amounts |
| 6 | Save | Sends the grid; refused rows are named with the reason; Add rows picks accounts and projects |

### K-04.2 Budget vs actual report

![Budget vs actual](wireframes/k04-125-budget-vs-actual.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Parameters | Budget (the approved Revised, else Original, by default), period presets, comparison (prior year actuals optional), project, book |
| 2 | Assessment | Favourable / Unfavourable / On budget per row and on net income, as words |
| 3 | Drill | Actual → ledger lines; budget → budget lines; variance none |
| 4 | Rule | "Variance = actual − budget" in plain words under the table |
| 5 | Drawer | The K-01 drill drawer; its total equals the figure |

## H-08 · Simple assemblies (BOM) (H-08-T01)

Phase 2, deliverable H-08 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, H-08
card; gap #18 BOM). Low-fidelity frames for the bill-of-materials tab on an assembled item (with
the cost roll-up preview), the build dialog and the max-buildable indicator with a posted build
and its unbuild dialog. Same conventions as above (yellow numbered markers, legend under each
frame, Canadian sample data continuing the H-03 … H-06 frames: SET-5 Oak dining set built from
TB-200 Oak table, 4 × CH-100 Oak dining chair, PT-500 Wood stain (batch-tracked) and HW-12
Hardware kit). Screens are built from `@numo9/ui` only (H-08-T08, T09). The design is original:
Xero has no bills of materials or assemblies (gap #18), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-08 pull request.

Rules fixed here (binding for H-08-T02 … T11):

- **Single level, versioned.** An assembled item (tracked stock) has bills of materials numbered
  v1, v2…, each with an **effective-from date** and a status: draft (editable), active (in force
  from its date until the next active version's) or archived. The version in force on a date is
  the active one with the latest effective date on or before it. An active version is never
  edited: changes are a new version, so the builds made with the old one keep their history.
- **Components** are tracked stock items, each once per version, with a quantity per assembled
  unit in the **component's base unit** and an optional scrap % (0 ≤ scrap < 100). The assembly
  can't be its own component, and no chain of bills may lead back to it (A → B → A is refused
  with the path).
- **Roll-up** = Σ current cost (the costing method's, at the location) × quantity × (1 + scrap %),
  plus the optional labour / overhead per unit; shown as a preview — the build posts at the costs
  on its own date.
- **Needed quantity** of a component for a build of N = N × quantity × (1 + scrap %), **rounded up**
  to the component's quantity precision (whole units for serial-tracked components).
- **Max-buildable** at a location = the lowest, over the components, of on hand ÷ gross quantity
  per unit (whole assembled units), with the **limiting component** named. Components that allow
  back-orders are flagged but don't limit, and don't block a build.
- **Build** = one transaction: component issues at their cost, finished-goods receipt at Σ component
  cost + labour / overhead (credited to an absorption account), numbered `BLD-0001`. A component
  short at the location blocks the build (409) unless back-ordering is allowed for it.
  Batch / serial components carry their picks (H-06); a batch- / serial-tracked assembly names its
  new batch / serials.
- **Unbuild** reverses a posted build at the same costs (reason required, the finished goods must
  still be on hand); the build becomes Reversed.

### H-08.1 Bill of materials tab with cost roll-up

![BOM tab](wireframes/h08-124-bom-tab.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tab | Bill of materials tab on tracked items; reading needs `inventory.stock.view`, editing `inventory.stock.manage` |
| 2 | Versions | Version picker with effective date and status; New version copies the lines into a draft; Activate checks the rules |
| 3 | Grid | Component, quantity per assembled unit (component base unit), scrap %, gross quantity, unit cost, line cost |
| 4 | Add | Tracked stock items only, each once; editable on a draft version only |
| 5 | Cycle | Self-reference and cycles across bills refused (`inventory.bom.cycle`) naming the path |
| 6 | Roll-up | Current costs at the chosen location, scrap included, labour / overhead, cost per unit |
| 7 | Max-buildable | "Can build up to N" with the limiting component; Build… opens the build dialog |

### H-08.2 Build dialog

![Build dialog](wireframes/h08-125-build-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Assembly (version in force on the date), quantity, location, date |
| 2 | Indicator | Max-buildable at the location, refreshed when quantity or location changes |
| 3 | Picker | Batch / serial picker (H-06) for tracked components; FEFO suggestion for batches |
| 4 | Needed | Quantity × gross quantity per unit, rounded up; back-order shown, not blocking |
| 5 | Labour | Optional labour / overhead amount and the absorption account it credits |
| 6 | Preview | Components at current cost + labour = finished-goods cost and unit cost |
| 7 | Refusal | A short component (no back-order) blocks the build: 409 naming on hand and needed |

### H-08.3 Max-buildable indicator, posted build and unbuild

![Max-buildable and unbuild](wireframes/h08-126-max-buildable-unbuild.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | States | Green (enough for the quantity), amber (fewer), red (none), grey (no active bill) |
| 2 | Tooltip | How N is computed; back-order components flagged, not limiting |
| 3 | Movements | Assembly issues at cost, assembly receipt at Σ cost ÷ quantity; drill to the stock card |
| 4 | Journal | Dr finished-goods inventory / Cr component inventory when the accounts differ (nothing when they are the same) and Dr inventory / Cr absorption for labour |
| 5 | Unbuild | On a posted build (`inventory.stock.post`); the build becomes Reversed |
| 6 | Reason and date | Reason required; date defaults to the build's; lock dates apply (423) |

## I-03 · Discretionary CCA claim incl. full-CCA-as-loss (I-03-T01)

Phase 2, deliverable I-03 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, I-03
card, gap #34 "real CCA tax book"). Low-fidelity frames for the CCA schedule (the Schedule 8
equivalent) with its live impact panel, the impact panel and loss-toggle states, and the posting
confirmation and reopen dialogs. Same conventions as above (yellow numbered markers, legend under
each frame, Canadian sample data: Maple & Pine Supply Co., `ca_v1` accounts). Like the K-07 tax-book
frames, every I-03 frame carries the **TAX BOOK** badge and the purple tax-book accent
(`#7A2E8E` border, `#F3E8F7` panels) so nobody mistakes it for the accounting book. The screen
lives under Tax (`/tax/cca/<tax year>`) and uses `@numo9/ui` only (I-03-T20, T21). The design is
original; no third-party CCA screen was copied.

Worked figures used on every frame (the deliverable's acceptance fixture): net income for tax
before CCA **500.00**; Class 8 addition 10,000.00 (half-year rule → 5,000.00, 20 % → max 1,000.00)
and Class 10 opening UCC 2,666.67 (30 % → max 800.00): maximum CCA **1,800.00**. Claiming the
maximum gives net income for tax **(1,300.00)** and a **1,300.00** non-capital loss carried
forward; the optimal claim of 500.00 gives net income 0.00 and leaves 1,300.00 more UCC for next
year.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the I-03 pull request.

Rules fixed here (binding for I-03-T02 … T24):

- **Tax book only.** The schedule, impact panel and posting are the tax book (K-07); the badge is on
  every screen and the posting dialog says "Accounting book unchanged". The claim posts one
  tax-adjustment journal (every line book `tax`): Dr Capital cost allowance (tax book) / Cr
  Accumulated CCA (tax book), and — when book amortization of the year is in the tax book — Dr
  accumulated amortization / Cr amortization expense to take it out.
- **One editable column.** Only Claim is editable, 0 ≤ claim ≤ max CCA of the class; per row the
  quick buttons 0 · Optimal (the claim that brings net income for tax to 0, classes in grid order)
  · Maximum. Totals and the PDF/XLSX export show the same figures as the screen.
- **Loss toggle with a consequence sentence.** "Claim maximum even if it creates or increases a
  loss" sets every claim to its maximum; the sentence under it says what happens in words
  ("Creates a non-capital loss of 1,300.00 carried forward", "Increases the non-capital loss by
  …", or "No loss").
- **One claim set per tax year:** Draft → Posted → Reopened (→ Posted again). Posting is refused on
  or before the Sales tax or GL lock, naming it; reopening needs a reason, reverses the journal and
  is audited.
- **No lost updates.** The claim set has a version; a second save from a stale screen is refused
  with who changed it and when ("reload").
- **G-08 stays honest.** Any saved, posted or reopened claim marks the corporate tax computation
  out of date until it is recomputed.

### I-03.1 CCA schedule with impact panel

![CCA schedule](wireframes/i03-130-cca-schedule.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax-book badge | "TAX BOOK" badge and purple accent border on the whole screen (K-07 convention) |
| 2 | Tax year and status | Tax year picker (start – end, days; a short first year shows e.g. 184 days), status chip Draft / Posted / Reopened as a word, version and last save |
| 3 | Actions | Export PDF / XLSX (same totals as the screen); Post claim… labelled with the total claim; hidden without `tax.cca.claim` |
| 4 | Claim | The only editable cell, forgiving amounts; above the class's max CCA or below 0 is refused inline |
| 5 | Quick buttons | 0 · Optimal · Max per class; Optimal fills classes in grid order until net income for tax is 0 |
| 6 | Totals | Opening UCC, additions, dispositions, ½-year / AII adjustment, max CCA, claim, closing UCC; recapture and terminal loss per class under the grid |
| 7 | Loss toggle | "Claim maximum even if it creates or increases a loss" with the consequence sentence |
| 8 | Impact panel | Always visible: NI before CCA, CCA claimed, NI after, loss created / increased, loss carried forward, UCC carried forward; updates live as a claim is typed |
| 9 | Out-of-date indicator | Corporate tax (G-08) computed with an older claim set version → "out of date — recompute" |

### I-03.2 Impact panel and loss toggle — states

![Impact panel states](wireframes/i03-131-cca-impact-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Optimal | Claim 500.00 of 1,800.00 → NI 0.00, no loss, UCC 1,300.00 higher next year |
| 2 | Maximum even if loss | Claim 1,800.00 → NI (1,300.00), "Creates a non-capital loss of 1,300.00 carried forward" |
| 3 | Loss year already | NI before CCA (200.00) → the whole claim increases the loss: "Increases the non-capital loss by 1,800.00 (to 2,000.00)" |
| 4 | Toggle | Off restores the previous claims; the sentence is announced to screen readers when it changes |
| 5 | G-08 stale | Shown after a claim is saved, posted or reopened; cleared when G-08 recomputes |
| 6 | Posted | Read-only claims, the journal and date; Reopen… with a reason |

### I-03.3 Post claim and reopen

![Post and reopen](wireframes/i03-132-cca-post-reopen.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Tax year, journal date (the tax year end), journal type Tax adjustment, tax-book badge |
| 2 | Journal preview | Dr Capital cost allowance (tax book) / Cr Accumulated CCA (tax book); the book-amortization reversal lines (Dr accumulated amortization / Cr amortization expense, book tax) when amortization is in the tax book; adjustment categories CCA (403) and Amortization add-back (104) |
| 3 | Accounting book unchanged | Stated in words; the accounting trial balance and P&L are identical before and after |
| 4 | Refusals | Sales tax or GL lock on or after the tax year end → the action is refused naming the lock |
| 5 | Post | One transaction: journal, claim set Posted, loss carry-forward row |
| 6 | Reopen reason | Required (10 characters at least), kept in the audit log |
| 7 | Reopen | Reverses the journal (never edits or deletes it), removes the year's carry-forward, claim set Reopened, G-08 marked out of date |

## E-05 · Receipt & bill capture (E-05-T01)

Phase 2, deliverable E-05 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, E-05
card; gaps #32 per-field confidence and period tagging, #51 capture included in Accounting).
Low-fidelity frames for the capture review: the split-view review screen, the confidence and
failure states, batch mode and the empty state. Same conventions as above (yellow numbered
markers, legend under each frame, Canadian sample data: Maple & Pine Supply Co., a Staples receipt
with HST 13 %, a French "facture" from Bureau en Gros). The capture inbox lives under Purchases
(`/purchases/capture`, review at `/purchases/capture/<item>`) and reads the A-06 documents inbox;
screens are built from `@numo9/ui` only. The design is original: Xero's "Files" inbox and Hubdoc
were not copied (xero_teardown gap #32: no per-field confidence, no period tag).

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the E-05 pull request.

Rules fixed here (binding for E-05-T03 … T22):

- **Nothing is created without confirmation.** Extraction proposes; Confirm makes a **draft** bill,
  expense claim or fixed asset with the file attached — never posted, never approved. Skip leaves
  the item in the inbox; "Not a bill" dismisses it (the file stays in the documents inbox).
- **Confidence per field**, shown as a dot **and** a word (never colour alone): **High ≥ 0.90**
  (green), **Medium 0.60–0.89** (amber), **Low < 0.60** (red, red outline). A field that wasn't
  found is empty and counts as Low.
- **Keyboard flow.** Focus starts on the lowest-confidence field; Tab visits Low fields, then
  Medium, then High (lowest score first within a band). Enter confirms, J / K move to the next /
  previous item (not while typing in a field), Escape leaves a field.
- **Field-region highlight.** Focusing or clicking a field highlights the region of the page it
  was read from (bounding box from the extraction), switching page when needed.
- **Totals cross-check.** When subtotal + tax ≠ total (beyond one cent) the three amounts lose
  confidence and a message says so.
- **Supplier**: matched by BN / GST number first, then by name similarity; when nothing matches,
  "Create supplier" is offered with the BN and address read from the document.
- **Account and tax code**: the supplier's learned hint (from earlier confirmed corrections) first;
  the tax code from the place of supply (G-02) checked against the amounts (13 % of the subtotal
  in Ontario → HST purchase code).
- **Duplicates** (E-02 rules): an invoice number already used by the supplier blocks Confirm with a
  link to the existing bill; a look-alike (same supplier, ±1 % total, ±10 days) is a warning.
- **Read failed — enter manually**: a reader error or timeout (after its retries) keeps the item in
  the inbox with an empty form.
- **Batch mode**: the list of items with their confidence and status; J / K move the current row,
  Enter opens it, X selects, Shift+A selects every all-High item, Shift+Enter confirms the
  selection. Bulk confirm takes only items whose every field is High and that pass the duplicate
  check; the rest stay for review.
- **Period tag**: the document date tags the file with its period (YYYY-MM) and tax year (A-06
  tags), shown under the date.

### E-05.1 Split-view review

![Split-view review](wireframes/e05-133-capture-split-view.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Item counter | "3 of 12 to review"; J / K and the Previous / Next buttons move between items |
| 2 | Viewer toolbar | Zoom out / in, rotate, page navigation for multi-page PDFs |
| 3 | Region highlight | The focused field's region on the page (yellow outline) |
| 4 | Create as | Bill (default), expense claim or fixed asset — each a draft |
| 5 | Account and tax code | Supplier hint first; tax code from place of supply + amount check, with the reason under it |
| 6 | Duplicate | Look-alike warning, or a block with a link when the invoice number is already used |
| 7 | Actions | Confirm (Enter) creates the draft and opens the next item; Skip; Not a bill |

### E-05.2 Confidence and failure states

![Confidence states](wireframes/e05-134-capture-confidence-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Field confidence | Dot + word; High / Medium / Low / Not found; Low fields outlined in red |
| 2 | Tab order | Low first (lowest score first), then Medium, then High |
| 3 | Cross-check | Subtotal + tax ≠ total lowers the amounts' confidence, with the sum in words |
| 4 | Supplier not found | Create supplier with the BN and address from the document, or pick one |
| 5 | Read failed | "Read failed — enter manually"; Try again re-queues the reading |
| 6 | Duplicate blocked | Names the existing bill and links to it |
| 7 | Other states | Reading…, password-protected PDF, not a receipt, foreign currency, credit note, several invoices in one PDF |

### E-05.3 Batch mode

![Batch mode](wireframes/e05-135-capture-batch-mode.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Bulk confirm | Confirms the selected all-High items without a duplicate; the count is in the label |
| 2 | Current row | J / K move it; Enter opens the split view |
| 3 | Selection | X toggles the current row; Shift+A selects every all-High item |
| 4 | Keyboard bar | Every action has a key: 20 receipts without the mouse |
| 5 | Result | "N draft bills created — nothing posted"; the others stay to review |

### E-05.4 Empty state

![Empty state](wireframes/e05-136-capture-empty-state.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Forwarding address | The organisation's A-06 inbound address with a Copy button |
| 2 | Upload | A-06 upload, and a link to the documents inbox |
| 3 | Data residency | Read on Numo9's servers (ADR-0002) unless a paid reader is turned on; nothing created until confirmed |

## H-09 · Best-selling SKU rankings (H-09-T01)

Phase 2, deliverable H-09 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
H-09 card; beyond Xero, EXTRA X11). Low-fidelity frames for the best-sellers screen (chart view),
its table view with the drill-down drawer and export, the 375 px layout, the item detail
**Analytics** tab and the dashboard widget "Top 5 items by margin", with the chart specification.
Same conventions as above (yellow numbered markers, legend under each frame, Canadian sample data
continuing the H-03 … H-08 frames: Maple & Pine Supply Co., CH-100 Oak dining chair, TB-200 Oak
table, SET-5 Oak dining set). The screen lives under Inventory (`/inventory/analytics/best-sellers`)
and is built from `@numo9/ui` plus Recharts (the library the frontend already uses for the
exchange-rate history chart). The design is original: Xero only has a "Sales by item" report (no
margin ranking, no ABC, no rank movement), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-09 pull request. The metric definitions the figures use are in
`docs/analytics/metrics.md` (H-09-T02, accountant sign-off pending).

Rules fixed here (binding for H-09-T02 … T14):

- **Metrics.** Quantity sold in the item's **base unit**; **net revenue** (after line and document
  discounts, before tax, in the organisation's base currency at the document rate); **COGS** from the
  posted stock movements; **margin $** = revenue − COGS and **margin %** = margin ÷ revenue. Only the
  **current invoice revision** counts; credit notes reduce quantity, revenue and COGS **on their own
  date**. Items without any cost (services, untracked goods) rank by quantity and revenue but show
  margin **"n/a"** and are left out of margin rankings.
- **Period and comparison.** Presets (this month, last month, this quarter, last quarter, year to
  date, last 12 months) and a custom range; the comparison period is the period of the same length
  just before. **Rank movement** = previous rank − current rank: ▲ n up, ▼ n down, = same, "new"
  when the item had no sales before — always a glyph and a number, colour only repeats it.
- **Filters**: category (sub-categories included), location, customer, price list (the customer's),
  item type; **Top N / Bottom N** (10 by default, 5 … 50).
- **ABC classes** by share of revenue, cumulative in rank order: A up to 80 %, B the next 15 %, C
  the rest (5 %); the thresholds are an organisation setting. Shown as a chip with the letter.
- **Freshness.** Figures come from the `SalesItemFact` snapshot (nightly rebuild plus incremental
  updates when documents post or are revised); the screen shows **"As of <time>"** and a
  **Refresh** button that rebuilds the organisation's snapshot on demand.
- **Every figure drills** to the invoice and credit-note lines behind it (their total = the
  figure); **Export CSV / XLSX** gives the same underlying rows — their sum equals the widget.
- **Empty state**: "No sales in this period." with a way to change the period — never a blank chart.

**Chart specification** (the dataviz method; values from the design system):

| Aspect | Rule |
|---|---|
| Form | Magnitude per item → **horizontal bar chart** (long item names stay readable), ranked; one series, no legend — the title names the metric and the period |
| Colour | Series slot 1 of the design system: `--color-blue-700` (`CHART_SERIES[0]`, validated pair blue/amber, ≥ 3:1 on both surfaces); dark mode uses the token's dark step, never an automatic flip; status colours are never used for bars |
| Marks | Bars with a 4 px rounded data end anchored at 0 and 2 px gaps; negative margins extend left of the zero line; value label at the bar end in a text token (never the series colour) |
| Axis | One value axis that always includes 0; money compact on the axis (`$12.5K`), exact in tooltip and table; quantity in base units with the unit |
| Interaction | Per-bar hover / focus tooltip (item, value, rank, previous rank, ABC class); click or Enter opens the drill drawer |
| Accessible alternative | Chart ⇄ Table toggle with the same rows and exact amounts; the chart is a labelled image (`role="img"`); axe clean |
| Mobile (≤ 640 px) | Cards with an inline bar, rank movement and ABC chip; filters in a sheet; the table toggle is hidden (the cards are the table) |
| Sparkline (item tab) | 2 px line, last point marked, 12 months of revenue; "Show as table" alternative |

### H-09.1 Best sellers (desktop, chart view)

![Best sellers](wireframes/h09-127-best-sellers.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Metric | Segmented control Quantity · Revenue · Margin $ · Margin % (Margin % ranks only items with revenue and a cost) |
| 2 | Period | Presets + custom range; compare to the previous period of the same length |
| 3 | Filters | Category (with sub-categories), location, customer, price list, item type — chips under the bar |
| 4 | View | Top / Bottom N and Chart ⇄ Table toggle |
| 5 | Bars | Horizontal bars of one hue with the value at the end |
| 6 | Rank | Rank and movement ▲ / ▼ / = / new with the number |
| 7 | ABC | Class chip with the letter |
| 8 | Freshness | "As of <time>" and Refresh (`POST …/rankings/refresh`) |
| 9 | ABC summary | Count and share of each class, thresholds (owners change them) |
| 10 | Drill | A bar or row opens the lines behind the figure |
| 11 | Empty state | "No sales in this period." |

### H-09.2 Table view, drill-down and export

![Table view and drill-down](wireframes/h09-128-table-and-drill.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Table | Rank, movement, item, quantity, revenue, COGS, margin, margin %, ABC — the chart's rows |
| 2 | Services | Margin "n/a" for items without cost |
| 3 | Negative margin | Minus sign, never colour only |
| 4 | Export | CSV / XLSX of the underlying lines (current revisions and credit notes); their sum = the widget |
| 5 | Drawer | Lines of one item in the period with document, customer, quantity and amount; total = the figure |
| 6 | Explanation | Revision number shown; credit notes on their own date |

### H-09.3 Mobile, item Analytics tab and dashboard widget

![Mobile, item tab and widget](wireframes/h09-129-mobile-item-widget.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Mobile header | Freshness and refresh |
| 2 | Controls | Segmented metric, period, filters sheet |
| 3 | Cards | Rank, item, inline bar, value, movement, ABC chip |
| 4 | Item tab | Analytics tab on the item: rank by revenue / quantity / margin with movement (last 90 days) |
| 5 | Sparkline | Revenue per month, last 12 months, with a table alternative |
| 6 | Widget | "Top 5 items by margin" in the K-05 widget library (feature `inventory.analytics.read`), links to the screen |
| 7 | Zero state | A sentence and $0.00 — never a blank tile |

## I-05 · Disposals (I-05-T01)

Phase 2, deliverable I-05 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, I-05
card, gap #34). One low-fidelity frame (number 137, assigned by the coordinator) for the disposal
drawer with its live preview of **both books side by side**, plus the register's Disposed tab with
the undo link. Same conventions as above (yellow numbered markers, legend on the frame, Canadian
sample data: Maple & Pine Supply Co., `ca_v1` accounts); the tax-book column carries the K-07
**TAX BOOK** badge and purple accent (`#7A2E8E` border, `#F3E8F7` panel). The drawer opens from
"Dispose…" on a registered asset (`/accounting/fixed-assets/<id>`) and uses `@numo9/ui` only
(I-05-T10). The design is original; no third-party disposal screen was copied.

Worked figures on the frame: Showroom shelving, cost **6,000.00**, straight-line over 120 months
from 1 Aug 2020 (50.00 a month), depreciated by runs to 31 Mar 2026 (accumulated 3,400.00); sold
on 15 Jun 2026 for **2,000.00** (full-month convention: June is amortized). Catch-up amortization
April–June **150.00**, accumulated removed **3,550.00**, NBV **2,450.00**, **loss 450.00**. Tax:
Class 8, disposition = lesser of 2,000.00 and 6,000.00 = **2,000.00**, no capital gain; the class's
UCC goes from 9,000.00 to 7,000.00 — "Accounting: loss 450.00 · Tax: reduces Class 8 UCC by
2,000.00" (the card's example sentence).

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frame imports into Figma as editable layers. The frame is approved when the project lead signs
off the I-05 pull request.

Rules fixed here (binding for I-05-T02 … T12):

- **Catch-up first.** The asset is amortized to the disposal date with the I-02 calculators and
  its convention (full month: the disposal month counts; half month: only after the 15th) before
  anything is removed; the catch-up is part of the disposal's journal. A disposal dated before
  months a posted run already charged is refused ("roll back the run first").
- **One journal, both books.** Accounting book: Dr accumulated amortization, Dr proceeds clearing,
  Cr cost, Dr loss / Cr gain on disposal. Cost and proceeds clearing are the same fact in both
  books (`both`); accumulated amortization and the gain or loss are accounting-book lines; the tax
  book balances with accumulated CCA (cost − disposition) and, when proceeds exceed the capital
  cost, the capital gain.
- **Tax side.** Disposition = lesser of proceeds and capital cost, added to the class's pool for
  the tax year of the disposal date (I-03); capital gain flagged when proceeds > capital cost;
  recapture and terminal loss are evaluated at the year end on the CCA schedule, not here.
- **Partial disposals** by % of the remaining cost: cost, accumulated amortization and residual
  shrink by that share; the asset stays registered and keeps amortizing the rest.
- **Proceeds** in CAD; a foreign amount is translated at the rate of the disposal date (R-01). The
  proceeds clearing account nets to 0 when the sale's invoice or receive-money line is coded to it
  (link shown in the drawer).
- **Preview = posted.** The preview is the posting service without writing; Post writes the
  journal, the disposal, the asset status and the class pool in one transaction.
- **Refusals name the reason**: the GL lock ("GL locked to 30 Jun 2026: …"), a posted CCA claim
  of the tax year ("reopen it first"); nothing is written.
- **Undo** (Disposed tab, asset page) while the disposal date is after the GL lock, the CCA claim
  of the year is open and no later run charged the asset: the journal is reversed (never edited),
  the asset and the pool are restored, a reason is required and audited.

### I-05.1 Disposal drawer with dual-book preview

![Disposal drawer](wireframes/i05-137-disposal-drawer.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Drawer | Opens over the asset page from "Dispose…" (registered assets, `assets.dispose`); Esc / ✕ closes and focus returns to the button |
| 2 | Date and type | Disposal date (not before in service, not before the asset's last disposal, not in the future); type Sale / Scrap / Trade-in / Lost |
| 3 | Proceeds | Amount (0.00 allowed for scrap / lost); a foreign currency shows the rate of the date; part disposed 100 % or a partial %; proceeds received by an invoice, a receive-money transaction or not yet (clearing) |
| 4 | Summary sentence | Book gain / loss and the tax effect in words, announced to screen readers when it changes |
| 5 | Accounting book | Catch-up amortization, cost removed, accumulated removed, NBV, proceeds, gain / (loss), the journal's lines; refreshed as fields change |
| 6 | Tax book | Class and tax year, capital cost of the part disposed, proceeds, disposition (lesser), capital gain, class UCC before / after; recapture and terminal loss left to the year end |
| 7 | Refusal state | The lock or posted CCA claim is named; Post stays disabled |
| 8 | Post | One transaction; the amounts posted are the preview's |
| 9 | Disposed tab | Disposal date, type and link, gain / (loss); "Undo disposal" while possible, else the reason it isn't (lock) |

## L-01 · Sheets grid editor (L-01-T02)

Phase 2, deliverable L-01 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, L-01
card; Component L — Sheets / working papers). Low-fidelity frames for the sheet workspace, the
formula bar with its cell states, and the tabs / freeze menus, save states, sheets list and keyboard
shortcuts. Same conventions as above (yellow numbered markers, legend under each frame, Canadian
sample data: Maple & Pine Supply Co., a Dec 2026 lead schedule). Sheets live under Accounting
(`/accounting/sheets`, `/accounting/sheets/<id>`); the grid is the `@numo9/ui` `SheetGrid` and the
formula engine follows the [Sheets formula language](../architecture/sheets-formula-language.md)
([ADR-0013](../adr/0013-sheets-grid-and-formula-engine.md)). The design is original: Xero's Classic
Workpapers is a separate product and was not copied; the keyboard follows Excel because accountants
already know it.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the L-01 pull request.

Rules fixed here (binding for L-01-T03 … T16):

- **Keyboard (Excel's).** Arrows move; Shift+arrows extend the selection; Ctrl/⌘+arrows jump to the
  edge of the data; Enter / Shift+Enter and Tab / Shift+Tab commit and move; typing replaces the
  cell, F2 edits it, Esc cancels; Delete clears; Ctrl/⌘+C, X, V copy, cut and paste (TSV and HTML
  tables from Excel and Google Sheets); Ctrl/⌘+Z / Y undo and redo (100 steps, values and formulas);
  Shift+F2 comments; Ctrl+PageUp / PageDown switches tabs; Ctrl+/ (or the toolbar button) opens the
  shortcuts sheet.
- **Formula bar.** Shows the active cell's address (or range) and its full content; `=` starts a
  formula. Typing a function name lists matching functions ("=SU" → SUM, SUMIF) with a one-line
  description; inside a call the signature shows with the current argument marked.
- **Errors explain themselves** on hover / focus: `#CIRC` names the cell path (D7 → D6 → D7),
  `#REF!` a deleted or missing tab, `#NAME?` an unknown function, `#ERROR!` an unreadable formula.
- **Autosave.** Changes are saved about a second after the last edit, cell by cell. The title row
  says Saving… / Saved · 2 s ago / Offline — changes kept / 1 conflict, in words. Two people
  editing different cells: both are saved. The same cell: the second save of that cell is not
  applied; that person sees the cell outlined (dashed) with Keep mine / Use theirs; every other
  change is saved.
- **Formats** per locale: 1234.5 → 1,234.50 (en-CA), 1 234,50 (fr-CA); currency, percent and dates
  the same way. The status bar shows Sum · Average · Count of the selected numbers.
- **Tabs, freeze panes and comments** are saved with the sheet and come back after a reload.
  Renaming a tab rewrites the formulas that name it; deleting one first lists the formulas that will
  show `#REF!`; the last tab can't be deleted.
- **Sheets list** under Accounting: search by name; filter by period, tag and template origin
  (Blank or a template, L-03).
- **Accessibility.** The grid is an ARIA grid (row and column counts and indexes, selected cells);
  moving announces the cell ("B3, 1,234.50, formula =SUM(B1:B2)"); nothing is colour only.

### L-01.1 Sheet workspace

![Sheet workspace](wireframes/l01-138-sheet-workspace.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Title row | Name, period and tag chips, save state in words |
| 2 | Toolbar | Undo / redo, number format, decimals, freeze, comment, insert / delete row |
| 3 | Formula bar | Name box with the active cell or range; the active cell's content in full |
| 4 | Grid | Virtualised rows and columns (200 × 50 at ≥ 55 fps), headers of the selection tinted |
| 5 | Frozen panes | Row 1 and column A stay while scrolling; a thicker rule marks them |
| 6 | Comment | Corner marker; hover or Shift+F2 opens it |
| 7 | Conflict | Dashed outline on a cell someone else saved first (frame 139, D) |
| 8 | Selection | Active cell (thick border) inside the selected range (blue outline) |
| 9 | Tabs | Switch, rename (double-click), add, menu (frame 140) |
| 10 | Status bar | Sum · Average · Count of the selected numbers |

### L-01.2 Formula bar and cell states

![Formula bar and cell states](wireframes/l01-139-formula-bar-and-cell-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Formula bar | Editing in the bar or in the cell, same content |
| 2 | Autocomplete | Functions starting with the typed letters; ↑ ↓, Tab / Enter inserts, Esc closes |
| 3 | Argument hint | Signature, current argument marked, its explanation |
| 4 | References | Outlined in colour in the grid and listed in words |
| 5 | Errors | Reason on hover / focus; `#CIRC` with the cell path |
| 6 | Conflict | Theirs vs yours; Keep mine saves yours over theirs, Use theirs drops yours |
| 7 | Comment | Author and time; edit, delete; saved with the sheet |

### L-01.3 Tabs, freeze panes, save states, sheets list and shortcuts

![Tabs, status and sheets list](wireframes/l01-140-tabs-status-and-sheets-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New sheet | Name, period, tags; opens the workspace |
| 2 | Search and filters | Name search; period, tag, template origin |
| 3 | Rows | Open the workspace; tabs count; last update and who |
| 4 | Shortcuts | The keyboard sheet, Ctrl+/ or the toolbar button (also in the user guide) |
| 5 | Tab menu | Rename, move left / right, delete with the list of formulas that will show `#REF!` |
| 6 | Freeze | None, 1 row, up to the current row, 1 column, up to the current column |
| 7 | Save states | Saving…, Saved · n s ago, Offline, conflicts, read-only (L-03 period lock) |
| 8 | Locale | en-CA / fr-CA number, currency, percent and date formats |


## L-03 · Sheets templates and versioning (L-03-T01)

Phase 2, deliverable L-03 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, L-03
card). Low-fidelity frames for the template gallery, the version timeline and the sign-off /
period-lock states of a working paper, frame numbers 240-242 (the range assigned to this work).
Same conventions as L-01 (yellow numbered markers, legend under each frame, Canadian sample data:
Maple & Pine Supply Co., North Star CPA, Dec 2026). The gallery, the parameters and the ledger
values follow the [Sheets ledger functions](../architecture/sheets-ledger-functions.md) spec. The
design is original (no other product's workpaper screens were copied).

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for L-03-T02 … T09):

- **Templates** belong to Numo9 (built-in), a practice (available to every organisation the practice
  serves) or one organisation. A template has numbered versions; a **published version never
  changes** — a change is a new version. New sheets use the latest published version.
- **New from template** asks for the period (month, quarter or year, or dates), the book and the
  name; `{{period_start}}`, `{{period_end}}`, `{{prior_period_end}}`, `{{book}}`, the
  organisation's name and the accounts a template names by role (bank, AR, AP, loan) or by type
  range are filled in, so ledger formulas resolve to that period at once.
- **Versions**: a save point (with a reason) or a sign-off stores a snapshot of every tab; the
  timeline lists them newest first; **Restore as a copy** makes a new sheet — the current one is
  never overwritten.
- **Sign-off**: Prepared by, then Reviewed by, each with the person and the time, shown as chips at
  the top in words. The reviewer can't be the preparer. Changing any cell after a sign-off clears
  the sign-offs (the reviewer saw another sheet), and says so.
- **Period lock**: when the GL lock date (or a closed year) covers the sheet's period end, the
  sheet is read-only for that person, with the reason and a link to the lock dates; editing it
  again needs the period unlocked.

### L-03.1 Template gallery and new sheet from a template

![Template gallery](wireframes/l03-240-template-gallery.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Scope chips | All, built-in, the practice's, this organisation's — with counts; search by name |
| 2 | Card | Preview of the first tab, name, scope and published version, book |
| 3 | Practice template | Published by the practice for all its clients |
| 4 | Drawer | The latest published version of the chosen template |
| 5 | Parameters | Period, book and name; Create sheet opens the new sheet on that period |

### L-03.2 Version timeline, save point and restore

![Version timeline](wireframes/l03-241-version-timeline.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Save point | Named snapshot of every tab, author and time |
| 2 | Restore as a copy | New sheet "<name> (v2)"; the current sheet is untouched |
| 3 | Timeline | Newest first; sign-offs add snapshots; versions are never edited |
| 4 | Save point dialog | Reason required (≤ 200 characters) |

### L-03.3 Sign-off chips and the period lock

![Sign-off and period lock](wireframes/l03-242-signoff-and-lock.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Chips | Prepared / Reviewed with person and time; Review button |
| 2 | Self-review | Refused with the reason (server refuses too, 409) |
| 3 | Signed off | Both chips; each sign-off stored a version |
| 4 | Edit after sign-off | Sign-offs cleared, in words |
| 5 | Locked period | Read-only with the lock named and a link to the lock dates |

## H-10 · Stock-movement analysis (H-10-T01)

Phase 2, deliverable H-10 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
H-10 card; beyond Xero, EXTRA X10). Low-fidelity frames for the **Movement & cover** screen (the
sortable table with traffic-light cover chips, class filters and ⓘ explainers), its bulk actions,
row action menu and write-down draft dialog, the 375 px card view and the **Analytics** card of the
inventory settings. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data continuing the H-03 … H-09 frames: Maple & Pine Supply Co., CH-100 Oak dining
chair, TB-200 Oak table, SET-5 Oak dining set). The screen lives under Inventory
(`/inventory/analytics/movement`) beside Best sellers and is built from `@numo9/ui`. The design is
original: Xero has no stock-movement, cover or dead-stock analysis, so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-10 pull request. The metric definitions are in `docs/analytics/metrics.md` (H-10-T12).

Rules fixed here (binding for H-10-T02 … T12):

- **One row per item × location** of tracked stock with stock on hand, or with sales or movements in
  the window. **Window** 30 / 90 / 180 / 365 days ending on the analysis date (the organisation's
  default window comes from the settings, 90 days until changed); **Exclude stock-out days** leaves
  days with no stock and no sale out of the velocity's day count.
- **Metrics**: velocity (average units sold per day, net of returns, 4 decimals), σ (standard
  deviation of daily sales), days of cover (on hand ÷ velocity), last sale, last receipt,
  sell-through % (sold ÷ (opening + received)), turnover (COGS ÷ average inventory value), DIO
  (days inventory outstanding = average inventory value ÷ COGS × days). Every header carries an ⓘ
  explainer (popover on desktop, bottom sheet on phones) linking to the metric glossary.
- **Cover chip** (traffic light, word + number, colour only repeats it): green ≤ the Fast threshold
  (30 days), amber up to the Slow threshold (180), red above it or "No recent sales" (velocity 0);
  grey "Out of stock" (on hand 0) and "Back-order −n" (negative on hand).
- **Classes** Fast / Normal / Slow / Dead with organisation thresholds: **Dead** = no sale for 180
  days while stock is on hand; **Slow** = cover above 180 days; **Fast** = cover at most 30 days
  while selling; Normal = the rest. Filter chips show the count per class.
- **Badges**: "New: n days of history" when the item has less history at the location than the
  window (figures use the days it has); "n stock-out days excluded"; "Back-order".
- **Actions** on dead / slow rows (row menu and bulk bar): **Create write-down draft** — one draft
  stock adjustment per location with reason Write-down for the whole on-hand quantity (or typed
  quantities), never posted by this screen; **Create markdown scenario** — the seam to price
  scenarios (H-12): disabled with the reason in words until they exist.
- **Export** CSV / XLSX of the rows shown (same window, filters and class); the snapshot date is
  shown ("Stock snapshot as of …").
- **Mobile (≤ 640 px)**: cards with item, location, cover chip, class chip, velocity, on hand and last
  sale; filters in a sheet; a selection bar with an Actions sheet.
- **Settings**: the Analytics card of Inventory settings holds the ABC thresholds (H-09) and the
  movement thresholds, the default window and the stock-out default; changes need the manage
  permission and are audited; refusals in words beside the fields.

### H-10.1 Movement & cover table (desktop)

![Movement and cover](wireframes/h10-141-movement-cover.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Window | 30 / 90 / 180 / 365 days; the default from the settings |
| 2 | Stock-out days | Exclude days without stock and without sales from the velocity |
| 3 | Filters | Location and search by item code or name |
| 4 | Snapshot and export | "Stock snapshot as of" date; CSV / XLSX of the rows shown |
| 5 | Class filter | All / Fast / Normal / Slow / Dead chips with counts; only insufficient history |
| 6 | Headers | Sortable columns, ⓘ explainer on each metric |
| 7 | Cover chip | Traffic-light chip with the words or number of days |
| 8 | Badges | New (insufficient history), Back-order, stock-out days excluded |
| 9 | Class | Fast / Normal / Slow / Dead chip |
| 10 | Row menu | The actions of frame 142 |
| 11 | Explainer | Definition, thresholds and a link to the glossary |

### H-10.2 Bulk actions, row menu and write-down draft

![Bulk actions and write-down draft](wireframes/h10-142-actions-write-down.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Bulk bar | With a selection: Create write-down draft, Create markdown scenario, Clear selection |
| 2 | Markdown seam | Disabled until price scenarios exist, with the reason in words |
| 3 | Row menu | Open item, stock card and movements, write-down draft, markdown scenario, why this class |
| 4 | Dialog | One draft adjustment per location, reason Write-down, date and reference |
| 5 | Quantities | Whole quantity on hand or typed per line; estimated value at today's cost |
| 6 | Result | Links to the drafts — status Draft, not posted |
| 7 | Empty state | Names the rule and offers "Show all classes" |

### H-10.3 Mobile cards and analytics settings

![Mobile cards and settings](wireframes/h10-143-mobile-settings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Controls | Window and filters sheet |
| 2 | Classes | Class chips scroll horizontally |
| 3 | Cards | Item, location, cover chip, class chip, velocity, on hand, last sale, badges |
| 4 | Selection | Selection bar with an Actions sheet |
| 5 | Explainer | ⓘ opens a bottom sheet |
| 6 | Settings | Analytics card in Inventory settings |
| 7 | Thresholds | Dead days, Slow cover days, Fast cover days |
| 8 | Defaults | Default window and the stock-out default |
| 9 | Refusal | In words beside the field; nothing saved |
| 10 | Audit | Change audited; needs `inventory.analytics.manage` |

## FN-04 · Credit-terms interest handling (FN-04-T01)

Phase 2, deliverable FN-04 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
FN-04 card; gaps #10 and #23, beyond Xero). Low-fidelity frames for the payment-term editor with its
plain-language summary sentence, the bill detail "pay now or later" banner (EXTRA X9, F5 flow) with
"interest included" bill lines, the interest run preview, and the Credit terms & interest screen with
its four tabs and the account-mapping drawer. Same conventions as above (yellow numbered markers,
legend under each frame, Canadian sample data continuing earlier frames: Maple & Pine Supply Co.).
The design is original: Xero has no late-interest terms, interest run or discount analytics, so
nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the FN-04 pull request.

Rules fixed here (binding for FN-04-T02 … T18):

- **Late-interest terms** live on the payment term (B-01): rate (%), period (per month or per
  year), simple or compound, grace days, minimum charge. A term without a rate charges nothing.
- **Summary sentence**, built from up to three pieces joined by "; " — discount ("2 % off if paid
  within 10 days"), due date ("otherwise due in 30 days" / "Due in 30 days", one message per due-date
  type), interest ("1.5 % per month interest", ", compounded", " after 15 days' grace",
  ", minimum 5.00"). One ICU message per piece, numbers in the reader's locale; French is real text.
- **Interest calculation**: on the overdue balance day by day (a partial payment lowers it from its
  date), actual/365, from the due date once the grace period has passed (the D-07 rule), stopping
  at the payment date; never on a disputed invoice, for a customer opted out of reminders (D-07),
  or on an interest invoice; in the invoice's currency; a charge below the minimum is raised to it.
- **Interest run**: preview first (nothing is written), then one ordinary invoice per customer and
  currency, tax code "Exempt — financial service" by default (editable), posted Dr AR / Cr the mapped
  interest income account; the days charged are recorded so the next run starts where this one
  ended. The same run can append lines to the next statement instead (D-07 target).
- **Discounts**: E-07 is the only poster of early-payment discounts; FN-04 reports captured and
  missed discounts and the tie-out to the discount accounts in the GL.
- **Supplier interest**: recorded from a supplier statement line or auto-accrued per the supplier's
  terms as a bill posted Dr interest expense (or the penalty account when flagged not deductible) /
  Cr AP; a bill line flagged "interest included" is never counted again.
- **Account mapping**: discount received, discount allowed, interest income, interest expense,
  penalties; empty means the chart's default account; every change is audited.

### FN-04.1 Payment-term editor with summary sentence

![Payment term editor](wireframes/fn04-144-terms-editor-summary.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Late interest | New section of the B-01 term editor (FN-04-T02 fields) |
| 2 | Method | Simple / Compound segmented control |
| 3 | Grace and minimum | Grace days after the due date; minimum charge in the invoice currency |
| 4 | Error state | Field error under the section (rate range 0–100 % a year; a monthly rate is checked × 12) |
| 5 | Summary | Live sentence in English and French as the term is edited (FN-04-T03) |
| 6 | Examples | One sentence per due-date type and interest option |

### FN-04.2 Bill "pay now or later" banner and interest-included lines

![Bill pay now or later](wireframes/fn04-145-bill-pay-now-or-later.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Banner | On an approved, unpaid bill whose term has a discount and whose window is still open |
| 2 | Two choices | Pay by the discount date (amount and saving) or on the due date (full amount) |
| 3 | Cost of waiting | Effective annual cost of forgoing the discount from the Formula Registry (`finance.cost_of_forgoing_discount`, FN-04-T04/T05) |
| 4 | Actions | Pay now opens the payment with the discount; Schedule sets the payment date to the due date |
| 5 | States | Captured (posted once by E-07), missed (window closed), no banner |
| 6 | Interest line | A bill line flagged "Interest included" (FN-04-T09) |
| 7 | Penalty flag | Not-deductible penalty chip — posts to the penalty account and feeds the K-07 suggestion |

### FN-04.3 Interest run preview

![Interest run preview](wireframes/fn04-146-interest-run-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Run settings | Charge-up-to date, invoices or statement lines, tax code (default exempt), income account (mapped) |
| 2 | Drafts | Optional: create the invoices as drafts to review instead of posting them |
| 3 | Customer rows | One interest invoice per customer (and currency) with its total |
| 4 | Invoice rows | Days late, overdue balance (after partial payments), rate, period charged, interest; minimum noted |
| 5 | Skipped | Disputed invoice, opted-out customer, within grace — shown with the reason, never charged |
| 6 | What happens | Plain-language consequences; the periodic job does the same |
| 7 | Posting preview | Dr AR / Cr interest income, no tax line for the exempt code |
| 8 | Create | Recalculated on the server; creates the invoices in one transaction |

### FN-04.4 Credit terms & interest screen and account mapping

![Credit terms and interest](wireframes/fn04-147-credit-terms-interest.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | Discounts captured · Discounts missed · Interest charged · Interest received |
| 2 | Grouping | Period, then by supplier / customer / month |
| 3 | Tiles | Captured, missed (amount and count) and captured share |
| 4 | Table | Per contact counts and amounts, total row |
| 5 | GL tie-out | Captured total vs the discount account(s) in the GL, difference 0.00 |
| 6 | Empty state | A sentence and the period picker |
| 7 | Accounts drawer | The five mapped accounts (FN-04-T11); empty = the chart default |
| 8 | Validation | Account type checked per mapping; error names the expected type |
| 9 | Audit | Last change and link to the history (audit log) |

## K-10 · Adjusted trial balance (K-10-T01)

Phase 2, deliverable K-10 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, K-10
card; gap #57). Low-fidelity frames for the adjusted trial balance: the trial balance sorted by
code with opening / debits / credits / closing, the proposed-adjustment columns and the adjusted
balance, the AJE chips on the rows, the inline AJE drawer, and the adjustments list with Post
selected, the export menu and Send to working paper. Same conventions as above (yellow numbered
markers, legend under each frame); sample data continues the teardown books (Refined Interiors
Inc.: Petty Cash credited 417.22 and 576.95). The layout is Numo9's own.

**Sign-off: pending — review with project lead.** The SVG frames import into Figma as editable
layers; they are approved when the project lead signs off the K-10 pull request.

Rules fixed here (binding for K-10-T02 … T10):

- **Columns**: Opening · Debits · Credits · Closing (posted journals of the chosen book only,
  signed: debit positive), then Adj. Dr · Adj. Cr (draft adjustments), then Adjusted Dr ·
  Adjusted Cr. Adjusted = Closing + Adj. Dr − Adj. Cr on every row; the totals of each pair are
  equal when every adjustment balances.
- **Book**: Accounting or Tax (no side by side). An adjustment in Both books shows in both runs;
  Accounting only / Tax only in its own book. Tax only means journal type Tax adjustment, with the
  K-07 Schedule 1 category on P&L lines.
- **Adjustments** are numbered AJE-1, AJE-2 … per organisation (never reused), have a date, a
  description, a journal type (Adjusting, Reclass, Tax adjustment) and a state: Draft, Awaiting
  approval (its journal was sent for approval), Posted (journal number shown), Discarded.
  Drafts never touch the ledger.
- **Post selected** posts each selected balanced draft as a manual journal through C-02/C-04: lock
  dates and closed periods are checked, a journal at or above the approval threshold is sent for
  approval instead of posted, and it becomes Posted when the approver approves it.
- **Export** PDF / XLSX / CSV is the screen (same rows and totals). **Send to working paper**
  hands the run to the L-03 working-paper templates; until L-03 registers its target the button
  is disabled with a "coming soon" note.

### K-10.1 Adjusted trial balance grid

![Adjusted trial balance](wireframes/k10-260-adjusted-tb-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Book switch | Accounting (default) or Tax; remembered like other reports |
| 2 | AJE chips | One chip per adjustment touching the row; click opens that adjustment in the drawer |
| 3 | Adjustment columns | Draft adjustments only, highlighted band; Adj. Dr / Adj. Cr per account |
| 4 | Row action | "+" on hover/focus of any row opens the AJE drawer with the row's account prefilled |
| 5 | Totals | Every pair totals equal; Closing nets to 0.00 |
| 6 | Check strip | Adjusted = TB + adjustments; red with the difference when an adjustment is unbalanced |
| 7 | Export / working paper | Export menu (PDF, XLSX, CSV) and Send to working paper (L-03 hook) |

### K-10.2 AJE drawer

![AJE drawer](wireframes/k10-261-aje-drawer.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Title | Next number shown on a new adjustment; existing ones show their number and state |
| 2 | Journal type | Adjusting, Reclass, Tax adjustment |
| 3 | Book | Both books, Accounting only, Tax only (Tax only sets the type to Tax adjustment) |
| 4 | Lines | Account picker (active leaf accounts), debit or credit, line note; the row's account prefilled |
| 5 | Balance | Live: debits = credits per book |
| 6 | Error state | The ledger's messages (unbalanced, archived account, book rules); saved as draft, never posted |
| 7 | Actions | Discard (state Discarded, number kept), Save draft, Save & next (blank drawer) |

### K-10.3 Adjustments list, Post selected, export and working paper

![Adjustments, post, export](wireframes/k10-262-adjustments-post-export.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Selection | Checkbox per draft; posted and discarded rows can't be selected |
| 2 | Awaiting approval | Its journal number and state; stays in the Adjustments columns until approved |
| 3 | Problem | An unbalanced or invalid draft says why and can't be posted |
| 4 | Bulk actions | Post selected (count), Discard selected |
| 5 | Confirmation | What happens to each: posted with its journal number, or sent for approval |
| 6 | Export | PDF (Letter working paper), XLSX (totals as formulas), CSV — same as the screen |
| 7 | Send to working paper | L-03 template picker; disabled until the L-03 target is registered |

## K-06 · Management pack & adviser templates (K-06-T01)

Phase 2, deliverable K-06 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, K-06
card). Low-fidelity frames for the management pack builder, the engagement template editor and the
pack runs with the draft watermark and publishing. Same conventions as above (yellow numbered
markers, legend under each frame; teardown sample organisation Refined Interiors Inc., practice
North Star CPA). The layout and the sample wording are Numo9's own.

**Sign-off: pending — review with project lead.** The SVG frames import into Figma as editable
layers; they are approved when the project lead signs off the K-06 pull request.

Rules fixed here (binding for K-06-T02 … T12):

- **Sections come from a registry.** A pack definition is an ordered list of sections, each a key
  of the section registry with its options. K-06 registers report sections (any engine report:
  P&L, balance sheet, cash flow, aged receivables / payables, budget vs actual, book
  reconciliation…), KPIs, commentary and the engagement report; other apps register theirs
  (H-13 inventory, FN-05 financing) without changing K-06. Cover, contents and branding are pack
  options, always first.
- **Generation** runs in the background (job tray), reads every section from one ledger version
  (the run records its snapshot time) and renders one Letter PDF, 1 in margins. The organisation's
  legal name is required (gap #55): a run without it fails with the reason.
- **Draft / Published.** A run is a draft until published: every page carries "Draft — not for
  distribution". Publishing re-renders the run's stored section content (never the ledger) without
  the watermark and freezes the file: later postings never change it.
- **Engagement templates** (Notice to Reader legacy, Compilation under CSRS 4200, Review) start
  from Numo9's own wording, marked pending client review; a practice copies one, edits it with
  placeholder chips (legal name, period start / end, practice name, signing accountant, report
  date — never raw syntax) and publishes versions; a published version never changes. An unknown
  placeholder blocks publishing. French wording comes in Phase 6.

### K-06.1 Pack builder

![Pack builder](wireframes/k06-263-pack-builder.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Section palette | From the section registry; sections outside the package are greyed with the product they need; app-registered sections listed with the rest |
| 2 | Pack contents | Ordered sections; cover / contents / branding fixed first |
| 3 | Reorder | Drag handle, ↑ / ↓ buttons and Alt+↑ / Alt+↓ (announced to screen readers); ✕ removes |
| 4 | Section options | The selected section's options (commentary title and text, report, template) |
| 5 | Preview | One schematic page thumbnail per section in pack order; the selected one outlined |
| 6 | Actions | Save definition; Generate pack (period and book, background job) |

### K-06.2 Engagement template editor

![Template editor](wireframes/k06-264-template-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status | Level (Numo9 / practice), version and state; the Numo9 wording's "pending client review" label |
| 2 | Placeholders | Chips with this organisation's current value; click or drag inserts one |
| 3 | Text | Paragraphs with chips in the text; no raw placeholder syntax shown |
| 4 | Unknown placeholder | Named with its line; publishing blocked until fixed |
| 5 | Versions | Draft, published, the Numo9 wording it is based on; a published version can't change |
| 6 | Language | English (Canada) now; French wording in Phase 6 |
| 7 | Actions | Preview (rendered for this organisation) and Publish |

### K-06.3 Runs, draft watermark and publish

![Pack runs and publish](wireframes/k06-265-pack-runs-publish.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Runs | Generated, period, book, ledger snapshot time, status, pages, Download / Publish |
| 2 | In progress | Job progress (sections done / total) from the job tray |
| 3 | Failed | The reason (legal name missing) and where to fix it |
| 4 | Draft PDF | "Draft — not for distribution" on every page; Letter, 1 in margins |
| 5 | Publish | Re-rendered from the stored snapshot without the watermark, then frozen |
| 6 | Generate | Period and book; under 10 s for the standard sections |

## M-03 · Leave management (M-03-T01)

Phase 3, deliverable M-03 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-03 card; gap 31 —
"vacation", never "annual leave"). Low-fidelity frames 320–323 for the leave calendar, the request
modal, the Leave tab of the employee profile and the approval inbox. Same conventions as above
(yellow numbered markers, legend under each frame, Canadian sample data: Maple & Pine Supply Co.,
an Ontario employer, December 2026). The design is original: Xero has no Canadian leave module
(teardown §5.6 — its "annual leave" labels are UK/AU), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for M-03-T02 … T17):

- **Leave types**: vacation, sick, personal, bereavement, family responsibility, unpaid, statutory —
  each with an icon **and** its name; a pending request has a dashed border and the word
  "pending"; weekends and statutory holidays are shaded and named.
- **Entitlements are data** (`ProvincialLeaveRule`, M-03-T02): per province and years of service,
  e.g. Ontario 2 weeks / 4 % under 5 years, 3 weeks / 6 % from 5 years — the client confirms the
  rules; the Leave tab shows the next step ("6 % and 3 weeks from Mar 12, 2027").
- **Working days** of a request exclude weekends and the employee's province statutory holidays
  (an observed holiday counts on its observed day); part days (afternoon / morning / hours);
  a request across the year end is split per year.
- **Balance preview** before submitting: available now, this request, after. Over the balance:
  amber "Check" when the policy allows a negative balance (down to its limit), red "Fix before
  continuing" when it doesn't.
- **Balance = sum of ledger entries** (accrual, taken, adjustment, carry-over, payout); entries are
  append-only — a correction is an adjustment with a required reason, in the audit log.
- **Approval**: the manager (M-02), HR when there is no manager; nobody approves their own leave;
  overlapping absences in a team are flagged, never blocked; bulk approve / reject (reject needs a
  reason, sent to each employee in their language); approval posts the "taken" entry once and puts
  the leave on the calendar.

### M-03.1 Leave calendar — month and team views

![Leave calendar](wireframes/m03-320-leave-calendar.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Request leave | Opens the request modal (M-03.2); `N` from the calendar |
| 2 | Month / Team | Month grid or one row per employee for the week (`T`) |
| 3 | Filters | Department (M-02) and the province whose statutory holidays shade the grid |
| 4 | Statutory holiday | Shaded, named; never counted in a request |
| 5 | Pending request | Dashed border and the word "pending" (not colour alone) |
| 6 | Legend | Icon + name per leave type; pending; weekend / statutory holiday |
| 7 | Keyboard | Arrows move the focused day, Enter opens it, `?` lists shortcuts |
| 8 | Overlaps | Team overlap warning — flagged, not blocked |

### M-03.2 Leave request modal with live balance preview

![Leave request modal](wireframes/m03-321-leave-request-modal.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Type | The policies the employee has (M-03-T03) |
| 2 | Dates | First and last day |
| 3 | Part day | Full days, afternoon of the first day, morning of the last day, or hours |
| 4 | Working days | Calendar days − weekends − the province's statutory holidays, with the arithmetic; year-end split |
| 5 | Balance preview | Available now, this request, after — live as the dates change |
| 6 | Check (amber) | Over the balance but the policy allows a negative balance down to its limit |
| 7 | Fix (red) | Over the balance and the policy allows none: submit disabled, the way out named |
| 8 | Approver | Who will approve (manager, HR fallback) |

### M-03.3 Employee profile — Leave balances tab

![Leave balances tab](wireframes/m03-322-leave-balances-tab.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Leave tab | Tab of the employee profile (M-01) |
| 2 | Balance cards | Per policy: balance, accrual method and rule, the next change by years of service |
| 3 | Ledger | Every entry with source (pay run, request, carry-over job, person); balance = running sum |
| 4 | Adjust balance | Opens the adjustment drawer (HR / payroll only) |
| 5 | Append-only | Entries are never edited; rehire resets service unless the policy keeps it |
| 6 | Adjustment | Days (or hours), effective date, required reason — written to the audit log |

### M-03.4 Leave approval inbox

![Leave approval inbox](wireframes/m03-323-leave-approval-inbox.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | Waiting for me, all pending (HR), decided |
| 2 | Bulk bar | Approve the selection in one action (10 in the acceptance test) or Reject… |
| 3 | Flags | Overlaps, negative balance within policy, holidays not counted |
| 4 | No self-approval | The approver's own requests never appear (they go to HR) |
| 5 | Reject dialog | Reason required, sent to each employee in their language |
| 6 | Keyboard | Space selects, `A` approves, `R` rejects, Shift+↓ extends |

## H-13 · Management-accounting KPIs & dashboard (H-13-T02)

Phase 2, deliverable H-13 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
H-13 card; beyond Xero, EXTRA X6). Low-fidelity frames for the **Management KPIs** screen (a grid of
KPI tiles grouped Profitability / Efficiency / Risk), the tile states, the detail drawer with the
explainer (formula, version, inputs, period) and the threshold editor, the cost-account mapping,
the 375 px layout, the K-05 dashboard widget and the K-06 management-pack section. Same conventions
as above (yellow numbered markers, legend under each frame, Canadian sample data continuing the
H-03 … H-10 frames: Maple & Pine Supply Co.). Frames are numbered 360–363 (range assigned to H-13).
The screen lives under Reports (`/reports/kpis`) and is built from `@numo9/ui`. The design is
original: Xero has no management-accounting KPI dashboard, so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The KPI formulas are in the KPI glossary
(`docs/analytics/kpis.md`, H-13-T14) and the client's own KPIs, when received, in
`docs/analytics/client-kpis.md`.

Rules fixed here (binding for H-13-T03 … T14):

- **Groups and sections**: the screen shows one KPI group at a time (Inventory now; FN-05 adds
  Finance), its tiles in sections (Profitability, Efficiency, Risk; FN-05 may add others), three
  tiles a row on desktop, one column at 375 px.
- **Period**: presets This month, Last month, This quarter (default), Last quarter, Year to date
  (fiscal), Last 12 months, or custom dates. **Compare**: previous period of the same length
  (default), same period last year, none.
- **Tile**: KPI name with ⓘ, value in its unit (%, ×, days, units), the change against the
  compare period in the KPI's unit (percentage points for %), a sparkline of the last 6 periods of
  the same length (its numbers are in the drawer's table), the **threshold chip in words**
  (On target / Watch / Alert — colour only repeats the words; no chip without a threshold) and the
  **"Default formula"** badge while the Numo9 default applies.
- **n/a** never shows 0 or ∞: the tile says why — an input is 0 ("Can't be calculated: revenue
  is 0."), the fixed-cost accounts aren't mapped (with "Map cost accounts" for people with the
  manage permission), no data in the period. A compare period that is n/a keeps the value and
  replaces the change by the reason.
- **Drawer** (tile click or Enter): formula with its key, version and source note, the period and
  compare values, a 12-period trend chart with its table alternative, the **inputs table** (symbol,
  data source with a link to its report, value this period and in the compare period), the
  threshold editor and an XLSX export of the detail.
- **Thresholds** per organisation and KPI: a target and an alert level; for higher-is-better KPIs
  On target at or above the target, Alert at or below the alert level (alert below target), Watch
  between; mirrored for lower-is-better KPIs. Saved with `reports.kpis.manage`, audited.
- **Cost accounts**: fixed costs and variable costs (besides cost of sales) are chosen as accounts
  or account groups (a parent account includes its sub-accounts; an account sub-type such as
  Amortization); an account is fixed or variable, not both; audited.
- **Export**: PDF (Letter) and XLSX of the tiles shown with formula, inputs and status.
- **Gate**: without the group's product the screen shows the locked panel naming the product and
  the packages that include it (402 behind it); the widget shows the gate, never an error.
- **K-05 widget** "Management KPIs": up to four KPIs of a group, month or year to date, value and
  threshold chip, link to the screen. **K-06 section** "Management KPIs": one row per KPI — value,
  compare, change, status words, formula (default / client).

### H-13.1 KPI grid (desktop)

![KPI grid](wireframes/h13-360-kpi-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Period | Presets or custom dates; YTD from the organisation's fiscal year |
| 2 | Compare | Previous period, same period last year, none |
| 3 | Cost accounts | Opens the cost-account mapping (frame 362) |
| 4 | Export | PDF / XLSX of the tiles shown |
| 5 | Threshold chip | Words first; colour repeats them |
| 6 | Sections | Profitability / Efficiency / Risk |
| 7 | Default badge | Until a client formula is approved |
| 8 | n/a | The reason and the action that fixes it |
| 9 | Sparkline | Last 6 periods; values in the drawer's table |
| 10 | Reading help | How to read a tile |

### H-13.2 Tile states

![Tile states](wireframes/h13-361-tile-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1–3 | Threshold | On target / Watch / Alert |
| 4 | No threshold | No chip |
| 5 | Division by zero | n/a naming the input that is 0 |
| 6 | Mapping missing | n/a with "Map cost accounts" |
| 7 | No data | n/a for the period |
| 8 | Compare n/a | Value kept, change replaced by the reason |
| 9 | Loading | Skeleton |
| 10 | Gated | Locked panel with the product and packages |

### H-13.3 Detail drawer, threshold editor and cost-account mapping

![Detail drawer, thresholds and mapping](wireframes/h13-362-detail-thresholds-mapping.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Formula version | Key, version, Default / client source note |
| 2 | Trend | 12 periods with target line; table alternative |
| 3 | Formula | Expression and plain-language description |
| 4 | Inputs | Symbol, data source (link to its report), period and compare values |
| 5 | Threshold | Target and alert; direction sentence; audited |
| 6 | Refusal | In words beside the field; nothing saved |
| 7 | Export | Detail XLSX; link to the Formula Registry |
| 8 | Fixed costs | Accounts or account groups; parent includes children |
| 9 | Save | Audited; `reports.kpis.manage` |

### H-13.4 Mobile, dashboard widget and management-pack section

![Mobile, widget and pack](wireframes/h13-363-mobile-widget-pack.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Controls | Period and compare in one control |
| 2 | Tiles | One column, chips keep their words |
| 3 | Bottom sheet | Formula, inputs, trend table, threshold |
| 4 | K-05 widget | Up to 4 KPIs with status, link to the screen |
| 5 | Widget settings | Group, period, KPIs |
| 6 | Gated widget | The gate, never an error |
| 7 | K-06 section | One row per KPI: value, compare, change, status, formula |

## FN-05 · Loan & interest reports + finance KPIs (FN-05-T01)

Phase 2, deliverable FN-05 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
FN-05 card; beyond Xero, EXTRA X14, supports K-02 presentation). Low-fidelity frames for the **loan
continuity** report with its drill-down to schedule lines and journals, the **interest by loan and
period** report (accrued vs paid), the **side-by-side book view** (Accounting · Adjustments · Tax)
with the tax-adjustment suggestions and the balance-sheet current-portion presentation, and the
**Finance** group of the Management KPIs screen with its dashboard widget and the management-pack
"Financing" section. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data: Maple & Pine Supply Co.). Frames are numbered 400–403 (range assigned to
FN-05). The reports run in the shared K-01 runner (`/reports/<slug>`); the KPI tiles reuse the H-13
components. The design is original: Xero has no loan continuity, two-book interest report or finance
KPIs, so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. Client finance KPIs are not yet received
(`docs/analytics/client-kpis.md`, Finance section): the tiles show the Numo9 defaults.

Rules fixed here (binding for FN-05-T02 … T17):

- **Runner**: every finance report is a K-01 report (category Finance) with the book switch
  Accounting · Tax · Side by side; side by side gives each value column as Accounting ·
  Adjustments · Tax (adjustments = tax − accounting, from K-07 tax-adjustment journals only).
- **Loan continuity** (per loan, period): opening, additions (disbursements, draws), principal
  repaid, interest charged, interest paid, closing, current portion, long-term portion; borrowed and
  lent loans in separate sections. Closing = the loan account's balance in the book on the report
  date (GL tie-out strip under the table, with the schedule balance after posted payments).
- **Current portion** = Σ principal of the active schedule version's unposted lines due within 12
  months after the report date, capped at the closing balance; a line of credit and a loan on a
  current account (shareholder loans) are current in full; a loan starting after the report date is
  left out; a foreign-currency loan's schedule is converted at the report-date rate (R-02).
- **Interest** (accrued vs paid, by loan or by month): accrued = the P&L charge in the book
  (payments' interest + accruals − reversals, FN-04 supplier interest, late interest charged);
  paid = interest of the payments posted in the period; anything else on an interest account is a
  visible "Other entries" row, so the totals always equal the GL interest accounts per book.
- **Drill-down**: a loan figure opens the schedule lines (with status and journal) and the journal
  lines of the loan account behind it; totals equal the figure.
- **Tax adjustments**: not-deductible penalty interest (FN-04 flag) is offered as a **draft**
  tax-adjustment journal (tax book only, category Fines and penalties, Schedule 1 line 128) per
  period; never created twice for the same period; a person posts it (K-07).
- **Balance sheet**: the current portion of long-term debt is reclassified under current
  liabilities for display only ("Current portion of long-term debt — <loan>") with a note; nothing
  posts and the trial balance is unchanged.
- **Finance KPIs** (Formula Registry `kpi.finance.*`, "Default formula" badge until client formulas
  are approved): Leverage — debt-to-equity, current portion ratio, average cost of debt; Debt
  service — debt-service coverage, interest coverage; Credit terms — discounts captured, cost of
  forgone discounts. Tiles, thresholds, n/a reasons, drawer and exports are H-13's.

### FN-05.1 Loan continuity with drill-down

![Loan continuity](wireframes/fn05-400-loan-continuity.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Runner | Period, book, grouping, export (PDF / XLSX with display and legal name) |
| 2 | Book switch | Accounting · Tax · Side by side (K-07-T15), remembered per person |
| 3 | Current / long-term | Split from the active schedule (12 months after the report date) |
| 4 | Drill | Blue figures open the drill drawer |
| 5 | GL tie-out | Closing vs loan accounts in the GL and vs the schedule after posted payments |
| 6 | Drill drawer | Schedule lines with status and journal, then the loan account's journal lines; total = figure |
| 7 | Empty state | A sentence and a link to the loans list |

### FN-05.2 Interest by loan and period

![Interest by loan](wireframes/fn05-401-interest-by-loan.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Grouping | By loan (default) or by month under each loan |
| 2 | Accrued vs paid | P&L charge vs interest of posted payments; the difference is interest still owed |
| 3 | Other sources | Supplier interest (FN-04) and "Other entries" keep the total equal to the GL |
| 4 | GL tie-out | Interest expense and income accounts in the book; difference 0.00 |
| 5 | Help | How each column is built |

### FN-05.3 Side by side, tax adjustment suggestions and balance-sheet presentation

![Side by side](wireframes/fn05-402-side-by-side-books.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Side by side | Accounting · Adjustments · Tax per column |
| 2 | Adjustments row | Tax-only lines on interest accounts (K-07 journals) |
| 3 | Suggestions | Not-deductible penalty interest of the period (FN-04 flag) |
| 4 | Create draft | One draft tax-adjustment journal per period; a second click opens the existing draft |
| 5 | Balance sheet | Current portion reclassified for display only; note; trial balance unchanged |

### FN-05.4 Finance KPI tiles, widget and pack section

![Finance KPI tiles](wireframes/fn05-403-finance-kpi-tiles.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Group | Inventory · Finance (H-13 group switch) |
| 2 | Leverage | Debt-to-equity, current portion ratio, average cost of debt |
| 3 | Debt service | Debt-service coverage, interest coverage; n/a with the reason |
| 4 | Credit terms | Discounts captured, cost of forgone discounts |
| 5 | Widget | K-05 "Management KPIs" with group Finance |
| 6 | Pack section | K-06 "Financing" section and the KPI group sections in the builder |
| 7 | Gate | Locked panel naming the Finance product (402 behind it) |
| 8 | Formulas | Numo9 defaults until the client's finance KPIs are received |

## H-12 · COGS-to-profit & price optimisation (H-12-T01)

Phase 2, deliverable H-12 [v2.1] (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`,
H-12 card; beyond Xero, EXTRA X5). Low-fidelity frames for the **Margins & pricing** screen (pivot
with drill and the contribution waterfall), the **price scenario editor**, the **compare view** and
the **apply step**. Same conventions as above (yellow numbered markers, legend under each frame,
Canadian sample data continuing H-09 / H-10: Maple & Pine Supply Co., CH-100 Oak dining chair,
TB-200 Oak table, LMP-30 Brass floor lamp, SET-5 Oak dining set). The screens live under Inventory
(`/inventory/analytics/margins` and `/inventory/pricing/scenarios`) and are built from `@numo9/ui`.
The design is original: Xero has no contribution-margin view or price modelling, so nothing could be
copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the H-12 pull request.

Rules fixed here (binding for H-12-T02 … T16):

- **Margins**: for a period (the H-09 presets or custom dates) and a grouping (SKU, category,
  location, customer): units, revenue, COGS, gross profit, GM %, variable costs beyond COGS,
  contribution margin (CM = revenue − COGS − other variable costs), CM % and CM per unit, from the
  `SalesItemFact` snapshot. Fixed costs are excluded (Management KPIs, H-13). Services and untracked
  goods have COGS **n/a**. Sticky totals bar; drill category → SKU → sales lines.
- **Variable cost rules**: per item, category or organisation; a fixed amount per unit, a % of
  revenue or a % of cost (COGS); kinds freight-out, commissions, payment processing, packaging,
  other; effective dates. For each kind the most specific rule wins (item › category › organisation).
- **Formulas**: CM, CM ratio and GM % come from the Formula Registry keys
  `inventory.contribution_margin`, `inventory.cm_ratio`, `inventory.gross_margin_pct` ("Numo9 default
  — replace with client formula" until the client's are loaded); the version used is shown.
- **Waterfall** revenue → COGS → gross profit → each variable cost kind → CM, costs labelled "−"
  (colour only repeats it), always with a table alternative holding the same figures.
- **Scenarios**: items picked or a category; change per line + / − %, + / − $, target margin %
  (gross margin on the current landed unit cost) or target price; elasticity (% volume change per
  1 % price change, default 0); rounding none / .99 / .95 / .05 / whole dollar; projected price,
  units (floored at 0, flagged), revenue, variable costs, CM vs the baseline period; items without
  baseline sales take manual expected units. Every projection is labelled **Estimate** with the
  disclaimer; scenarios never change live prices until applied.
- **Guard rails** per line (warnings, never blocking): below landed cost, below the minimum margin
  setting, units floored at 0, archived item, no baseline sales without expected units.
- **Compare** up to 3 scenarios with the baseline; a fourth is refused with the reason.
- **Apply**: explicit price list (in the scenario's currency) and effective date, preview old → new;
  new effective-dated price-list prices from that date, the previous price ends the day before (a
  price already starting on or after the date is left alone and reported); needs
  `inventory.pricing.apply`; audited; over 200 lines it runs as a background job with a result per
  row.

### H-12.1 Margins pivot with drill

![Margins pivot](wireframes/h12-340-margins-pivot.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Period | Presets and custom dates; the facts' "as of" stamp |
| 2 | Group by and filters | SKU / category / location / customer; category, location, customer filters |
| 3 | Actions | Variable cost rules; New scenario from the selection |
| 4 | Drill | ▾ / ▸ rows; Enter, → and ← on the keyboard |
| 5 | Columns | Units, revenue, COGS, GP, GM %, variable costs, CM, CM %, CM per unit |
| 6 | Totals | Sticky totals bar |
| 7 | Definitions | CM definition and the formula versions used |
| 8 | Drill rules | Category → SKU → sales lines; empty state |

### H-12.2 Contribution waterfall with table alternative

![Waterfall](wireframes/h12-341-waterfall.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Switch | Chart / table |
| 2 | Waterfall | Revenue → COGS → GP → each variable cost kind → CM; costs labelled "−" |
| 3 | Table | Same figures with % of revenue |
| 4 | Drill | A bar or row filters the pivot; rule precedence item › category › organisation |

### H-12.3 Price scenario editor

![Scenario editor](wireframes/h12-342-scenario-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Draft status, Estimate label, baseline period and price list |
| 2 | Change | Per line or for the selection: + / − %, + / − $, target margin %, target price |
| 3 | Elasticity and rounding | Default 0; none / .99 / .95 / .05 / whole dollar |
| 4 | Explainer | What elasticity means, units never below 0 |
| 5 | Lines | Baseline → projected side by side, signed deltas in words and colour |
| 6 | Guard rails | Warnings per line |
| 7 | Totals | Sticky totals bar |
| 8 | Disclaimer | Projections are estimates; nothing changes until applied |

### H-12.4 Compare scenarios

![Compare](wireframes/h12-343-compare.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Chosen | At most 3 scenarios |
| 2 | Columns | Baseline and each scenario |
| 3 | Δ CM | Signed, best one named in words; warnings counted |
| 4 | Actions | Open or Apply one scenario |

### H-12.5 Apply step

![Apply step](wireframes/h12-344-apply.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Choice | Price list and effective date, both explicit |
| 2 | History | Old prices end the day before; nothing overwritten |
| 3 | Preview | Old → new per line |
| 4 | Warnings | Guard rails repeated |
| 5 | Apply | Needs `inventory.pricing.apply` |
| 6 | Result | Audit link; job with per-row results for large scenarios |

## M-01 · Employee & contractor master (M-01-T01)

Phase 3, deliverable M-01 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-01 card; gaps
#31, #37, #40, #52 — Xero has no Canadian employee record, so the design is original). Low-fidelity
frames for the employee list, the employee profile with its tabs, the add-employee wizard and the
states of the MaskedField component (SIN and bank numbers). Same conventions as above (yellow
numbered markers, legend under each frame, Canadian sample data continuing earlier frames: Maple &
Pine Supply Co.). Sample SINs are the CRA test number `046 454 286` and masks of it; `046 454 287`
is the plan's example of a number that fails the check digit.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the M-01 pull request.

States covered: list empty / loading / gated / filtered; profile draft / active / on leave /
terminated, masked / revealed, inline validation; wizard partial save and resume; MaskedField
masked / re-authentication needed / revealed (countdown) / no permission / empty / error.

Rules fixed here (binding for M-01-T02 … T19):

- **One worker record** for employees and contractors (`type`); the list opens on Employees with a
  Contractors tab. Status lifecycle Draft → Active ⇄ On leave → Terminated; a rehire opens a new
  employment period and keeps the history.
- **SIN** is masked everywhere as `*** *** 286` (last three digits, cached so lists never decrypt);
  bank account numbers as `•••• 4521`. Revealing needs the permission (`payroll.sin.view` /
  `payroll.bank.view`) **and** a password or authenticator confirmation in the last 5 minutes; the
  value re-masks after 60 s; copying is disabled while masked; every reveal writes an audit entry
  (user, time, IP — never the value). Changes show "SIN changed", never old or new values.
- **SIN validation** inline: 9 digits, CRA check digit (Luhn), a temporary SIN (starting with 9)
  needs its expiry date, unique among the organisation's active workers (the message names the
  other worker).
- **Province of employment** is required and effective-dated (history panel on the profile).
- **Exports never contain SIN or bank numbers**; search never matches SIN digits.
- **Wizard**: essentials (≤ 8 required fields) → TD1 placeholder (claim code 1 until N-03) → bank
  (optional; skipped → pay method Cheque) → invite to self-service. After step 1 the worker is saved
  as Draft and can be resumed.

### M-01.1 Employee list

![Employee list](wireframes/m01-300-employee-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Actions | Import (M-01-T15), Export (visible columns, CSV / XLSX), New (`N`) opens the wizard |
| 2 | Saved views | Named filter + column sets per user; "Save current view" |
| 3 | Search and filters | Name or employee no. (`/`); chips for status, province, type, department, pay method |
| 4 | Column chooser | Show / hide / reorder columns; SIN column shows the mask only |
| 5 | Status chips | Icon + word (never colour alone): Draft, Active, On leave, Terminated |
| 6 | Export rule | SIN and bank numbers are never exported |
| 7 | Empty / gated | Teaching empty state with Add and Import; without the product, the packages panel (U-03) |

### M-01.2 Employee profile with tabs

![Employee profile](wireframes/m01-301-employee-profile.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Name, employee no., type, province, department, hire date, status chip |
| 2 | Actions | Status menu (allowed transitions only), Discard, Save (`Ctrl+S`) |
| 3 | Tabs | Overview · Job & pay · Tax · Benefits · Bank · Leave · Documents · Pay history · Audit on `Alt+1..9` |
| 4 | SIN | MaskedField (frame M-01.4) |
| 5 | Address | Province and Postal code (never State / ZIP); postal code upper-cased |
| 6 | Linked contact | The B-01 contact used for T4A and reimbursements |
| 7 | Province history | Effective-dated province of employment; "change from a date" closes the open row |
| 8 | Stub tabs | Job & pay (N-02) and Tax (N-03) say where the data will come from |
| 9 | Unsaved guard | Leaving a tab or the page with changes asks Stay / Discard |

### M-01.3 Add-employee wizard

![Add-employee wizard](wireframes/m01-302-add-employee-wizard.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Stepper | Four steps; current step announced politely |
| 2 | SIN check digit | Auto-format `123 456 789`; error names the cause and the fix |
| 3 | Temporary SIN | Starts with 9 → expiry date required |
| 4 | Duplicate SIN | Refused when an active worker of the organisation has it (another employer may) |
| 5 | TD1 | Placeholder (basic personal amount) until N-03; optional upload |
| 6 | Bank | Optional; skipped → Cheque |
| 7 | Invite | Self-service invitation with the Employee role |
| 8 | Partial save | Draft after step 1; Resume from the list |

### M-01.4 MaskedField states and re-authentication

![MaskedField states](wireframes/m01-303-masked-field-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Masked | Default; screen readers hear "masked"; copy disabled |
| 2 | Re-authentication | No confirmation in the last 5 minutes → dialog first |
| 3 | Revealed | Countdown bar; re-masks after 60 s or Hide |
| 4 | No permission | No Reveal control |
| 5 | Empty | "No SIN on file" with Add |
| 6 | Error | Inline validation message |
| 7 | Bank | Same component, bank permission |
| 8 | Dialog | Password or authenticator code; stays confirmed for 5 minutes |
| 9 | Audit | Reveal entry with user, time and IP; changes masked |

## M-02 · Departments, positions & org chart (M-02-T01)

Phase 3, deliverable M-02 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-02 card; gap 46
— departments become a tracking dimension on payroll lines). Low-fidelity frames for the department
tree editor with positions, the org chart with its list alternative, and the assignment panel on
the employee profile. Same conventions as above (yellow numbered markers, legend under each frame,
sample data continuing M-01: Maple & Pine Supply Co.). Xero has no HR structure, so the design is
original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for M-02-T02 … T13):

- **Departments** form a tree (parent, code unique in the organisation, name). A department can't
  move under itself or one of its sub-departments (loop refused with the plan's message); archiving
  is blocked while positions have people assigned (reassign first); moves have an Undo toast.
- **Cost centre**: every department carries a tracking option (default: its code); payroll journal
  lines carry the tracking category `department` with that option, from the worker's primary
  position on the pay date.
- **Positions** belong to a department: title, FTE, pay grade minimum and maximum (min ≤ max).
- **Assignments** are effective-dated: worker, position, manager, primary flag; one primary
  assignment per worker per day; secondary (matrix) assignments are allowed and drawn dashed. A
  manager can't report, directly or not, to the employee (loop refused).
- **Org chart** as of a date, from the primary assignments' managers; people without a manager are
  roots; a node with more than 50 direct reports starts collapsed; search highlights and scrolls;
  zoom and pan with mouse and keys; the **List** view is the accessible alternative (a nested list
  reachable by keyboard).

### M-02.1 Department tree editor and positions

![Department tree editor](wireframes/m02-304-department-tree-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Actions | Org chart link; + Department |
| 2 | Tree | Code, name, people and positions per department; expand / collapse; filter and Show archived |
| 3 | Drag and drop | Drag a row onto its new parent (drop line shows where) |
| 4 | Loop refused | Moving a department under its own sub-department is refused with the reason |
| 5 | Keyboard | Ctrl+X / Ctrl+V or "Move to…"; handles work with Space and arrows |
| 6 | Detail | Code, name, parent, cost centre (tracking option for payroll lines) |
| 7 | Positions | Title, FTE, pay grade range, people; + Add position |
| 8 | Archive | Blocked while people are assigned |
| 9 | Undo | Toast after a move or an archive |

### M-02.2 Org chart

![Org chart](wireframes/m02-305-org-chart.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Search and date | Find a person or position (highlight + scroll); the chart as of a date |
| 2 | Chart / List | Toggle; List is the accessible alternative |
| 3 | Zoom | − / + / Fit; wheel and drag pan |
| 4 | Highlight | The found card; Enter or click opens the profile |
| 5 | Collapse | More than 50 direct reports start collapsed with a count |
| 6 | Matrix | Secondary manager as a dashed line |
| 7 | Hints | Mouse and keyboard help |
| 8 | List view | Nested list by manager, keyboard reachable |

### M-02.3 Assignment panel on the profile

![Assignment panel](wireframes/m02-306-assignment-panel.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Panel | On the profile's Job & pay tab |
| 2 | Current | Primary position, department, manager, FTE, since; secondary assignments |
| 3 | Change | Position, manager, effective date, primary; manager loop refused |
| 4 | History | Every assignment with its dates and kind |
| 5 | Rules | One primary per day; payroll lines use the primary position's department |

## G-08 · Corporate tax computation (G-08-T01)

Phase 2, deliverable G-08 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, G-08
card). Low-fidelity frames for the corporate tax computation of a tax year: the computation
waterfall, the inputs and tax profile, the "what changed" diff between versions and the confirm
dialog with the provision journal preview. Same conventions as above (yellow numbered markers,
legend under each frame, Canadian sample data: Maple & Pine Supply Co., `ca_v1` accounts 7000
Income taxes – current and 2150 Income taxes payable). Like the K-07 and I-03 tax-book frames,
every frame computed from the tax book carries the **TAX BOOK** badge and the purple accent
(`#7A2E8E` border, `#F3E8F7` panels). The screen lives under Tax (`/tax/corporate/<tax year>`) and
is built from `@numo9/ui` only (G-08-T15 … T17). The design is original; no third-party tax
software screen was copied. Frame numbers 280–283.

Worked figures used on the frames (the T2 fixture of G-08-T18, CCPC in Ontario, tax year 2026):
accounting net income **180,000.00**; Schedule 1 additions amortization 12,000.00 and meals and
entertainment 1,500.00, deduction CCA 15,000.00 → net income for tax **178,500.00**; a 2024
non-capital loss of 8,500.00 applied → taxable income **170,000.00**; federal small business
170,000.00 × 9 % = **15,300.00**; Ontario small business rate 3.2 % to 30 June and 2.2 % from
1 July 2026 (pro-rated by days: 181 / 184 of 365) → **4,583.01**; total **19,883.01**, instalments
paid 18,000.00, balance owing **1,883.01** due 31 March 2027; next year quarterly 4 × 4,970.75.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the G-08 pull request.

Rules fixed here (binding for G-08-T02 … T21):

- **Software, not advice.** Every unconfirmed computation is labelled "Estimate for accountant
  review"; only a person with the confirm permission confirms it, after ticking the attestation;
  who and when are audited.
- **Rates are data.** Federal and provincial rates and business limits are effective-dated rows
  with their source (client to confirm); a rate that changes inside the tax year is pro-rated by
  days. A new rate effective next year never changes this year's computation.
- **Sourced steps.** Every step links to where its figure comes from (profit and loss, the
  Schedule 1 reconciliation and its journals, the loss carry-forward table, the rates).
- **Versions.** Each recompute that changes anything is a new version; a confirmed version never
  changes. The screen says when the ledger (or the CCA claim) changed after the version it shows.
- **Provision.** Confirming posts Dr Income taxes – current / Cr Income taxes payable to the
  accounting book only (category Provision for income taxes, Schedule 1 line 101) for the total
  tax; reconfirming posts the difference from the last confirmed version only.

### G-08.1 Computation waterfall

![Computation waterfall](wireframes/g08-280-computation-waterfall.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status | TAX BOOK badge; "Estimate for accountant review" chip until confirmed, then "Confirmed by … on …" |
| 2 | Year and version | Tax year dates and days (a short year shows e.g. 184 days), version number and status, who computed it and when |
| 3 | Actions | Versions (diff), Recompute, Confirm… (hidden without `tax.corporate.confirm`) |
| 4 | Input chips | CCPC, business-limit share, province allocation, loss to apply, instalments paid — each opens its input (G-08.2) |
| 5 | Steps | Eight steps, each expandable, each with its source link; Schedule 1 lines by category with their journals |
| 6 | Federal / provincial | Small business income up to the (shared, pro-rated, reduced) limit at the small rate, the rest at the general rate; provincial per allocation, rate change inside the year shown in words |
| 7 | Balance and instalments | Total tax − paid = balance owing (or refund) with the due date; next-year schedule (monthly or quarterly per the data rules) |
| 8 | Out of date | Shown when the ledger or the CCA claim changed after the version; Recompute clears it; a stale version can't be confirmed |
| 9 | Disclaimer | Software, not advice; what the computation doesn't include |

### G-08.2 Inputs and tax profile

![Inputs](wireframes/g08-281-inputs.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | CCPC | Off → no small business deduction (everything at the general rate) |
| 2 | Provinces of permanent establishment | One row per province with its allocation %; must total 100 % (refused otherwise, with the current total) |
| 3 | Business limit | Share of the associated group's limit (%) and a reduction % for taxable capital / passive income (entered, not computed); associated group note |
| 4 | Provision accounts | Income tax expense and payable accounts; default 7000 / 2150 from the chart |
| 5 | Loss to apply | Defaults to the maximum; never more than the available losses or net income for tax; applied oldest first; expired losses (20-year rule, data) are not offered |
| 6 | Instalments paid | Manual entries until tax payments (G-09) feed them |
| 7 | Short year | Limits pro-rated by days / 365 |

### G-08.3 What changed since the last version

![Version diff](wireframes/g08-282-version-diff.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Versions | Newest first, status as a word (Draft / Confirmed), who and when |
| 2 | Diff | Only the steps whose figures changed, old → new and the change |
| 3 | Why | Inputs that changed and the ledger / CCA changes since the version |
| 4 | Reconfirm | Confirming posts only the difference from the last confirmed version |

### G-08.4 Confirm with provision preview

![Provision preview](wireframes/g08-283-provision-preview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Version, total tax and the previously confirmed total |
| 2 | Journal preview | Exactly the journal that will be posted: Dr income tax expense (category 101) / Cr income tax payable, dated the tax year end; a refund-side difference reverses the sides |
| 3 | Tax book unchanged | The provision is accounting-book only and added back on Schedule 1 |
| 4 | Lock refusal | GL lock on or after the year end → refused naming the lock |
| 5 | Attestation | Software-not-advice text; tick required; who, when and version audited |
| 6 | Confirm | One transaction: journal, version Confirmed, loss carry-forward table updated |

## K-08 · Tax-purpose statements (K-08-T01)

Phase 2, deliverable K-08 (`docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md`, K-08
card). Low-fidelity frames for the income statement and balance sheet for tax purposes: the tax
view with the income-tax popover, the side-by-side view (Accounting · Adjustments · Tax) with the
expandable plain-language explanation rows, the tax balance sheet (capital assets at UCC, current
income tax payable, the loss carry-forward disclosure and the book value → UCC reconciliation) and
the banners (out of date, draft estimate, no computation, no CCA claim, short year, loss year).
Same conventions as above (yellow numbered markers, legend under each frame, Canadian sample data,
`ca_v1` accounts). Every figure computed from the tax book carries the **TAX BOOK** badge and the
purple accent (`#7A2E8E` border, `#F3E8F7` panels) of K-07, I-03 and G-08. The screens live under
Reports (`/reports/tax-statements/income-statement` and `…/balance-sheet`) and are built from
`@numo9/ui` only (K-08-T12). The design is original; no third-party screen was copied. Frame
numbers 380–383.

Worked figures (the T2 fixture of G-08-T18, confirmed): accounting net income after the booked
provision **160,116.99**; adjustments meals (1,500.00), amortization (12,000.00), CCA 15,000.00 and
the booked provision (19,883.01) → net income for tax **178,500.00**; income tax from the confirmed
G-08 computation **19,883.01** → net income after tax **158,616.99**.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The frames are approved when the project lead signs
off the K-08 pull request.

Rules fixed here (binding for K-08-T02 … T16):

- **Starts from the books, like Schedule 1.** The accounting column is the accounting book's income
  statement (booked income taxes included); the tax column is the tax book's (CCA instead of
  amortization, non-deductible amounts removed). Accounting + adjustments = tax on every line,
  including the totals.
- **The tax line is G-08's.** Income tax = the latest **confirmed** G-08 computation of the tax
  year (federal + provincial); without one, the latest draft labelled "Draft estimate"; without
  any, 0.00 and "No computation yet". The tax book itself never holds the provision.
- **Out of date is said.** When anything was posted (or the CCA claim or the inputs changed) after
  the computation, a red banner says so and links to Corporate tax.
- **Assets at UCC.** Capital assets show the Schedule 8 closing UCC per class (I-03); what the tax
  book carries outside the pools is a separate, labelled line so the balance sheet still balances,
  and the book value → UCC reconciliation explains it.

### K-08.1 Income statement for tax purposes (tax view) and income-tax popover

![Tax income statement](wireframes/k08-380-tax-income-statement.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax year | TAX BOOK badge; tax year picker (named by the calendar year it ends in), its dates and days — a short first year shows its own days |
| 2 | View and export | Tax / Side by side switch (kept in the URL); PDF and XLSX of exactly what is shown |
| 3 | Tax-book lines | The tax book's income statement by account: book amortization at 0.00, CCA from the posted claim, non-deductible halves removed |
| 4 | Net income for tax | = the tax book's net income (K-07 tax NI, equal to G-08 step 3 once the claim is posted) |
| 5 | Footer | Who confirmed the computation and when; software-not-advice note |
| 6 | Income-tax popover | Net income for tax → loss applied → taxable income → federal (small business / general) → each province → total → paid → balance owing and due date; status chip Confirmed / Draft estimate; link to the G-08 computation |

### K-08.2 Side by side with explanation rows

![Side by side](wireframes/k08-381-tax-income-side-by-side.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax year | As K-08.1 |
| 2 | Side by side | Accounting · Adjustments · Tax columns; the tax column keeps the purple accent |
| 3 | Columns | Adjustments = tax − accounting; a reconciliation failure on any line is an error banner |
| 4 | Expandable rows | A line with an adjustment opens (▸ / ▾, Enter or Space) to its explanation rows |
| 5 | Explanation | One row per Schedule 1 category on the line: name, line number, the plain-language sentence, the amount and the journals behind it (links) |
| 6 | Income tax | Accounting 0.00 (booked taxes are above, added back), tax = G-08; info popover as K-08.1 |
| 7 | Reconciled | "Every line reconciles" with the Schedule 1 totals |

### K-08.3 Balance sheet for tax purposes

![Tax balance sheet](wireframes/k08-382-tax-balance-sheet.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax year | As at the tax year end |
| 2 | View and export | As K-08.1 (side by side: accounting accounts beside the UCC classes) |
| 3 | Capital assets at UCC | One line per CCA class with the Schedule 8 closing UCC (I-03 pools) |
| 4 | Not in a pool | Tax-book carrying amount − total UCC, labelled, with a warning when not 0.00 |
| 5 | Current income tax payable | The tax book's income-tax payable account + the year's income tax (G-08) + the provisions of earlier years; info popover compares it with G-08's balance owing |
| 6 | Equity | Retained earnings less earlier years' income taxes; current-year earnings after tax; the statement balances |
| 7 | Reconciliation | Accounting NBV + book amortization removed − CCA = tax-book carrying amount; UCC; difference |
| 8 | Loss carry-forward | Each loss year: created, applied, remaining at the year end, expiry year (20-year rule, data); total available |

### K-08.4 Banners

![States](wireframes/k08-383-tax-statement-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 3 | Out of date | Ledger, CCA claim or inputs changed after the computation (`stale_reasons`); link to recompute |
| 4 | Draft estimate | No confirmed version: the latest draft, labelled; link to confirm |
| 5 | No computation | Income tax 0.00; link to compute |
| 6 | No CCA claim | Amortization added back, CCA 0.00, warning |
| 7 | Short year | Days of the year; pro-ration happens in G-08 / I-03 |
| 8 | Loss year | Income tax 0.00; the loss is in the carry-forward disclosure |

## N-13 · Statutory holiday calendar and run panel (N-13-T01)

Phase 3, deliverable N-13 [v2.1] (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-13 card;
gap 31 — Canadian terms: "statutory holiday pay", "vacation pay"). Low-fidelity frames 470–471 for
the statutory holiday calendar editor (payroll settings) and the "Statutory holidays in this period"
panel of the pay-run wizard. Same conventions as above (yellow numbered markers, legend under each
frame, Canadian sample data: Maple & Pine Supply Co., Ontario, December 2026 – January 2027). The
design is original: Xero has no Canadian payroll (teardown §1, §5.6), so nothing could be copied.

## N-11 · Worker-classification tool (N-11-T01)

Phase 3, deliverable N-11 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-11 card;
Agreement 15.1 — the tool records a documented determination, it does not give legal advice).
Low-fidelity frames for the classification questionnaire, the determination card with its history,
and the classification badge on the worker list and profile. Same conventions as above (yellow
numbered markers, legend under each frame, sample data continuing M-01: Maple & Pine Supply Co.;
Ravi Singh is hired as an employee on 5 Jan 2026 and reclassified as a contractor from
1 Jul 2026 — the N-11-T12 scenario). Xero has no Canadian payroll or worker classification, so the
design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for N-13-T02 … T13, and for M-03-T08 / N-02-T03 / N-07-T04, which read the
calendar):

- **The calendar is data** (`StatHolidayCalendar`, N-13-T02): one calendar per jurisdiction (the 13
  provinces and territories and federal, *Canada Labour Code*) and year, seeded from each
  employment-standards statute (2026–2027), flagged "client to confirm" until the client confirms it
  (phase plan §1.5). Only statutory / general holidays are seeded (Ontario 2026: 9); a civic holiday
  an employer grants is an **organisation holiday**.
- **Observed day**: a holiday on a Saturday or Sunday shows the day off it moves to (the next working
  day that is not already a holiday — Boxing Day Sat Dec 26, 2026 → Mon Dec 28); leave and pay runs
  count the observed day. Where a statute fixes the day (Quebec: Fête nationale and Canada Day on a
  Sunday move to Monday) the seed follows the statute.
- **Editable at two levels**: the Platform Owner edits the seeded calendars for every organisation
  (console); an organisation adds its own holidays or hides a platform day for itself only (e.g.
  Quebec employers who give Easter Monday instead of Good Friday) — a reason is required and the
  change is audited.
- **No silent gaps**: a year without a calendar is named ("No 2028 calendar yet") wherever a
  calculation needs it; it is never treated as "no holidays".
- **Run panel**: the holidays of the period for each province in the run, then each employee:
  eligible or not (the rule and the reason, e.g. absent on the last scheduled day before), the
  formula from the stat-pay rule data with its arithmetic, hours worked on the holiday with the
  premium (or a substitute day), totals carried to the summary rail and to stub lines
  "Statutory holiday pay" / "Holiday premium". Amber "Check" while the province's rule is
  unconfirmed — calculation is still possible.

### N-13.1 Statutory holiday calendar editor

![Statutory holiday calendar editor](wireframes/n13-470-holiday-calendar-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Province or territory | The 13 jurisdictions and Federal (Canada Labour Code); defaults to the organisation's province |
| 2 | Year | One calendar per year (2026, 2027 seeded) |
| 3 | Confirmation chip | "Seeded … client to confirm" until the calendar is confirmed, then "Confirmed by the client" with the date |
| 4 | Add organisation holiday | Opens the form (marker 8) |
| 5 | Observed day | Weekend holiday → the day off it moves to, in bold; leave and pay runs count that day |
| 6 | Organisation holiday | Tinted row with the ★ Organisation chip (icon + word) |
| 7 | Hide for us | Hides a platform holiday for this organisation only (reason required, audited); Edit · Hide on own rows |
| 8 | Add form | Name, date, day off, required reason; Quebec Good Friday / Easter Monday choice as the example |
| 9 | Platform console | The Platform Owner edits seeded calendars for everyone and records the client's confirmation; a missing year is named |

### N-13.2 Pay run — statutory holidays in this period

![Pay run statutory holiday panel](wireframes/n13-471-run-stat-holiday-panel.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Panel | Shown on step 2 of the pay-run wizard when the period contains a holiday of a province in the run |
| 2 | Holidays | Each holiday with its date, observed day and the provinces it applies to |
| 3 | Eligibility | Eligible / Not eligible with the day and the reason (icon + word, never colour alone) |
| 4 | Formula | From the stat-pay rule data (N-13-T03), with the arithmetic — ON: (4-week wages + vacation pay) ÷ 20; QC: 1/20 of 4 weeks' wages |
| 5 | Premium | Hours worked on the holiday × rate × the rule's multiplier (1.5 ×) |
| 6 | Check (amber) | The province's rule is seeded but not confirmed by the client; calculation still possible |
| 7 | Substitute day | Give a substitute day off instead of premium where the rule allows it |
| 8 | Summary rail | Statutory holiday pay and premium included in gross; Ctrl+Enter recalculates |

## N-02 · Pay schedules & runs (N-02-T01)

Phase 3, deliverable N-02 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-02 card and §3.1
principle 2, §3.3 wizard rows, §3.5 microcopy; gaps 29, 33, 40). Low-fidelity frames 440–444 for the
five steps of the pay-run wizard — **1 Period → 2 Hours & earnings → 3 Review → 4 Approve → 5 Post &
pay** — with the persistent summary rail and the pre-flight checklist. Same conventions as above
(yellow numbered markers, legend under each frame, Canadian sample data: Maple & Pine Supply Co., an
Ontario employer with one Quebec employee, bi-weekly run 2026-25 for Nov 22 – Dec 5, 2026, pay date
Friday Dec 11, 2026). The design is original: Xero has no Canadian payroll (teardown §1 — its
dashboard points to a third-party app), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers and serve as the clickable prototype's frames. The
plan's acceptance ("prototype tested with 2 users") needs two real payroll users and is still to be
run (§3.6 moderated usability: add an Ontario employee and run the first payroll).

Sample figures are consistent across frames: gross 22,940.00; employee deductions 5,744.84 (CPP
1,250.37, EI 373.92, income tax 4,120.55); net 17,195.16; employer cost 1,910.12 (CPP 1,250.37 + EI
1.4 × 373.92 = 523.49 + EHT 136.26); approval amount = gross + employer cost = 24,850.12 = cash needed
(net 17,195.16 + remittance 7,518.70 + EHT 136.26).

Rules fixed here (binding for N-02-T02 … T20):

- **Lifecycle** draft → calculated → submitted → approved → posted → paid; a posted or paid run is
  corrected only by a **reversal run** (the original becomes voided). Off-cycle runs (bonus,
  termination, correction) never use up a regular period; bonus and termination runs are flagged for
  the T4127 bonus method (N-04).
- **Summary rail** on every step: gross, employee deductions by kind, net (take-home), employer
  cost, cash needed, the approval amount (gross + employer cost) and the tables in use for the pay
  date.
- **Pre-flight** (N-02-T06): red "Fix before continuing" blocks Next and the reason is next to the
  disabled button; amber "Check" informs; every item has a fix link that returns to the step.
- **Editing a calculated run marks it stale** — an inline amber banner (never a modal) and the rail
  say so; Review and submission wait for Recalculate (`Ctrl+Enter`).
- **Population**: active employees on the schedule; salaried pay = annual ÷ periods per year,
  pro-rated by calendar days employed in the period for joiners and leavers (the arithmetic is
  shown); contractors and workers terminated before the period are never added to a regular run.
- **Approval** (A-03 limits): a bar and a sentence state the limit and the amount; over the limit,
  the run is sent to the named next approver (notified in the app and by email, A-07); the person
  who created or submitted the run can't approve it; the server enforces both whatever the screen
  shows.
- **Posting**: the period must be typed exactly; one payroll journal dated the pay date, lines per
  employee (contact) with the department as tracking; the Payroll lock date and missing GL mappings
  refuse with the cause and the fix; posting twice is impossible (the button disables, a repeated
  request returns the same result). Links to features not built yet (register N-05, EFT N-06, stubs
  N-05) are shown disabled with "Available after …".

### N-02.1 Step 1 — Period and pre-flight checks

![Pay run step 1](wireframes/n02-440-run-period-preflight.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Stepper | Five steps, number + name, done steps ticked; `aria-live` announces the step |
| 2 | Schedule, period, pay date | Next period pre-selected; pay date = period end + offset, holiday rule applied; tables chosen by pay date |
| 3 | Run type | Regular or off-cycle (bonus, termination, correction) |
| 4 | Pre-flight checklist | Fix (red) vs Check (amber) vs Passed (green), each with words and icon |
| 5 | Fix links | Open the record (TD1, GL mapping, bank, province history) and return here |
| 6 | Summary rail | Persistent on every step |
| 7 | Next | Disabled with the reason while a red item remains |

### N-02.2 Step 2 — Hours and earnings

![Pay run step 2](wireframes/n02-441-run-hours-earnings.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Stale banner | Inline, amber; Recalculate clears it |
| 2 | Import timesheets / one-off item | Approved J-02 hours; one-off earnings or deductions |
| 3 | Changed cells | Dashed outline + "changed" (not colour alone) |
| 4 | Days paid | Joiner pro-rated by calendar days (9 of 14) |
| 5 | Pro-rating arithmetic | Shown in words under the grid |
| 6 | Keyboard | Arrows, Enter, Esc, `Ctrl+Enter`, `Ctrl+Z`, `?` |

### N-02.3 Step 3 — Review

![Pay run step 3](wireframes/n02-442-run-review.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Variance panel | Net vs last run, flagged over ±15 % or new / leaving (N-02-T17) |
| 2 | Per-employee breakdown | Gross, CPP/QPP, EI, income tax, other deductions, net, employer; ⓘ explains |
| 3 | Explain drawer | T4127 steps with values and edition (N-04) |
| 4 | Submit for approval | Moves the run to Submitted; approvers are notified |

### N-02.4 Step 4 — Approve

![Pay run step 4](wireframes/n02-443-run-approve.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Within limit | Bar + "Within your limit — 49.7 % of 50,000.00"; Approve |
| 2 | Over limit | "You can approve pay runs up to 20,000.00. This run (24,850.12) will be sent to Omar Haddad for approval." |
| 3 | Preparer | Created or submitted the run: Approve disabled with the reason |
| 4 | Server rules | Limits from A-03; every decision in the run's history |

### N-02.5 Step 5 — Post & pay

![Pay run step 5](wireframes/n02-444-run-post-result.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Result card | Journal link; register, EFT and stubs disabled "Available after N-05 / N-06" |
| 2 | Post once | Post disabled after posting; Reverse run… and Mark as paid |
| 3 | Typed confirmation | The period typed exactly enables "Post 24,850.12" |
| 4 | Refusals | Payroll lock date and missing GL mapping: cause and fix |
States covered: questionnaire not started / in progress (draft saved) / complete; suggestion
employee-leaning / contractor-leaning / inconclusive (incomplete factors); determination same as or
different from the suggestion; history with one or more determinations; badges Undecided / In
progress / Employee / Contractor / Needs review; Québec guidance shown for QC workers.

Rules fixed here (binding for N-11-T02 … T13):

- **Factor set = data**, versioned: version 1 holds the six factors of the plan (intention,
  control, tools & equipment, financial risk, opportunity for profit, integration — CRA guide
  RC4110 and the CPP/EI "Employee or self-employed?" tests; subcontracting / hiring helpers and
  investment are asked under Control and Financial risk) with 19 questions, each answer pointing
  toward employee, contractor or neither with a weight. `client_confirmed` stays false until the
  client confirms the set (phase plan §1.5). A newer version never changes an existing assessment.
- **Suggestion**: points per side = answer weight × question weight; leaning when one side has at
  least the set's threshold (65 % in version 1) of the points, otherwise inconclusive; inconclusive
  too while a factor has no answer. The "why" list names each answer that counted, with its factor.
- **Determination is always a user's**: outcome (employee / contractor), effective date (not before
  the hire date or the latest determination), reason required; the suggestion at the time is kept
  next to it; audited (`people.classification.determined`). A determination is never edited — a
  reassessment adds a new one from its date. The worker type follows the determination in force
  today; payroll reads the treatment in force on each pay date.
- **Treatment**: employee → CPP/QPP, EI (QPIP in Québec) and income tax withheld, T4; contractor →
  nothing withheld, payments on a T4A (box 048), not in regular pay runs. Year-to-date amounts
  before the effective date stay on the worker's record.
- **Disclaimer** on the questionnaire and the determination: software, not legal or tax advice;
  the CRA (CPT1 ruling request) or Revenu Québec decide in case of doubt.

### N-11.1 Questionnaire (factor cards)

![Classification questionnaire](wireframes/n11-460-classification-questionnaire.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Disclaimer | Always visible; not legal or tax advice; CPT1 / Revenu Québec |
| 2 | Factors rail | Six factors with answered / total; current factor highlighted; progress bar; draft saved, resume |
| 3 | Answers | Yes / No / Not sure per question (keys 1 / 2 / 3) |
| 4 | Indicator | Each answer says which side it points to (or none) |
| 5 | Evidence | Optional files per factor (A-06 upload: virus-scanned, 25 MB) |
| 6 | Québec | Civil Code note (articles 2085 and 2098) for QC workers |
| 7 | Navigation | Back, Save draft, Next factor (Enter) |
| 8 | Leaning meter | Points so far; the suggestion appears when every factor has an answer; never a decision |

### N-11.2 Determination card and history

![Classification determination](wireframes/n11-461-classification-determination.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Suggestion | Outcome chip (icon + word), factor-set version, answered count, points per side and threshold |
| 2 | Why | Each counted answer with the side it points to and its factor |
| 3 | Decision | Employee / Contractor chosen by the user |
| 4 | Effective date | Not before the hire date or the latest determination |
| 5 | Treatment preview | The plan's microcopy for contractor (or employee) treatment |
| 6 | Differs | Amber "Check" when the choice differs from the suggestion; the reason is kept in the history |
| 7 | Confirm | Cancel or Confirm determination; disclaimer repeated |
| 8 | History | Timeline of determinations (outcome, date, suggestion, reason, who); never edited |

### N-11.3 Classification badge

![Classification badge](wireframes/n11-462-classification-badge.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Badge column | Classification state per worker on the list |
| 2 | Filter | Classification: Undecided · In progress · Employee · Contractor · Needs review |
| 3 | Row action | View / Review / Continue / Classify |
| 4 | Badge states | Icon + word; employees without an assessment show no badge |
| 5 | Profile header | Badge next to the status chip; View determination (`Alt+C`), Reassess |
| 6 | Popover | Who confirmed, when, suggestion at the time, previous treatment, YTD kept |

## M-04 · Onboarding / offboarding (M-04-T01)

Phase 3, deliverable M-04 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-04 card).
Low-fidelity frames for the onboarding checklist, the TD1 helper and the offboarding wizard. Same
conventions as above (yellow numbered markers, legend under each frame, sample data continuing
M-01: Maple & Pine Supply Co.). TD1 amounts are the 2026 figures of the payroll edition loaded by
N-12 (federal basic personal amount 16,452, reduced above 181,440; Ontario 12,989). Xero has no
Canadian HR or payroll, so the design is original.

## M-05 · HR documents & letters (M-05-T01)

Phase 3, deliverable M-05 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-05 card; gaps 42
— the employee's language, 43 — Letter with inch margins). Low-fidelity frames 480–482 for the
letter template editor, the generate dialog and the policy library. Same conventions as above
(yellow numbered markers, legend under each frame, Canadian sample data: Maple & Pine Supply Co.,
Maya Chen, Ontario). The design is original: Xero has no HR letters or policy library (teardown
§5.6), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

States covered: checklist open / in progress / complete, task done / open / overdue / skipped
with a note, required vs optional, filters All / Mine / Overdue; direct deposit pending
verification; TD1 with and without signed copies, flags, "TD1 missing" warning; offboarding step
done / current / to do, timesheet hours after the last day, what completing creates.

Rules fixed here (binding for M-04-T02 … T15):

- **Templates** (organisation's, default onboarding and offboarding seeded): tasks with a stable
  code, title, owner role (HR, payroll, manager, employee, IT), due offset in days from the anchor
  date (hire or last day), required flag, order. Editing a template never changes checklists
  already created.
- **Checklist per worker**: created automatically on hire (activation, rehire) and on termination,
  once per event (idempotent); due date = anchor + offset; a task is completed or skipped (a skip
  needs a note), reopened with history; progress = completed / all tasks; the checklist is
  complete when every required task is done.
- **TD1**: federal + provincial (TP-1015.3 in Québec) per tax year; totals and the claim code come
  from the edition's claim-code table (data); without a TD1 the basic personal amount applies and
  the profile and the pay-run pre-flight say "TD1 missing" (M-04-T04 … T06, N-02).
- **Direct deposit**: entered by the employee (self-service) or HR with a void cheque (A-06
  upload, virus-scanned); bank numbers encrypted and shown masked (`•••• 4521`); status pending
  verification → verified (by someone other than the submitter) or rejected with a reason; the
  audit log records the change, never the numbers.
- **Offboarding**: last day + ROE reason code; completing creates the final-pay off-cycle run
  draft (vacation payout from the leave ledger), the ROE draft, the offboarding checklist, closes
  the employment period and ends self-service 90 days after the last day (slips stay). Complete
  only when the final pay is posted and the ROE data prepared.

### M-04.1 Onboarding checklist

![Onboarding checklist](wireframes/m04-470-onboarding-checklist.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Template | Created on hire from the organisation's default template; link to edit the template |
| 2 | Progress | Completed / all with a bar; filters All, Mine, Overdue |
| 3 | Status | Done, Open, Overdue n days, Skipped (note) — icon + word |
| 4 | Required | Required tasks gate completion (and Active for TD1) |
| 5 | Drawer | Task detail, owner, due date, note; Verify and complete / Skip… |
| 6 | TD1 rule | Without a TD1 the basic personal amount applies and "TD1 missing" shows |

### M-04.2 TD1 helper

![TD1 helper](wireframes/m04-471-td1-helper.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Edition | Tax year and the edition whose claim-code table applies |
| 2 | Lines | One field per TD1 line with plain-language guidance |
| 3 | Totals | Total claim amount and claim code per jurisdiction, computed as you type |
| 4 | Flags | More than one employer (claim 0), non-resident, exempt, northern zone; additional tax per pay |
| 5 | Signed copies | Upload the signed forms (A-06) |
| 6 | Self-service | The employee may fill it in; HR reviews |
| 7 | Missing | "TD1 missing" warning text on another worker |

### M-04.3 Offboarding wizard

![Offboarding wizard](wireframes/m04-472-offboarding-wizard.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Stepper | Last day and reason · Final pay · Access and equipment · ROE and documents · Review |
| 2 | Summary | Last day and ROE reason code from step 1 |
| 3 | Final pay | Off-cycle run draft with earnings to the last day and the vacation payout |
| 4 | Options | Pay out vacation; severance or pay in lieu of notice |
| 5 | Check | Hours after the last day; terminated workers stay out of regular runs |
| 6 | Creates | Run draft, ROE draft, offboarding checklist, termination, end of self-service |
Rules fixed here (binding for M-05-T02 … T13):

- **Templates** (`LetterTemplate`, M-05-T02): type (employment offer, confirmation of employment,
  salary change, termination, reference, other), language (English / French (Canada)), email
  subject and body with merge tags, version. Five built-in English templates are seeded for every
  organisation, each with its French slot; built-ins can be edited and restored. Saving a changed
  subject or body makes the next version; generated letters keep the version they used.
- **Merge tags** `{{ group.field }}` come only from the registry (M-05-T03): worker, position,
  manager, salary, dates, organisation, letter. An unknown tag is refused with the tag named; SIN,
  bank numbers and date of birth are never merge fields; values are escaped; nothing in a template
  is executed (no template language beyond the tags).
- **Preview** updates as you type on a Letter page (8.5 × 11 in) with 0.75 in margins and the
  organisation's logo and accent colour (M-05-T04) — sample Canadian employee, or a real one.
- **Language**: the employee's (gap 42); when the French version of a template is not written yet
  the letter falls back to English with an amber "Check" naming it.
- **Missing fields** are checked before generation (M-05-T06) and listed by name with a link to fix
  each; Generate stays disabled until none is missing. Salary and letter details (new salary,
  effective date, last day, signatory) can be typed in the dialog.
- **Delivery** (M-05-T05): the PDF is always saved to the employee's Documents (A-06); emailing it
  (A-07, from the organisation's verified domain) is optional.
- **Policies** (M-05-T07 / T09, after M-04-T08): versions, publish, acknowledgement % of the current
  version over active employees, reminders; a new version resets acknowledgements, history kept.

### M-05.1 Letter template editor

![Letter template editor](wireframes/m05-480-template-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Version chip | Current version and save state in words |
| 2 | Template list | Built-in and custom templates, with the English / French state of each |
| 3 | Language | English or French (Canada) variant of the same template; an unwritten French one is a "slot" |
| 4 | Body | Plain text with merge tags (shown as tags); paragraphs by blank lines |
| 5 | Refusal | Unknown or forbidden tag named; saving blocked until removed |
| 6 | Merge fields | Searchable registry by group; Enter inserts at the cursor |
| 7 | Live preview | Letter page with 0.75 in margins, logo and accent; updates as you type |
| 8 | Sample | Sample employee or a real one; Open PDF renders the real PDF |

### M-05.2 Generate a letter

![Generate letter dialog](wireframes/m05-481-generate-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Template | The organisation's active templates |
| 2 | Language | Defaults to the employee's language; amber "Check" when it falls back to English |
| 3 | Letter details | Fields the records don't hold (new salary, effective date, last day, signatory) |
| 4 | Missing fields | Listed by name with a fix link each; red "Fix before continuing" |
| 5 | Delivery | Saved to Documents always; email optional, in the letter's language |
| 6 | What happens | Letter PDF, version stored, email after saving |
| 7 | Generate | Disabled while a field is missing |

### M-05.3 Policy library

![Policy library](wireframes/m05-482-policy-library.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New policy | Title, document, applies to (all employees / departments) |
| 2 | Acknowledged | Count, percent and bar (never colour alone); ✓ at 100 % |
| 3 | Remind | Reminds the employees who haven't acknowledged the current version |
| 4 | Draft | A new version stays a draft until published |
| 5 | Versions | History with what was acknowledged before each new version |
| 6 | Reminder | One notification (A-07) per employee, in their language |
| 7 | Reset warning | Publishing a version asks everyone again; history kept |
| 8 | Self-service | Employees acknowledge in M-06; stored by M-04-T08 |

## N-03 · Earnings, deductions & benefits (N-03-T01)

Phase 3, deliverable N-03 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-03 card and §3.3
row "Earnings/deductions/benefits types"). Low-fidelity frames 490–493 for the pay item types grid,
the T4 / RL-1 box and code picker, the employee's Benefits & pay items tab and the automobile
benefit calculator. Same conventions as above (yellow numbered markers, legend under each frame,
sample data continuing M-01 / N-02: Maple & Pine Supply Co., Maya Chen, Ontario, bi-weekly). The
design is original: Xero has no Canadian payroll (teardown §1), so nothing could be copied.

## N-08 · Year-end slips (N-08-T01)

Phase 3, deliverable N-08 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-08 card; gaps 31
— Canadian terms, 43 — Letter slips). Low-fidelity frames 490–493 for the year-end hub, the
readiness cards with the CPP / EI review, the slip review grid with its Summary, and the amendment
flow. Same conventions as above (yellow numbered markers, legend under each frame, Canadian sample
data continuing M-01 … N-13: Maple & Pine Supply Co., Ontario, tax year 2026, 2026 CPP / EI figures
from the T4127 January 2026 edition). The design is original: Xero has no Canadian payroll or
year-end slips (teardown §1, §5.6), so nothing could be copied.

## N-07 · Remittances (N-07-T01)

Phase 3, deliverable N-07 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-07 card; gap 31
— Canadian terms: source deductions, RP account, PD7A). Low-fidelity frames 490–491 for the
remittance calendar with its list and the PD7A-style summary card with the record-payment dialog.
Same conventions as above (yellow numbered markers, legend under each frame, sample data continuing
N-02: Maple & Pine Supply Co., Ontario, two bi-weekly runs a month of 7,518.70 remittance each).
Xero has no Canadian payroll (teardown §1, §5.4 — "Source Deductions" accounts with nothing
posting to them), so the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Sample figures are consistent across frames: Maya's next run — gross 2,615.38; non-cash benefits
315.29 (automobile 296.89 + group term life 18.40); RRSP 150.00 + union dues 1.10 % × 2,615.38 =
28.77 → 178.77 before tax; taxable income 2,751.90; CPP pensionable 2,930.67; EI insurable
2,615.38 (cash only). Automobile (CRA method, 2026 edition rates): owned car 36,000.00, 365 days
→ 12 periods; standby 2 % × 36,000.00 × 12 = 8,640.00; business use 66.7 % and 10,000 personal km
≤ 20,004 → reduced 8,640.00 × 10,000 ÷ 20,004 = 4,319.14; operating 10,000 × 0.34 = 3,400.00;
total 7,719.14 = 296.89 per pay (÷ 26).

Rules fixed here (binding for N-03-T02 … T16):

- **Types** (`PayItemType`, per organisation): category earning / pre-tax deduction / post-tax
  deduction / taxable benefit / non-taxable reimbursement / employer contribution; treatment flags
  (taxable federal, provincial, Québec; CPP/QPP pensionable; EI insurable; QPIP insurable;
  vacationable; cash or non-cash); calculation (fixed, hours × rate × multiplier, % of a base,
  formula such as the automobile calculator); GL account; T4 box and other-information code; RL-1
  box. System types are seeded when the organisation gets Payroll; their treatment is locked.
- **Validation** names the cause and the fix: a reimbursement can't be taxable or reported; a
  non-cash taxable benefit isn't EI-insurable; a taxable item must be reported (box or code); a
  deduction can't be pensionable or insurable; "Not reported" is an explicit choice.
- **Reference table** of T4, T4A and RL-1 boxes and codes (Numo9 data with French descriptions);
  the picker searches code, title and examples.
- **Pay items per employee**: effective from / to, amount or rate (hours, %), frequency (every pay,
  monthly, once); a change is a new row; the next-run preview shows the bases N-04 uses.
- **Taxable benefits**: non-cash benefits add to taxable and pensionable earnings, never to EI
  insurable earnings (board and lodging only when cash pay is also paid in the period); in Québec
  they add to QPP and QPIP earnings; a benefit with no cash pay in the period shows an amber
  "Check" (negative net risk).
- **Automobile**: standby charge + operating expense benefit − reimbursements; every rate (2 %,
  1.5 %, 2/3, 1,667 km, 50 %, 0.34 / 0.31 per km) is a figure of the payroll edition in force —
  a missing figure stops the calculator with its name.

### N-03.1 Pay item types grid

![Pay item types grid](wireframes/n03-490-pay-item-types-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Category tabs | All and one tab per category with counts; search (`/`), New type (`N`) |
| 2 | Treatment | Icon + word chips for each flag; deductions show what they reduce (−Tax) |
| 3 | Reporting | T4 box / other-information code and RL-1 box; "—" = not reported (explicit) |
| 4 | System / custom | System types (locked treatment) vs the organisation's own |
| 5 | Edit drawer | Flags, calculation, account, boxes; system types keep their treatment |
| 6 | Refusal | Red "Fix before saving" with the cause and the fix; the server refuses the same |

### N-03.2 Box and code picker

![Box and code picker](wireframes/n03-491-box-code-picker.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Reporting fields | T4 code (box 14 included automatically), RL-1 box, GL account |
| 2 | Picker | Search by number or words; keyboard ↑ ↓ Enter Esc |
| 3 | Groups | Other-information codes and boxes of the chosen slip (T4, T4A, RL-1) with descriptions |
| 4 | Not reported | An explicit choice, refused for taxable items |

### N-03.3 Benefits & pay items tab

![Benefits and pay items tab](wireframes/n03-492-worker-pay-items-tab.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Add | Opens the drawer (`A`) |
| 2 | Amount / rate | Fixed, hours × rate, % of a base; 🧮 opens the automobile calculator |
| 3 | Status | Current, Scheduled, Ended from the effective dates (icon + word) |
| 4 | Preview | Taxable, pensionable and insurable bases of the next run |
| 5 | Drawer | Type, calculation from the type, rate or amount, frequency, dates |
| 6 | Check | Benefits without cash pay in the period: amber, not blocking |

### N-03.4 Automobile benefit calculator

![Automobile benefit calculator](wireframes/n03-493-automobile-calculator.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Inputs | Owned (cost incl. taxes) or leased (lease cost), days available, personal and total km, salesperson, 50 % election, reimbursements |
| 2 | Steps | Every step with its arithmetic |
| 3 | Reduction | Applied only when business use is over 50 % and personal km ≤ 1,667 per 30-day period |
| 4 | Reporting | T4 box 14 + code 34, RL-1 W; taxable and pensionable, not insurable |
| 5 | Rates | Named figures of the edition in force; none built in |
| 6 | Use | Fills the pay item's amount per pay and keeps the inputs |
Rules fixed here (binding for N-08-T02 … T25):

- **Slip year** (`SlipYear`, N-08-T03): one per organisation and tax year, status Open → Reviewed →
  Generated → Amended. Slips are T4, T4A, T5 (RL-1 is an export, N-08-T16); each slip keeps its box
  values, its status Original / Amended / Cancelled and the slip it replaces; the Summary of each
  type is the sum of its slips (shown as the grid's totals row, never typed).
- **One slip per worker per province of employment** (T4): an employee who moved from Ontario to
  Alberta gets two slips; CPP / EI maxima are checked on the combined year.
- **Readiness**: a card per slip type with its count and state — Ready, *n* to check (amber, can be
  generated), *n* to fix (red, blocks Generate), Nothing to issue, or Available after … (a part not
  built yet is shown, never hidden). Every item names the cause and links to the fix (employee
  profile, contact, run, T5 worksheet). A missing SIN is a "Check" (the slip prints `000 000 000`
  per CRA); a T5 recipient without SIN or BN is a "Fix".
- **CPP / EI review** (PIER-style, N-08-T07): expected vs deducted per employee from the edition in
  force, with the arithmetic; shortfalls flagged, "Mark as reviewed" needs a reason (audited).
- **Summary**: totals = Σ slips; for T4 the deductions reported (line 82) vs the remittances made
  from the remittance schedule (N-07, line 84) and the **difference** (balance owing or
  overpayment) — shown, never forced to zero.
- **Due date**: the last day of February after the tax year, moved to the next business day when it
  falls on a weekend (2026 slips: Mon Mar 1, 2027). More than 5 slips of a type: the e-file notice
  (Numo9 prepares the CRA XML and validates it against the year's schema; the client uploads it with
  Internet File Transfer — Numo9 never files).
- **Transmitter** (N-08-T04): transmitter number (`MM` + 6 digits, or the employer's own BN / trust
  account), transmitter type, and the technical contact (name, phone, email) are held in payroll
  settings and printed on the T619.
- **Amend / cancel** (N-08-T19): a change after generation makes an **amended (A)** slip with a
  required reason; a slip that should not exist is **cancelled (C)**; the original stays read-only;
  a new return XML holds only the amended / cancelled slips (and the amended Summary); employees'
  copies in self-service are replaced. History is never deleted (six-year retention).
- **Privacy**: SIN masked (`*** *** 286`) in grids, exports and the history; the full SIN appears
  only in the XML and the employee's own slip.

### N-08.1 Year-end hub

![Year-end hub](wireframes/n08-490-yearend-hub.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax year and status | Year picker; slip-year status chip in words (Open, Reviewed, Generated, Amended) |
| 2 | Stepper | Review → Generate & validate → Issue to employees; numbers + words |
| 3 | Due date and e-file | Due date with the weekend rule spelled out; > 5 slips of a type must be e-filed; Numo9 never files |
| 4 | Readiness cards | One per slip type: count, state chip (icon + word), link to the review grid; RL-1 "Available after N-04" |
| 5 | Needs attention | Red "Fix" items first, then amber "Check"; each with a fix link |
| 6 | Transmitter | Number, type and contact from payroll settings; Edit opens the settings panel |
| 7 | Downloads | XML per return and the employee PDFs, disabled with "after Generate" until generated |
| 8 | Generate | Disabled while a red item remains (the reason is named); validates every return against the year's CRA schema |

### N-08.2 Readiness cards and the CPP / EI review

![Readiness cards](wireframes/n08-491-readiness-cards.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Card states | Ready · *n* to check · *n* to fix · Nothing to issue · Available after … |
| 2 | CPP / EI review | Pensionable earnings, expected (edition figures), deducted, difference per employee and per province slip |
| 3 | Item drawer | The arithmetic, why it can happen, the run to open |
| 4 | Reviewed | "Mark as reviewed" with a reason (audited); the item stays in the history |

### N-08.3 Slip review grid and Summary

![Slip review grid](wireframes/n08-492-slip-review-grid.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Slip types | T4 · T4A · T5 · RL-1 tabs with counts; search by name or SIN last 3 |
| 2 | Grid | Main boxes per slip type (T4: 14, 16, 16A, 18, 22, 24, 26; T4A: 048, 020, 028…; T5: 13, 24–26, 10–12), status chip per slip |
| 3 | Two provinces | One row (slip) per province of employment |
| 4 | Totals | The totals row is the Summary — computed, never typed |
| 5 | Summary rail | Totals, remittances made (N-07) and the difference; export without the full SIN |

### N-08.4 Amend or cancel a filed slip

![Amendment flow](wireframes/n08-493-amendment-flow.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Changed boxes | Filed vs amended values; changed boxes highlighted (and named in text) |
| 2 | Report type | A — amended, or C — cancelled |
| 3 | What happens | New A slip, new return XML with report type A (amended slips + Summary), employee copy replaced; the client uploads it |
| 4 | History | Original → issued → amended → XML, with who, when and the reason; never deleted |
States covered: open (period not ended), due, overdue, paid, recalculated after payment (balance
owing), nothing to remit, no remitter profile (empty state), Pay from Numo9 disabled with its
reason, a due date rolled past a weekend or holiday, a year without a holiday calendar.

Rules fixed here (binding for N-07-T02 … T14):

- **Remitter profile** per RP program account (A-05 tax registrations): type regular (monthly),
  quarterly, accelerated threshold 1 or threshold 2, effective dates, the AMWA the CRA based it on;
  one profile in force per date; a type change starts on the first day of a remitting period of
  the new type (normally 1 January) and ends the previous profile the day before.
- **Periods and due dates are data** (`RemittanceRule`, seeded): regular — calendar month, due the
  15th of the next month; quarterly — calendar quarter, due the 15th of the month after it;
  threshold 1 — 1st–15th due the 25th, 16th–end due the 10th of the next month; threshold 2 —
  1st–7th, 8th–14th, 15th–21st, 22nd–end, due the 3rd working day after the period. A due date on a
  Saturday, Sunday or federal holiday (N-13 calendar, observed days included) moves to the next
  business day; without a calendar for the year only weekends move it and the date says so.
- **Amount** = Σ of the liability items (CPP, CPP2, EI — employee and employer — and income tax) of
  every posted run whose **pay date** is in the period, reversals included; Québec amounts (QPP,
  QPIP, Québec tax, HSF) are kept apart for the Revenu Québec remittance (N-07-T06, needs N-04).
  An off-cycle run posted into a period already paid adds to it: the amount is recalculated, the
  remittance is flagged "recalculated after payment" and goes back to due / overdue for the balance.
- **Status**: open (period not ended) → due (ended, balance to remit) → paid, or overdue after the
  due date; reminders 7, 3 and 1 days before the due date and an overdue notice, each once.
- **Payment**: "Pay from Numo9" stays visible but disabled — "available in Tax payments" (G-09,
  Phase 4). Until then a payment is recorded with its confirmation / reference, date and bank
  account: one payment journal Dr each liability / Cr the bank, on the payment date, recorded once
  per reference, audited. G-09 calls the same hook.

### N-07.1 Remittance calendar and list

![Remittance calendar and list](wireframes/n07-490-remittance-calendar.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Remitter profile | RP account and remitter type chips with the start date; "Change remitter type…" opens the profile history |
| 2 | Pay from Numo9 | Disabled, explained: "Available in Tax payments (Phase 4)"; Record payment… is the action until then |
| 3 | Today and pay dates | Today outlined; pay dates of runs shown so people see which runs feed which remittance |
| 4 | Due marker | Status chip with icon + word, period and amount on the due date (after the business-day roll) |
| 5 | Legend | Open, Due, Overdue, Paid — icon + word, never colour alone |
| 6 | List | Period, due date (with "rolled from …" when moved), amount, status; a row opens the PD7A summary |
| 7 | Rules | How due dates are set per remitter type; holiday roll and the "holidays not checked" note |
| 8 | Empty state | No remitter profile: "Set your remitter type to see remittance due dates." with the action |

### N-07.2 PD7A-style summary card and record payment

![PD7A-style summary card and record payment](wireframes/n07-491-pd7a-summary-card.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Status chip, due date and days left, RP account and remitter type |
| 2 | PD7A figures | Gross payroll of the period's runs (earnings + taxable benefits) and employees in the last pay period |
| 3 | Components | CPP, CPP2, EI (employee / employer) and income tax; total = remittance amount = Σ liability postings |
| 4 | Québec | QPP, QPIP and Québec tax are remitted to Revenu Québec separately (N-07-T06 seam) |
| 5 | Recalculated | "Check" when a run posted after payment changed the amount; balance still to remit |
| 6 | Pay panel | Pay from Numo9 disabled with the reason; Record payment… enabled for people allowed to |
| 7 | Bank account | Bank account paid from (F-01 accounts); the journal lines are previewed before recording |
| 8 | Record | Reference + date + bank required; recorded once per reference; audited with the person |

## M-06 · Employee self-service (web) (M-06-T01)

Phase 3, deliverable M-06 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, M-06 card; gap 51 —
expense claims and timesheets included and fed to payroll). Low-fidelity **mobile-first** frames
500–502 (three 360 px phone frames each; the same layouts stretch to a two-column grid from 768 px
and a centred 960 px column on desktop). Same conventions as above (yellow numbered markers, legend
under each frame, sample data continuing M-01: Maple & Pine Supply Co., Maya Chen, Ontario,
bi-weekly pay). The design is original: Xero has no Canadian payroll or employee self-service
(teardown §1, §7.2 — expenses and projects are paid add-ons), so nothing could be copied.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers. The usability test with five employees (SUS ≥ 80)
is M-06-T13.

States covered: home with every card filled, pending vacation and a "Check" notice; stubs list
filled and empty (new employee); stub view with earnings, deductions, totals, year to date and the
PDF action; leave balances with submitted / approved / rejected requests; claims draft / submitted /
approved / rejected (with the reason); a week of time with its total and Submit week; profile with
a pending direct-deposit change; the change form with the "when does it apply" explanation, with
and without HR approval; the first-login tour and the invitation-accepted step.

Rules fixed here (binding for M-06-T02 … T14):

- **Own records only.** Self-service lives in its own namespace, `/o/:org/me` on screen and
  `/api/v1/o/:org/me/…` in the API; every row is filtered by the signed-in person's worker (the
  explicit worker ↔ user link, `people.WorkerUser`) or, for claims and time entries, by the
  person themselves. Another worker's id answers 404, never 403. Someone with HR or payroll rights
  still uses the organisation screens for others; self-service never widens.
- **Several organisations.** One link per organisation; the org switcher in the top bar changes
  organisation, the self-service home of each shows that organisation's record only.
- **Home cards.** Latest pay (take-home, pay date, gross), Vacation balance (available days,
  pending), Documents (new slips, policies to acknowledge), Submit claim (camera first), Timesheet
  (week total). A card whose feature isn't in the organisation's package is hidden, never a 402.
- **Pay stubs and slips.** Stubs are the employee's lines of **posted** pay runs (voided runs never
  show); figures are the register's. Slips are the employee's current T4 / T4A (RL-1 when built)
  of generated years. N-05 adds the stub PDF and N-08 the slip issue; until then the PDF action is
  hidden.
- **Terminated employees** keep read access to stubs and slips for the organisation's configured
  period after the last day (default 90 days, M-04 rule); leave, claims, time and profile changes
  stop on the last day.
- **Leave, claims, timesheets** reuse the M-03 request modal, the E-04 claim editor and the J-02
  time entry form, scoped to the employee (no employee / claimant picker).
- **Profile changes.** Address, telephone and emergency contact apply at once and are audited
  (old → new). Direct deposit and TD1 need HR approval when the organisation's setting says so
  (default on); approved changes apply from the **next unprocessed pay run** — runs already
  calculated, approved or posted keep the old figures. Bank numbers are never shown back in full.
- **First login.** HR invites the employee from the worker record; accepting the invitation links
  the sign-in to that worker and opens self-service, where a four-step tour runs once (Skip or Done
  is remembered per person and organisation). Screens open in the employee's language (worker
  language EN / FR) unless the person chose another.

### M-06.1 Home, pay stubs and stub view

![Self-service home, pay stubs and stub view](wireframes/m06-500-self-service-home-pay.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Greeting | Preferred name; one plain-language line; organisation switcher in the top bar |
| 2 | Latest pay | Take-home pay first, pay date and gross; opens the stub |
| 3 | Vacation · Documents | Available vacation days with pending; new slips and policies to acknowledge |
| 4 | Claim · Timesheet | Camera-first claim shortcut; this week's hours and the due day |
| 5 | Notice | Amber "Check" from HR (TD1 reminder, change decided) — never blocking |
| 6 | Segmented control | Pay stubs / Tax slips (the employee's own slips only) |
| 7 | Stub rows | Pay date, run type and period, take-home; whole row is the target |
| 8 | Empty state | Explains when the first stub appears; another worker's id → 404 |
| 9 | Stub header | Take-home pay (net pay), period, run type |
| 10 | Lines | Earnings, deductions with statutory names, totals = register |
| 11 | PDF | Download (N-05); hidden until available; bank masked |

### M-06.2 Leave, claims and timesheets

![Self-service leave, claims and timesheets](wireframes/m06-501-self-service-leave-claims-time.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Balances | Per policy: available, balance, pending; the rule in words |
| 2 | Request time off | Full-width primary action; opens the M-03 request modal for yourself |
| 3 | Requests | Your requests with status chips (icon + word); cancel a submitted one |
| 4 | Request modal | Live preview, statutory holidays not counted, Review / Fix verdicts |
| 5 | Snap a receipt | Camera first: a draft claim with the photo attached |
| 6 | Claims | Your claims only; rejected ones show the reason and can be edited |
| 7 | Claim editor | E-04 editor without the claimant picker; receipt upload; mileage at the CRA rate |
| 8 | Week | Week navigator over your own time entries |
| 9 | Total | Week total vs target; Submit week sends drafts for approval |
| 10 | Entry form | J-02 entry form; approved hours reach the draft pay run (gap 51) |

### M-06.3 Profile, change requests, invitation and tour

![Self-service profile, change requests and first-login tour](wireframes/m06-502-self-service-profile-tour.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Immediate | Address and emergency contact saved at once, audited old → new |
| 2 | With approval | Direct deposit and TD1 go to HR when the organisation requires it |
| 3 | Pending | Masked numbers, sent date, when it applies; HR's decision notifies you |
| 4 | Bank fields | 3 / 5 / 7–12 digits validated as typed; never shown back in full |
| 5 | Void cheque | A-06 upload, virus-scanned; required when HR approval is on |
| 6 | When it applies | From the next unprocessed pay run; processed runs never change |
| 7 | Tour | Four steps, Skip / Next / Done; remembered per person and organisation |
| 8 | Accessibility | Focus trapped, Esc skips, the step is announced |
| 9 | Invitation | Accepting the invitation from the worker record links the sign-in and opens self-service |

## N-05 · Stubs & register (N-05-T01)

Phase 3, deliverable N-05 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-05 card and §3.1
principle 12, §3.3 "Pay stub viewer" and "Payroll register" rows; gaps 29, 42, 43). Low-fidelity
frames 500–502 for the pay stub on paper (PDF) and on a phone, the payroll officer's stub list and
viewer with versions, and the payroll register with its drill-down and tie-out. Same conventions as
above (yellow numbered markers, legend under each frame, sample data continuing N-02: Maple & Pine
Supply Co., Ontario, bi-weekly run 2026-25 for Nov 22 – Dec 5, 2026, pay date Friday Dec 11, 2026).
Xero has no Canadian payroll and prints US Letter with centimetre margins (teardown §1, §6.6–6.7), so
the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Sample figures are consistent across frames and with the N-02 run: Maya Chen, 68,000.00 a year ÷ 26
= 2,615.38, her 25th pay of 2026 (YTD = 25 × each amount); CPP 147.61, EI 42.63, federal tax 254.17,
Ontario tax 128.40 (income tax 382.57), RRSP 150.00 → deductions 722.81 and net 1,892.57; employer
CPP 147.61 + EI 1.4 × 42.63 = 59.68 → 207.29; group term life 18.40 (taxable benefit). Run totals:
gross 22,940.00, CPP 1,250.37, EI 373.92, income tax 4,120.55 (as N-02), RRSP 450.00 → deductions
6,194.84, net 16,745.16; employer 1,773.86 (EHT left out of this sample). Tie-out per account: CPP
payable 2 × 1,250.37 = 2,500.74, EI payable 373.92 + 523.49 = 897.41, income tax 4,120.55, other
deductions 450.00, net pay clearing 16,745.16, wages 22,940.00, employer contributions 1,773.86.

Rules fixed here (binding for N-05-T02 … T11):

- **One source of figures.** A stub is assembled from the posted pay-run line and its items — never
  recalculated: current amount per item, **year to date** per item (same employer, same tax year,
  runs posted or paid up to this run's pay date, this run included; voided runs and their reversals
  left out), net pay = the line's net to the cent. The register reads the same lines.
- **Stub content and order**: employer (legal / trading name, address), employee (display name,
  employee number, department, mailing address — never the SIN), pay period, pay date, province of
  employment; Earnings (hours × rate when the item has them) · Taxable benefits · Deductions
  (statutory first: CPP, CPP2, EI, QPP, QPP2, QPIP, federal tax, provincial / Québec tax; then the
  others) · Reimbursements · Net pay with the deposit account masked to its last four digits (or
  "Paid by cheque") · Employer contributions (optional per organisation, on by default) · Vacation
  balance after this pay (days / hours and dollars banked, M-03 ledger / N-13). Empty sections are
  left out.
- **Print**: Letter 8.5 × 11 in, 0.75 in margins, footer with the employer, the stub and "Page n of
  m"; the organisation's accent colour; EN or FR by the employee's language (every label a
  translation key, amounts and dates in the locale).
- **Mobile**: take-home pay first, sections collapse to their totals with YTD, tap to open; same
  data as the PDF; touch targets ≥ 44 px; usable at 320 px wide.
- **Generation**: only after posting, as one background job for the run (progress in the job tray,
  a failed stub listed with Retry; the run stays posted). Stubs are stored as files of the
  organisation (A-06 storage), one row per employee and version.
- **Re-issue** (after a correction): a new version (v2…) from the corrected figures, stamped
  "Re-issued — replaces version 1", who / when / why kept; the older version stays downloadable;
  self-service shows the current version.
- **Register**: rows = employees, grouped by department with subtotals (switchable), columns = the
  pay items present plus gross, deductions, net, employer and benefits, a grand total; one run or a
  pay-date range of posted runs; PDF / XLSX / CSV exports through the report engine (K-01).
- **Tie-out**: after posting, the register is summed per GL account (with the run's mapping) and
  compared with the posted payroll journal; equal → green "Ties to journal"; a difference → red
  "Fix before continuing" on the register and the run and an alert to owners and payroll naming the
  account and the amount.
- **Drill-down**: a register figure opens the employee's run line (items) and her lines of the
  payroll journal, with links to the line, the stub and the journal.

### N-05.1 Pay stub — print layout

![Pay stub print layout](wireframes/n05-500-stub-print.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Page | Letter 8.5 × 11 in; 0.75 in margins on every side (dashed guides) |
| 2 | Header | Employer name and address; "Pay stub" with the accent rule; run number and stub version |
| 3 | Employee / period | Display name, employee number, department, address; period, pay date, province of employment |
| 4 | Earnings | Item, hours, rate, current, year to date; gross pay total |
| 5 | Deductions | Statutory deductions first, then the others; totals current and YTD |
| 6 | Net pay | Take-home pay to the cent; deposit account masked (•••• 4521) or "Paid by cheque" |
| 7 | Employer / vacation | Employer contributions (not deducted) with YTD; vacation balance after this pay and dollars banked |
| 8 | Footer | Employer, stub, "Page n of m" in the bottom margin |

### N-05.2 Mobile stub and payroll stub viewer

![Mobile stub and payroll stub viewer](wireframes/n05-501-stub-mobile-viewer.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Run header | Posted chip, pay date, number of stubs, when they were generated |
| 2 | Stub list | Employee, net pay, version (re-issued shown as a chip), language; search; download all |
| 3 | Generation | Progress while the job runs; failed stubs with Retry; stubs exist only for posted runs |
| 4 | Viewer actions | Download PDF, Re-issue… (reason required), open the run line |
| 5 | Versions | Every version with who, when and why; older versions downloadable, never changed |
| 6 | Take-home pay | Net pay first, masked account |
| 7 | Sections | Gross, deductions, benefits, paid by employer — totals with YTD, tap to open items |
| 8 | Download | PDF of the current version; large touch targets |

### N-05.3 Payroll register, drill-down and tie-out

![Payroll register with drill-down](wireframes/n05-502-register-drilldown.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tie-out chip | Green "Ties to journal" or red "Fix before continuing" with the accounts that differ |
| 2 | Parameters and exports | One run or a range of pay dates (posted runs), department filter, group by department; PDF / XLSX / CSV |
| 3 | Figure | Every amount opens the drill-down |
| 4 | Subtotals and total | Per department and for the selection; totals = Σ rows |
| 5 | Drill-down | The employee's run line (items) and her journal lines; links to the line, the stub and the journal |
| 6 | Tie-out table | Register vs journal per GL account with the difference; checked after posting, rerun on demand |

## N-10 · Practice payroll (N-10-T01)

Phase 3, deliverable N-10 (`docs/phase_plans/Phase_3_People_HR_and_Payroll.md`, N-10 card: practice
"Payroll" view, V-04 tile, "on behalf of practice X", org-level approval limits, SIN only when the
organisation grants it). Low-fidelity frames 510–512: the practice's payroll overview, the practice
home tile with its drill-down and the organisation context the run button opens, and the
organisation's own setting of what the practice's payroll specialists may do. Same conventions as
above (yellow numbered markers, legend under each frame). Sample data: Northfield CPA LLP (a
practice), Priya Nair (practice payroll specialist), five client organisations; today is Sunday
Dec 6, 2026 (Harbour Café's weekly pay date Fri Dec 4 is 2 days late; Maple & Pine's bi-weekly run
2026-25 pays Fri Dec 11; Birch Holdings' semi-monthly period Dec 1–15 pays Tue Dec 15; Lakeshore
Dental's monthly pay date is Thu Dec 31; Cedar Ridge has no pay schedule). November remittances are
due Tue Dec 15, 2026 (CRA regular remitters: the 15th of the following month). Xero has no practice
payroll for Canadian clients, so the design is original.

## G-09 · Tax Payments (G-09-T02)

Phase 4, deliverable G-09 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
G-09 card; flows F1 / F2 of §3.4, microcopy §3.5; rules in
[the accounting rules note](../specs/tax-payments-accounting-rules.md)). Low-fidelity frames
520–523: the Tax Payments list with its tabs and obligation cards grouped by due date, the
pre-flight checklist with the review screen and the assisted route panel, the payment detail with
its status timeline and the receipt, and the portal variant with the "Taxes due" widget. Same
conventions as above (yellow numbered markers, legend under each frame; sample data continuing
N-07: Maple & Pine Supply Co., Ontario, RT / RP / RC 123456782, QST 1234567890 TQ 0001). Xero
has no tax payment at all (decision 10, beyond-Xero), so the design is original.

## O-01 · Service catalog (O-01-T01)

Phase 4, deliverable O-01 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-01 card, §3.1 principles 8–12, §3.3 "Services list & editor" row; gap 51). Low-fidelity frames
600–602 for the practice's services list, the editor drawer with its "Client sees" preview, the
empty state with the starter set and the client card states. Same conventions as above (yellow
numbered markers, legend under each frame). Sample practice: Lakeview CPA (Ontario, HST 13 %).
Xero's ledger app has no practice service catalogue (teardown §7), so the design is original.

## P-01 · Stripe connection (P-01-T01 … P-01-T02)

Phase 4, deliverable P-01 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
P-01 card, §3.1 principles 2–4, 11 and 13, §3.3 "Online payments settings", §3.5 microcopy; gaps 5
and 6; [ADR-0020](../adr/0020-stripe-connect-topology.md)). Low-fidelity frames 600–603 for
Settings ▸ Payments (connect, verify, active with methods, mapping and disconnect) and the
online-payments status card in its five states. Same conventions as above (yellow numbered markers,
legend under each frame, sample organisation Maple & Pine Supply Co., Ontario). Xero's
"Online payments" card failed with "Unable to load – Refresh" and no reason (teardown §2.1), and
its payment settings are paywalled behind a generic banner (§2.2): the design here is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for N-10-T02 … T09):

- **Assigned organisations only.** The list, the tile and every count read the organisations the
  person reaches through the practice (assigned directly or through a group; practice admins: every
  organisation the practice serves) where they hold `payroll.runs.view`; an unassigned or revoked
  organisation never appears, and its pages answer 404 on the next request.
- **Due.** An organisation is *due* when a schedule's pay date falls within 14 days and its regular
  run isn't posted, or a past pay date has no posted run (*overdue*); *remittance due* when a
  remittance is overdue or due within 14 days (N-07). The tile counts organisations, each once.
- **Status order**: overdue → awaiting approval → due soonest → upcoming → no pay schedule.
- **Run button.** "Run payroll" opens `/o/<org>/payroll/runs/new` with the due schedule and period
  pre-selected; an existing run opens `/o/<org>/payroll/runs/<id>`. The organisation shell (name
  and switcher) shows which organisation is active — no banner.
- **Attribution.** Every write by someone acting through a practice is recorded with the practice:
  the audit log shows "Name (email) — on behalf of <practice>", the approval history a chip
  "on behalf of <practice>". Organisation members act as themselves.
- **Practice payroll access** (per organisation, owners and admins only): payroll specialists get
  the payroll and HR permission set by default *except* approving pay runs (the owner approves
  unless the organisation delegates it) and revealing the full SIN (off unless granted); any other
  item can be withheld. Approval limits (A-03) apply to the specialist like to anyone; changes apply
  on the next request (permissions are never cached across requests).

### N-10.1 Practice payroll overview

![Practice payroll overview](wireframes/n10-510-practice-payroll-overview.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Practice "Payroll" page, `/p/<practice>/payroll`; today's date; the person and role |
| 2 | Figures | Payroll due in 14 days, overdue, awaiting approval, remittances due — each filters the list |
| 3 | Filters and search | All / Due / Overdue / Remittances due / No pay schedule with counts; search by organisation name |
| 4 | Status | Overdue (red, icon + word), awaiting approval, due in n days, upcoming, no pay schedule (dashed) |
| 5 | Remittance due | The next unpaid remittance due within 14 days or overdue, with its amount |
| 6 | Action | Run payroll (due period pre-selected), Continue / Open run, Set up a pay schedule — always in the organisation |
| 7 | What opens | The organisation's own wizard; no banner; actions logged on behalf of the practice |
| 8 | Empty state | Explains assignment; Open directory |

### N-10.2 Practice home tile, drill-down and the launched organisation

![Payroll due tile, drill-down and organisation context](wireframes/n10-511-dashboard-tile-org-context.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tile | "Payroll due / remittances due": organisations counted once; sub-line with both counts; Open payroll |
| 2 | Tile rules | Same due rules as the payroll page; shown to people with payroll access; own error with Try again |
| 3 | Drill-down | The practice payroll page filtered on due — exactly the organisations the tile counts |
| 4 | Launched organisation | Pay-run wizard step 1 in the chosen organisation, period pre-selected; organisation named in the shell |
| 5 | Approval history | Each step by practice staff with "on behalf of <practice>"; the owner (limit 50,000.00) approves |
| 6 | Audit log | Actor "Name (email) — on behalf of <practice>"; organisation members without it |

### N-10.3 Practice payroll access (organisation setting)

![Practice payroll access](wireframes/n10-512-practice-payroll-access.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Practice | The practice serving the organisation and its payroll specialists (directly or through groups) |
| 2 | Off by default | Approve pay runs and reveal the full SIN: off until the organisation grants them |
| 3 | Allowed | One switch per group of permissions; withholding one removes those permissions from specialists here |
| 4 | Save | Effective on the next request; the change is an audit event |
| 5 | Approval limits | Delegated approval still needs a pay-run limit (role or person); preparer never approves |
| 6 | Who can change | Organisation owners and admins; practice staff read-only |

## W-01 · Developers settings and developer portal (W-01-T02)

Phase 4, deliverable W-01 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
W-01 card, §3.3 "Developers settings" and "Developer portal" rows, flow F7; gaps 48, 50; [EXTRA]
E9 sandbox and E10 delivery dashboard). Low-fidelity frames 900–903 for Settings › Developers (API
keys, OAuth apps, webhooks, request log, sandbox) and the public developer portal `/developers`.
Same conventions as above (yellow numbered markers, legend under each frame, sample organisation
Maple & Pine Supply Co. on the Essentials package — no Payroll, so the Payroll scope shows its
gate). Xero's developer portal is a separate closed partner programme (teardown §6.16); the
design is original and follows ADR-0019.

**Sign-off: pending — review with project lead.** No Figma access was available for this task
(W-01-T02); the SVG frames import into Figma as editable layers.

Rules fixed here (binding for W-01-T28 and T32):

- **Scopes are products.** The scope picker groups scopes by product (Accounting, Inventory, Tax,
  Payroll, Finance, Files, Webhooks), read / write side by side; a product that is not in the
  organisation's package is shown disabled with "Not in your package (<package>) — compare
  packages →" (no silent hiding, gap 6/14); the API answers 402 for it anyway.
- **Secrets are shown once.** A new API key or OAuth client secret appears once in a yellow panel
  with Copy and a curl quick start using it; afterwards only the prefix (`n9_live_7Hq2kd9P…`) is
  visible. Webhook signing secrets can be revealed by managers (audited) and rotated.
- **Revocation and deletion use typed confirmation**, never an undo toast (§3.1 principle 8): the
  destructive button turns on only when the typed name matches.
- **Webhook health is explicit**: Active / Disabled chips, a red panel naming the disabled
  endpoint with the plan's microcopy and "Re-enable…" (resends the last 72 h); the delivery log
  lists every attempt (attempt number, status or timeout, latency) with the request headers and
  body and the first 2 kB of the response; "Redeliver" keeps the event id.
- **Request log** keeps 30 days, no bodies; filters by credential, status class, method, path,
  request id; status codes explained in one line (402 / 412 / 429).
- **Sandbox**: one click creates a private copy of the demo company; test keys work only there.
- **Developer portal**: top navigation Quick start · Authentication · Webhooks · API reference
  (rendered from the OpenAPI 3.1 document) · Changelog · Deprecation policy; quick starts in
  curl / Python / JavaScript tabs.

### W-01.1 API keys — list, create, reveal once, revoke

![API keys](wireframes/w01-900-developers-api-keys.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | API keys · OAuth apps · Webhooks · Request log · Sandbox (Settings › Developers, permission `settings.developers.view` / `.manage`) |
| 2 | Key list | Name, prefix only, scopes as products, mode, last used (request log), created by and when; revoked keys stay listed, greyed |
| 3 | Scope picker | Grouped by product; products outside the package disabled with the gate text and a link to compare packages |
| 4 | Reveal once | The full key once, Copy, the curl quick start; "we store only a fingerprint" |
| 5 | Revoke | Typed confirmation of the key's name; immediate (next call 401); never undoable |

### W-01.2 OAuth apps and consent

![OAuth apps and consent](wireframes/w01-901-oauth-apps-consent.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | App list | App, client id, grant, scopes, created; edit, delete with typed confirmation |
| 2 | Grant type | Authorisation code + PKCE (acts for the person signing in) or client credentials (the organisation's own server) |
| 3 | Redirect URIs and scopes | HTTPS or a custom scheme for mobile; scopes limited to the package's products; PKCE S256 required; refresh tokens rotate |
| 4 | Consent screen | App name, organisation, what it may do in product words; "only what you yourself are allowed to do"; Allow / Cancel |

### W-01.3 Webhooks

![Webhooks](wireframes/w01-902-webhooks.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Disabled endpoint | After 3 days of failures: the plan's message, owners notified, Re-enable… resends the last 72 h |
| 2 | Events | The v1 event catalogue as checkboxes |
| 3 | Secret | Masked, reveal (audited), rotate with a 24 h window where both secrets sign |
| 4 | Test event | Sends `webhook.test` at once and shows the outcome inline |
| 5 | Delivery log | Every attempt with status / timeout and latency; Redeliver keeps the event id |
| 6 | Attempt detail | Request headers (signature, event id) and body; the first 2 kB of the response; the backoff schedule |

### W-01.4 Request log, sandbox and developer portal

![Request log and developer portal](wireframes/w01-903-request-log-portal.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Filters | Credential, status class, method, path, request id |
| 2 | Log rows | Time, method, path, status, latency, credential, request id (30 days, no bodies) |
| 3 | Sandbox | Create my sandbox (demo seed, < 10 s); test keys only there |
| 4 | Quick start | curl / Python / JavaScript tabs with a working first call |
| 5 | Reference | Rendered from the generated OpenAPI 3.1 document incl. webhook payloads |

### G-09.1 Tax payments — obligations by due date

![Tax payments list](wireframes/g09-520-tax-payments-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Route chip | The organisation's route (provider / bank file / assisted only) from Settings ▸ Tax payment route; the assisted route is always available |
| 2 | Tabs | Owing / Scheduled / In progress / Paid with counts; status chips use the one vocabulary (§3.1-3) |
| 3 | Filters and total | Type, registration, status; total owing = Σ balances of the filtered obligations |
| 4 | Obligation card | Type and period, program account, components (payroll: CPP, EI, income tax), amount and due date; the button names the amount; checkbox for bulk schedule; `p` pays the selected one |
| 5 | Return not filed | A grey chip and a pre-flight warning — never a block |
| 6 | Refund expected | A negative net tax is shown as "refund expected", never payable |
| 7 | Empty state | Positive message naming the next deadline |

### G-09.2 Pre-flight, review and the assisted route

![Pre-flight checklist, review and assisted route](wireframes/g09-521-preflight-review-assisted.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Pre-flight | Program account valid, return filed, period open, source ledger balance, approval limit, provider health — warnings in plain words (§3.5), the pay button stays available |
| 2 | Review | Payee, program account, period, amount (≤ balance; part payments allowed), source account, payment date (today or the due date), route and fee behind "How this payment is sent" |
| 3 | Posting preview | The journal that will post on confirmation (Dr liability / Cr bank) |
| 4 | Pay button | "Pay $1,234.56 to CRA"; disables on click; a second click shows the payment already started (idempotency key) |
| 5 | Assisted route | Copy buttons for BN, program account, period end and amount; deep link opens CRA My Payment / Revenu Québec in a new tab; "I've paid — record it" posts the same journal; duplicate detection within 7 days |
| 6 | Live status | aria-live region: Initiated → Submitted → Confirmed with the confirmation number; provider-down message offers the assisted route |

### G-09.3 Payment detail, status timeline and receipt

![Payment detail with timeline and receipt](wireframes/g09-522-payment-detail-receipt.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Status chip, confirmation number, payment date and account; receipt download; journal link |
| 2 | Timeline | Every `TaxPaymentEvent` with who and when: initiated, submitted (provider reference), confirmed, posted, period marked paid |
| 3 | Receipt | Letter, 0.75 in margins; obligation, period, program account, amount, route, confirmation, journal; stored in Documents with the tax period |
| 4 | Actions by status | Cancel while scheduled / initiated (submitted if the provider allows); retry or the assisted route after a failure; no cancel once confirmed |

### G-09.4 Portal — what needs you and taxes due (360–390 px)

![Portal taxes due](wireframes/g09-523-portal-taxes-due.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Portal home | "What needs you" first (task-first portal, §3.1-5) |
| 2 | Approval card | A payment over the preparer's A-03 limit waits for the owner: "Approve & pay" — the approver is never the initiator |
| 3 | Taxes due | Obligations with amount and due date; refunds expected shown, never payable |
| 4 | Dashboard widget | "Taxes due" total equals the Owing tab total |

### G-09 usability script (§3.6 — run with 5 participants before the screens ship)

1. *"Pay this quarter's GST/HST from Numo9."* Success: the right period paid, ≤ 4 clicks, median
   < 60 s, 0 wrong-period payments (target ≥ 4 / 5 unaided). Observe: do they read the pre-flight
   warnings; do they find the amount on the button.
2. *"You already paid November's source deductions in your bank — record it."* Success: the
   assisted / record path found, the duplicate warning understood.
3. *"The provider is down today and the payment is due."* Success: they reach the assisted route
   from the error message.
4. *"Your accountant prepared a payment you need to approve."* (portal, phone) Success: approval in
   ≤ 2 taps; they can say what will be paid and from which account.
5. Debrief: one thing that worried you before pressing Pay; words that were unclear (French
   session: "versement", "acomptes provisionnels").
UNDERSTAND note (O-01):

- **Who:** practice admins define services (`practice.services.manage`); every practice member
  sees them (`practice.services.view`); organisation owners see the portal-visible ones as cards
  (O-05 / P-03).
- **What exists:** practices, members, assignments (A-01), roles (A-03), audit (A-04), tax codes
  per organisation with effective-dated versions (G-01) — but no practice-level record base, no
  practice context and no notion of the practice's own books.
- **Inputs:** name, code, description, category, billing type (one-off, monthly, quarterly,
  annual, per unit + unit label), sales tax code key, portal-visible flag, deliverables checklist,
  dated prices (CAD, ≥ 0.00, two decimals).
- **Outputs:** the catalogue (list, search, category filter), `price_on(date)`, audit diffs of
  every service and price change, the client card.
- **Rules:** a service belongs to one practice (other practices: 404); the tax code is a *sales*
  code in force today in the practice's billing organisation — a practice whose billing
  organisation has no GST/HST (RT) registration gets `sales.out_of_scope` with a warning; prices
  never overlap (database exclusion constraint) and a price change is a new dated row, so open
  engagements keep theirs; archived services can't be bought but stay on engagements; a service
  used by an engagement can't be deleted (archive instead); duplicate names warn, never block.
- **States:** empty (starter set offer), loading, error with retry, archived toggle, gated never
  (the Practice set is free — gap 51).

Rules fixed here (binding for O-01-T02 … T17):

- **List** columns: service (name + code), category, billing, price today, next price ("$375.00
  from 2027-01-01"), tax code, Client sees chip (Portal / Internal only), row menu. Search (`/`)
  over name, code and description; category filter; "Show archived" toggle with the count.
- **Editor** is a drawer (`N` opens a new one, `Esc` closes): name, code, description, category,
  billing type, unit label (per-unit only), tax code picker limited to sales codes in force today,
  price schedule (current price + future prices; past rows read-only), deliverables checklist
  (kind task / document / review, label, due offset in days; reorder), portal-visible switch.
- **Client sees** preview beside the form is the same component as the portal shop card (P-03):
  name, practice, description, price per billing period and "+ HST" when taxable, Buy.
- **Archive** is undoable (toast with Undo); **delete** of a used service is refused with the
  number of engagements and an Archive button; money is never involved, so no typed confirmation.
- **Starter set** adds five Canadian practice services (Monthly bookkeeping, GST/HST return, T2
  year-end package, Payroll run, T4 / T4A slips) with sample prices; adding it again creates none.

### O-01.1 Services list

![Practice services list](wireframes/o01-600-services-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | New service | Opens the editor drawer; shortcut `N`; "Add starter set" beside it |
| 2 | Search | `/` focuses it; matches name, code and description |
| 3 | Filters | Category filter; "Show archived" with the number hidden |
| 4 | Client sees | Portal (clients can buy it) or Internal only |
| 5 | Next price | The next dated price and its start; "—" when none is scheduled |
| 6 | Row menu | Edit, duplicate, archive (undo), delete |
| 7 | Delete refused | A used service names how many engagements use it and offers Archive |
| 8 | Undo toast | Archive is undone from the toast |

### O-01.2 Service editor and client preview

![Service editor drawer with client preview](wireframes/o01-601-service-editor.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Name and code | Required name (a duplicate warns), code unique in the practice (suggested) |
| 2 | Category and billing | One-off, monthly, quarterly, annual or per unit (unit label required) |
| 3 | Tax code | Sales codes in force today in the practice's billing organisation only |
| 4 | Price schedule | Dated prices, never overlapping; a future price shows "from <date>" |
| 5 | Deliverables | Ordered task / document / review items with a due offset; drive O-02/O-03/O-06 |
| 6 | Portal-visible | Off = internal only (never offered in the portal) |
| 7 | Client sees | The portal card itself, updated as the form changes |
| 8 | Not registered | No GST/HST registration: tax code forced to out of scope, warning shown |

### O-01.3 Empty state, starter set and client card states

![Services empty state and card states](wireframes/o01-602-services-empty-and-card.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Empty state | "Add your first service" with what services are for |
| 2 | Actions | New service, or add the starter set (5) in one click |
| 3 | Starter set | Five Canadian services with sample prices; idempotent |
| 4 | Card states | Buyable card; archived card can't be bought |
| 5 | Loading / error | Skeleton rows; error with Retry |
| 6 | Keyboard | `N`, `/`, `Esc`; global search "services" opens the list |

## O-02 · Engagements (O-02-T01)

Phase 4, deliverable O-02 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-02 card, §3.1 principles 2–9, §3.3 "Engagements board/list" and "Engagement detail" rows, flow
F5; gap 51). Low-fidelity frames 610–613 for the board, the list with saved views, the detail page
with its activity timeline and the letter with click-to-sign. Same conventions as above. Sample
data continues O-01 (Lakeview CPA, Ontario; client Maple & Pine Supply Co.). Xero's practice tools
live outside the ledger (teardown §7), so the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task.

UNDERSTAND note (O-02):

- **Who:** practice staff assigned to an organisation create and move its engagements
  (`practice.engagements.manage`), every practice member sees the ones of organisations they may
  access (`practice.engagements.view`); billing needs `practice.engagements.bill`; the
  organisation's **Owner** signs the letter.
- **What exists:** O-01 services with dated prices and deliverables; assignments and group access
  (A-01 / V-02); A-06 documents; A-07 email templates; A-08 jobs and the outbox; A-10 PDF pipeline;
  D-03a draft invoices in an organisation's books; the practice's billing organisation (O-01-T02).
- **Rules:** statuses `proposed → awaiting_signature → engaged → in_progress → in_review →
  completed → billed` (+ `cancelled`), only along the allowed transitions, each written once to an
  append-only table with actor, time and reason; a signed letter never changes (a new version needs
  a new signature, and re-issuing withdraws the pending one); lines snapshot the service's price
  on the engagement date (an override needs a reason); recurring services make one engagement per
  period (idempotent key `org:service:period`); billing creates one invoice in the practice's
  billing organisation and never a second.

Rules fixed here (binding for O-02-T02 … T19):

- **Board** columns are the seven statuses with WIP counts; a card shows organisation, services,
  due date and owner initials. Dragging or `→` moves a card only to an allowed next status;
  disallowed columns dim with the reason; `j/k` move between cards, Enter opens, `g e` opens the
  board from anywhere in the practice.
- **List** with filters organisation, group, service, status, staff, due; saved views are personal
  and stored on the server.
- **Detail** tabs: Overview (lines with snapshot prices, period, billing), Letter & signature
  (PDF preview, signature state, re-issue), Tasks (queued from the checklist until O-06), Requests
  (O-03), Billing (invoice link), Activity (the transitions and audit events, newest first).
- **Signature** is click-to-sign with evidence: signer, time, IP, browser, the letter's SHA-256
  and the consent text, on a certificate PDF; an altered letter fails verification.
- **Cancel** needs a reason; cancelling a billed engagement first asks for the credit-note
  decision (D-06).

### O-02.1 Board

![Engagements board](wireframes/o02-610-engagements-board.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | View switch | Board or list; New engagement |
| 2 | Filters | Organisation, group, service, staff (default: me), due |
| 3 | Card | Organisation, service(s), due date, owner; focus ring for keyboard moves |
| 4 | Disallowed column | Dimmed while dragging with the reason ("Not allowed from In progress") |
| 5 | Keyboard | `j/k`, `→`, Enter, `g e` |

### O-02.2 List and saved views

![Engagements list](wireframes/o02-611-engagements-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Saved view | The person's views; Save view stores filters, columns and sort |
| 2 | Filters | Organisation, group, service, status (several), staff, due before |
| 3 | Rows | Number, organisation, services, status chip, owner, due, amount, billed |
| 4 | Personal | Views are server-side per person; empty filtered state |

### O-02.3 Detail and activity

![Engagement detail](wireframes/o02-612-engagement-detail.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header actions | Next allowed status; Cancel… with a reason |
| 2 | Tabs | Overview, Letter & signature, Tasks, Requests, Billing, Activity |
| 3 | Activity | Every transition with who, when and why, newest first |
| 4 | Overview | Lines at their snapshot price, period, billing link, queued tasks |

### O-02.4 Letter and click-to-sign

![Engagement letter and signature](wireframes/o02-613-letter-signature.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Letter | PDF from the practice's template, version and SHA-256; stored in the client's Documents |
| 2 | Signature state | Awaiting signature / signed; only an Owner signs |
| 3 | Consent | Checkbox with the consent text; signing records the evidence |
| 4 | Re-issue | A new version withdraws the pending signature; a signed letter is locked |
| 5 | Certificate | Signer, time, IP, browser, fingerprint; verification detects an altered PDF |

## O-04 · Deadline calendar (O-04-T01)

Phase 4, deliverable O-04 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-04 card; gap #4 deadlines on the dashboard, V-04). Low-fidelity frames 630–633 for the month view
with its filter bar and legend, the agenda (default) and week views, the side panel with its actions
and risk badge [EXTRA E3] and the iCal link [EXTRA E4], and the organisation mini-calendar widget of
the dashboard (K-05) and the client portal (O-05). Same conventions as above. Sample data continues
O-01 / O-02 (Lakeview CPA, Ontario; clients Maple & Pine Supply Co., Northwind Ltd, Birch Dental,
Lac-Brome Inc.). Xero has no deadline calendar in the ledger (card "current behaviour"), so the
design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task.

UNDERSTAND note (O-04):

- **Who:** practice staff see the deadlines of the organisations they may access (A-01 / V-02:
  admins every served client, staff their assigned ones and their groups'); an organisation's
  people see their own on the dashboard (K-05) and later in the portal (O-05).
- **What exists:** G-03a filing periods with return and payment due dates (stub periods, cycle
  switches), G-03b stop / restart, N-07 remitter profiles, periods and remittances (accelerated
  threshold 1 and 2), G-08 confirmed corporate computations (balance due, next year's instalments),
  N-08 slip years and filings, O-02 engagement due dates, G-09 tax obligations and their "paid"
  seam (`PAID_HOOKS`), the N-13 statutory holiday tables (`numo9.holidays`, federal and provincial),
  the K-05 deadlines widget.
- **Rules:** due 23:59 in the organisation's time zone; a weekend or holiday rolls to the next
  business day (configurable rule table); derived entries are read-only (only custom entries can
  be edited); regeneration never duplicates (natural key `org:type:registration:period`);
  statuses upcoming / due soon / overdue / filed / paid.

Rules fixed here (binding for O-04-T02 … T17):

- **Views:** agenda (default, densest), week and month; `←` / `→` previous / next period, `t`
  today, `m` / `w` / `a` switch view; Enter opens the focused deadline, Esc closes the panel.
- **Filter bar:** organisation, group, staff (default: everyone the person may see), type, status;
  the range follows the view.
- **Type** is shown by colour **and** icon (never colour alone): GST/HST ◆, QST ◇, payroll
  remittance ●, corporate tax ▲, slips ■, engagement ★, custom ✎; a legend sits under the grid.
- **Risk badge** [E3]: *At risk* when overdue, or due within 7 days while the work is not started
  (return not prepared / no payment scheduled); the panel lists the reasons.
- **Side panel:** organisation, registration and period, due date and time zone, the date before
  the roll and why, amount when known, status, source; actions *Open return*, *Pay* (G-09, unpaid
  payment types only) and *Open engagement*, each only when it applies.
- **iCal** [E4]: one read-only, revocable feed per staff member, only their assigned organisations;
  a revoked link answers 404.
- **Mini-calendar:** month grid with type icons on the days, the next rows below (the same rows as
  the list), a link to the full list; days with deadlines are keyboard-operable buttons.

### O-04.1 Month view, filter bar and legend

![Deadline calendar — month](wireframes/o04-630-deadline-calendar-month.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Navigation and views | ← Today → and the period; Agenda / Week / Month (`a`, `w`, `m`) |
| 2 | Filters | Organisation, group, staff, type, status |
| 3 | Day cell | Chips with type colour and icon; today outlined; weekends shaded |
| 4 | Risk badge | *At risk* on the day and the entry |
| 5 | Legend | Every type with colour and icon |
| 6 | Keyboard | `←` `→` `t` `m` `w` `a`, Enter, Esc |

### O-04.2 Agenda (default) and week

![Deadline calendar — agenda and week](wireframes/o04-631-deadline-agenda-week.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Views | Agenda is the default |
| 2 | Overdue group | Overdue entries first, with days late |
| 3 | Rows | Type chip, organisation and deadline, amount when known, status / risk badge |
| 4 | Scope | Unassigned organisations vanish on the next request; nothing after a stop date |
| 5 | Week | Seven day columns, weekends shaded |
| 6 | States | Empty, loading, error with retry; due 23:59 organisation time |

### O-04.3 Side panel, actions and risk

![Deadline side panel](wireframes/o04-632-deadline-side-panel.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Type, organisation, registration and period |
| 2 | Facts | Due (time zone), rolled-from date and reason, amount, status, source, staff |
| 3 | Risk [E3] | Badge and reasons |
| 4 | Actions | Open return, Pay → G-09, Open engagement (each only when it applies) |
| 5 | Custom entry | Only custom entries are editable |
| 6 | iCal [E4] | Personal read-only feed; revoke replaces the link (old one 404) |

### O-04.4 Mini-calendar widget (K-05, O-05)

![Deadlines mini-calendar widget](wireframes/o04-633-mini-calendar-widget.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Month and ‹ › |
| 2 | Grid | Type icons on the days; days with deadlines are buttons |
| 3 | List | The next rows — the same rows as the deadlines list |
| 4 | Portal | The same exported component on the O-05 home |

## O-06 · Staff task board (O-06-T01)

Phase 4, deliverable O-06 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-06 card). Low-fidelity frames 650–653 for the board with its columns and WIP counts, the list
with quick-add and natural due dates, the bulk reassign preview and per-row result (the V-03
pattern) and the task panel with its checklist and source link, plus the workload widget of the
practice home (V-04). Same conventions as above. Sample data continues O-01 … O-04 (Lakeview CPA,
Ontario; clients Maple & Pine Supply Co., Northwind Ltd, Birch Dental, Lac-Brome Inc.; staff Sam
Martin, Ana Kowalski, Kim Tran, Lee Roy). Xero's home "Tasks" widget is a plain list without
organisation or staff dimension (card "current behaviour"), so the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task.

UNDERSTAND note (O-06):

- **Who:** practice staff work their own tasks ("My tasks", the default view); practice admins
  and leads also look across staff (filter by staff, organisation, group) and rebalance work with
  bulk reassign; the practice home shows each member's workload.
- **What exists:** O-02 engagements and the `engagement.engaged` event with the services'
  deliverables (`events.ENGAGED_HOOKS`, O-02-T08: one item per `task` / `review` deliverable with
  its due date); O-04 deadlines (natural key, status upcoming / due soon / overdue / filed / paid,
  G-09 `PAID_HOOKS`); O-03 document requests whose uploaded items wait for review; the A-01 access
  resolver (direct assignment, groups V-02, practice admins); the V-03 bulk preview → confirm →
  per-row outcome pattern; the V-04 workload widget (open tasks 0 until now); A-09 global search
  and keyboard help.
- **Rules:** a task belongs to a practice and optionally an organisation; the assignee must be
  able to access that organisation; generated tasks are idempotent per source; completing a source
  (deadline filed / paid, engagement completed, request reviewed) completes linked tasks when the
  practice's rule is on; losing access flags the task "needs reassignment"; a deleted source
  leaves its snapshot label on the task.

Rules fixed here (binding for O-06-T02 … T13):

- **Columns / statuses:** To do, Doing, Waiting on client, Done; each column shows its count; a
  WIP limit (Doing) is shown as `n / WIP m` and over the limit is said in text, not colour alone.
- **Keyboard:** `n` new task (focuses quick-add), `j` / `k` next / previous task, `x` toggle
  done, `←` / `→` move the focused card to the previous / next column (keyboard-only move), Enter
  opens the panel, Esc closes it, `b` / `l` board / list; ignored while typing or in a dialog. The
  keys are listed in the A-09 keyboard help.
- **Quick-add:** the due date is read from the text ("fri", "tomorrow", "in 3 days",
  "2026-11-14", "14 nov") in the organisation's time zone (else the practice's), shown before
  Enter, and removed from the title.
- **Assignee:** only practice members who can access the task's organisation are offered; a task
  whose assignee loses access shows "Needs reassignment" and keeps its other data.
- **Source:** a chip names the source (engagement deliverable, deadline, document request,
  manual) and links to it; a deleted source keeps its snapshot label, without a link.
- **Bulk reassign:** select rows (Shift-click range); preview lists change / no change / skipped
  (with the reason) for the whole selection before anything is written; the result has one line
  per task; one failure never rolls back the others; each change is audited.
- **Workload:** per active staff member, open tasks and overdue tasks (overdue also as a number);
  "View tasks" opens the list filtered by that member — the same count.

### O-06.1 Board — columns, WIP counts, keyboard move

![Task board](wireframes/o06-650-task-board.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Views | Board / List; "My tasks" is the default |
| 2 | Filters | Staff, organisation, group, status, due, source, needs reassignment |
| 3 | Column | To do / Doing / Waiting on client / Done with its count |
| 4 | WIP | `n / WIP m`, amber at the limit, "over limit" text above it |
| 5 | Focused card | `j` / `k` focus, `←` / `→` move column, `x` done |
| 6 | Card | Title, organisation, due, source chip, assignee initials, flags |

### O-06.2 List and quick-add

![Task list and quick-add](wireframes/o06-651-task-list-quick-add.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Views | Board / List; My tasks default |
| 2 | Filters | As on the board, kept in the URL |
| 3 | Quick-add | Natural due date previewed in the organisation's time zone |
| 4 | Selection | Checkbox, Shift-click range, `x` done, `j` / `k` focus |
| 5 | Source | Link to the source, or its snapshot label when deleted |
| 6 | Lost access | "Needs reassignment" with the assignee cleared |
| 7 | Bulk bar | Reassign (preview → result), Mark done |

### O-06.3 Bulk reassign — preview and result

![Bulk reassign](wireframes/o06-652-bulk-reassign.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Assignee | Practice members (suspended excluded) |
| 2 | Counts | Change / no change / skipped for the whole selection |
| 3 | Skipped | Says why: no access, done, not found |
| 4 | Result | One line per task, written per row, audited |
| 5 | Close | Reloads the list; focus back to the bulk bar |

### O-06.4 Task panel and workload widget

![Task panel and workload](wireframes/o06-653-task-panel-workload.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Title, organisation, status and priority |
| 2 | Facts | Assignee (with access only), due and time zone, source, auto-complete rule |
| 3 | Checklist | Items with done state; progress on the card |
| 4 | Workload (V-04) | Open and overdue per member; "View tasks" opens the filtered list |

## Q-01 · Public website (Q-01-T03)

Phase 4, deliverable Q-01 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
§3 and the Q-01 card; gaps 61 and 41). Low-fidelity frames 601–606 for **every page and both
sign-up funnels**, desktop (1280 px shown at 50 %) and mobile (360 px) drawn from the same section
order, plus the web brand sheet 600 (Q-01-T02). Sitemap, audiences and wording come from
`design/website/content-strategy.md` (Q-01-T01). Same conventions as above: yellow numbered
markers, legend under each frame. Package names and prices are deliberately shown as
"Package A / $—": they are always read live from the catalogue (U-02), never designed in.

The design is **original**: no layout, copy, illustration or code is taken from Xero or from any
other company's site, including sites shown only as a quality reference.

**Sign-off: pending — review with the project lead and the client.** No Figma access was available;
the SVG frames import into Figma as editable layers. The hi-fi pass is Q-01-T04 and the usability
test with three visitors is Q-01-T27.

Rules fixed here (binding for Q-01-T05 … T27):

- **One primary CTA per page** (Start free trial on Home, product and pricing pages; Create my free
  practice on For Accountants; Open the demo on Demo) and at most one secondary. "Sign in" and the
  locale switch (EN | FR, same page in the other language) are always in the header.
- **Accountants are a separate path** — own page, own funnel, own band on Home; never a trial.
- **Live data only.** Prices, package contents and the founding counter come from the public
  catalogue API (Q-01-T06); when it is unreachable the build-time snapshot renders with an amber
  "Prices as of <date>" note. Prices are always before GST/HST, with the note on the page.
- **Pricing on mobile** is stacked cards with a sticky package selector; the feature matrix keeps a
  sticky header and collapsible product groups at every width; it is the same matrix as in the app
  (gap-61).
- **Funnels have at most three steps** and send **one** sign-up request at the end, so nothing is
  created before the last step; values survive Back; focus moves to each step's heading; server
  errors land on their field (duplicate BN / email from U-05 with the way forward).
- **Demo**: one button, a three-step progress panel (announced politely), the demo opens in under
  10 s (U-07); rate-limit and failure messages say what to do next.
- **Never a dead end**: the 404 has search and six key links; the 500 shows a reference, Try again
  and Home.
- **Testimonials**: a placeholder slot for genuine, client-supplied quotes only — hidden on the
  public page until supplied.

### Q-01.0 Web brand sheet

![Website brand sheet](wireframes/q01-600-web-brand-sheet.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Palette | Website colours are aliases of the core tokens (`web-tokens.json`) |
| 2 | Contrast | Every text pair ≥ 4.5:1; black-on-yellow and yellow-on-black ≥ 7:1; never yellow text on white |
| 3 | Type | Display scale 30–56 px, lead 20 px, eyebrow 13 px; body never under 16 px |
| 4 | Icons | 24 px grid, 1.75 stroke, outline only; black on light, yellow on ink |
| 5 | Illustration | "Ledger lines": one yellow shape per illustration, reduced motion respected |

### Q-01.1 Home and mega-nav

![Website home, desktop and mobile, with the products mega-nav](wireframes/q01-601-home.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Logo, Products mega-nav, Pricing, For accountants, Demo, Resources, EN \| FR, Sign in, Start free trial; mobile: trial button + menu |
| 2 | Hero | Core promise, one line of proof, Start free trial + Try the demo; ledger-lines illustration (desktop) |
| 3 | Product tiles | Five products with icons; each opens its product page |
| 4 | Differentiators | Revisions (101 → 101-1), never-locked bank accounts, two books; simplified Numo9 screen |
| 5 | Accountant band | "Accountants never pay." → For Accountants |
| 6 | Founding band | Live "x of 1,000 left" with a progress bar; "Founding offer complete" when 0 |
| 7 | Social proof | Placeholder for genuine client testimonials only; hidden until supplied |
| 8 | CTA band | Start your 30-day free trial, no card to start |
| 9 | Footer | Products, company, legal, help; prices before GST/HST; status link; EN \| FR |
| 10 | Mega-nav | Five products with one line each, free Practice and portal, Compare packages; Esc closes, focus returns |

### Q-01.2 Products overview and product page template

![Products overview and the product page template](wireframes/q01-602-products.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Overview heading | Products eyebrow, H1, Compare packages + Try the demo |
| 2 | Product grid | Five products plus the free Practice and Client portal |
| 3 | Recommender band | Three questions → a suggested package (Pricing) |
| 4 | Product hero | Product eyebrow and benefit H1 (CMS hero block) |
| 5 | Highlights | CMS feature-highlight block with three checked lines and a simplified screen |
| 6 | Feature grid | CMS feature grid |
| 7 | Included in | Packages that include this product, live from the catalogue, with "from" price |
| 8 | FAQ | CMS FAQ block (accordion) |
| 9 | CTA band | Start your 30-day free trial |

### Q-01.3 Packages & Pricing

![Packages and pricing page, desktop and mobile](wireframes/q01-603-pricing.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Founding counter | Live "x of 1,000 founding places left"; closed state "Founding offer complete" |
| 2 | Recommender | Three yes/no questions → suggested package from live data (aria-live), highlights the card |
| 3 | Package cards | Name, founding badge, price per month or year before GST/HST, products, free sets, user limit, Start free trial + Subscribe now; mobile: sticky selector + stacked cards |
| 4 | Feature matrix | Same rows as the in-app matrix (gap-61); sticky header; groups expand/collapse |
| 5 | Snapshot note | Shown only when the catalogue API is unreachable: "Prices as of <date>" |
| 6 | FAQ | Before GST/HST, switching, after the trial, accountants free |

### Q-01.4 For Accountants and Demo

![For accountants and demo pages](wireframes/q01-604-accountants-demo.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Accountant hero | "Accountants never pay." Create my free practice + Open the demo |
| 2 | Workspace tiles | Client directory, client portal, deadlines & filings, two books |
| 3 | How it works | Three steps: free practice, invite clients, clients choose their package |
| 4 | FAQ | Free forever, who pays, moving clients |
| 5 | CTA band | Create my free practice |
| 6 | Demo hero | No account needed; nothing sent or charged; Open the demo |
| 7 | Progress | Three steps with a bar after the click; then the demo organisation opens (< 10 s) |
| 8 | Errors | Rate limit (try in an hour or start a trial), offline, server error with reference |
| 9 | CTA band | Start free trial |

### Q-01.5 Sign-up funnels

![Accountant and organisation trial funnels](wireframes/q01-605-funnels.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Accountant · Account | Name, email, password with strength meter; Continue (no request yet) |
| 2 | Accountant · Practice | Practice name, province or territory; "free for accountants, always"; Create my practice sends the request |
| 3 | Accountant · Verify | Check your email (3 days), spam hint, use another address |
| 4 | Trial · Account | Same account step |
| 5 | Trial · Business | Business name, province, BN optional (checked once per trial); duplicate BN → message + "choose a package" |
| 6 | Trial · Package | Live packages (pre-selected from ?package=), trial = every product for 30 days; Start my trial → check your email |
| 7 | Desktop | Same steps in a centred 480 px card |

### Q-01.6 Resources, legal, contact and error pages

![Resources, article, legal template, contact, 404 and 500](wireframes/q01-606-resources-legal-errors.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Resources heading | Eyebrow, H1, one line |
| 2 | Article cards | CMS blog posts (Q-03), two columns on desktop |
| 3 | Article | Breadcrumb, H1, date and reading time, image with alt text, 720 px prose |
| 4 | Legal template ×5 | Side list of the five legal pages (select on mobile), version and date, "For client review" note until the client's text is in |
| 5 | Contact | Q-02 form with inline success |
| 6 | 404 / 500 | Search + six key links; 500 with reference, Try again, Home |

### Q-01.7 Hi-fi comps (Q-01-T04, partial)

Hi-fi comps at real size on the web tokens (Q-01-T02), Inter, original copy marked for client
review. **Not approved yet** — Q-01-T04's acceptance is the project lead's / client's approval of
hi-fi designs in Figma, which needs Figma access and the client; these SVG comps (importable into
Figma as layers) are the material for that review.

![Hi-fi home, desktop 1280 px](wireframes/q01-610-hifi-home-desktop.svg)

![Hi-fi mobile: pricing, trial funnel step 2, demo progress](wireframes/q01-611-hifi-mobile-pricing-funnel-demo.svg)

Visual specification for the pages not drawn in hi-fi (they reuse the same parts):

| Page | Surfaces (top → bottom) | Type | Parts |
|---|---|---|---|
| Home | ink hero · paper products · mist differentiators · sun accountant band · ink founding band · paper CTA card on sun · ink footer | H1 display-xl (56/64), section display-md (36/44), lead 20/30 | header, hero, product tiles (48 px sunSoft icon well), differentiator cards, bands, founding bar, footer |
| Product template | ink hero with product eyebrow · paper highlights · mist feature grid · paper "included in" · paper FAQ · sun CTA | H1 display-lg (44/52) | CMS blocks: hero, feature highlight, feature grid, package embed, FAQ, CTA |
| Pricing | mist header · ink founding pill · paper toggle · sunSoft recommender · cards (suggested card on sunSoft with 1.5 px ink border) · amber snapshot note · matrix with ink sticky header · FAQ | H1 display-lg, price 40/48 800 | founding counter, toggle (pill), recommender, package card, matrix, FAQ |
| For Accountants | ink hero · paper workspace tiles · mist how-it-works · FAQ · sun CTA | as product template | same parts |
| Demo / Trial | ink demo hero with progress card on inkRaised · mist funnel background with a 480 px paper card | H1 display-sm (30/38) on mobile | stepper (12 px circles, sun = done/current), fields 44 px, primary button 48 px |
| Blog / article | mist header · paper cards (2 columns) · article at prose width 720 px | article H1 display-md, body 18/30 | breadcrumb, meta line, figure with caption |
| Legal template | paper; side list (mist card) of the five legal pages; prose 720 px | H1 display-md | version and date line, amber "for client review" note until supplied |
Rules fixed here (binding for P-01-T03 … T20):

- **Three steps, always visible**: Connect → Verify → Choose methods. A finished step shows a tick;
  the current step is black; the status panel under the steps always says what happens next.
- **Plain language for Stripe's requirements**: Stripe's requirement codes
  (`individual.dob.day`, `external_account`, …) are shown as sentences ("Business representative's
  date of birth", "A bank account for payouts") with the due date; never a raw code without a
  sentence (§3.5 "Connect onboarding incomplete").
- **Embedded onboarding first**, hosted Account Link as a fallback link under it; Numo9 never sees
  ID documents or full bank numbers.
- **Statuses** (one chip vocabulary): Not connected (neutral), Onboarding (info), Active (green),
  Restricted (amber — payouts or charges paused by Stripe; banner + email to admins), Unreachable
  (red — Stripe did not answer the background check; the last figures stay with "since hh:mm" and
  an incident ID). Disconnected accounts go back to Not connected.
- **Methods**: Cards, Apple Pay / Google Pay (wallets ride on cards), PAD (pending until it
  clears). A method Stripe has not enabled for the account (capability inactive) is shown disabled
  with the reason.
- **Accounts**: Stripe clearing account (a bank account of type Clearing created on connect),
  processing fees (template row 6040, any expense account), payouts bank account (any non-clearing
  bank account). Each is editable; changing the mapping never rewrites posted journals.
- **Disconnect** is a typed confirmation (money surface, §3.1 principle 8) and is refused while
  payments are pending, naming how many and how much.
- **Status card** reads only local tables (volume of the last 30 days, pending payout, failed
  payments, last webhook) — never a live Stripe call on render (gap 5); gated organisations see
  "Included in Accounting — compare packages", never a redirect (gap 6).

### P-01.1 Connect (step 1)

![Settings › Payments — connect](wireframes/p01-600-payments-connect.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Step indicator | Connect → Verify → Choose methods; current step black, done steps ticked |
| 2 | Connect | "Connect with Stripe" creates the Express account (once) and opens onboarding; the OAuth link connects an existing Standard account |
| 3 | What Numo9 sets up | Stripe Clearing (type Clearing) and Payment processing fees (6040), editable later; payout posting and bank matching explained |
| 4 | Mode | Test mode chip on staging; live keys only in production |

### P-01.2 Verify (step 2)

![Settings › Payments — verify](wireframes/p01-601-payments-verify.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Requirements banner | Stripe's currently-due requirements as plain sentences, the due date and "Finish setup" |
| 2 | Embedded onboarding | Stripe's embedded onboarding component (Account Session) inside the page |
| 3 | Fallback | Hosted Account Link when the component can't load; returns to this page, which refreshes the status |

### P-01.3 Active — status, methods, accounts, disconnect

![Settings › Payments — active](wireframes/p01-602-payments-active.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status panel | Active chip, charges / payouts enabled, masked account id, mode, last update, Express dashboard link, Refresh status |
| 2 | Methods | Toggles for Cards, Apple Pay / Google Pay, PAD with a one-line explanation each |
| 3 | Accounts | Clearing, fees and payout bank account pickers (saved on change) |
| 4 | Disconnect | Explains the effect; opens the confirm dialog |
| 5 | Confirm dialog | Refusal when payments are pending (count and amount); typed DISCONNECT otherwise |

### P-01.4 Online-payments status card

![Online-payments status card — states](wireframes/p01-603-payments-status-card.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Not connected | Invitation and "Set up online payments" |
| 2 | Onboarding | The first currently-due requirement in plain language, "Finish setup" |
| 3 | Active | Volume (30 days), pending payout, failed payments, last webhook time |
| 4 | Restricted | What Stripe paused and by when; "Fix in settings" |
| 5 | Unreachable | Since when, the cached figures and their time, "Retry now", the incident ID |

Walkthrough: an owner connects (600), completes the embedded form (601), turns on PAD and keeps the
default accounts (602); the Sales overview card turns Active (603-3). Weeks later Stripe asks for a
bank account: the card and the settings banner turn Restricted and the admins get an email (603-4).

## P-02 · Invoice payment (P-02-T01)

Phase 4, deliverable P-02 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
P-02 card, §3.1 principles 2, 3, 10, 11 and 13, §3.4 flow F3, §3.5 "Superseded pay link"; gaps 5,
11 and 42; [ADR-0020](../adr/0020-stripe-connect-topology.md)). Low-fidelity frames 610–613: the
public pay page on a phone and a desktop, its states, the invoice revised during checkout, the
receipt (screen and PDF), and the organisation's side (online payments on the invoice, pay-link
management). Same conventions as above; sample: Maple & Pine Supply Co. invoices Birch Lane Bakery
Ltd. — invoice 101 ($1,130.00) revised to 101-1 ($1,017.00 = 900.00 + HST 13 % 117.00) on Dec 2,
2026. Xero's online invoice is a single fixed layout with a pay button (teardown §2.1); this page
is original and revision-aware.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for P-02-T02 … T19):

- **Always the current revision.** A link sent for 101 opens 101-1 with the banner "This invoice
  was updated to 101-1 on 2 Dec 2026. You're paying the current version." — the amount is the
  current balance due; an old revision's link redirects (302) to the current page with the banner.
- **One primary button stating the amount** ("Pay $1,017.00"); partial payments ("Pay another
  amount") only when the organisation allows them on the link, never more than the balance.
- **Card data never touches Numo9**: Stripe's Payment Element (card, Apple Pay / Google Pay, PAD)
  in a dashed frame; the trust note says so.
- **Invoice summary** collapsible on phones (items, tax), a full table on desktop; organisation
  logo and legal name on top.
- **States**: paid (receipt download), partially paid (pay the rest), voided (nothing owing),
  link expired / revoked ("ask for a new link"), online payment unavailable (Stripe down or the
  account restricted — "nothing was charged", the invoice's other ways to pay), payment pending
  (PAD: 3–5 business days, receipt emailed when it clears). Every state change is announced in an
  aria-live region.
- **Revised during checkout**: the server re-checks the revision and the balance just before the
  payment is confirmed; if either changed the payment intent is cancelled (no charge) and the page
  reloads with an amber banner and the new amount.
- **Receipt**: screen with method (masked), date, invoice number, remaining balance and "Download
  receipt (PDF)"; the PDF is Letter with inch margins, in the customer's language (EN / FR keys),
  stored in the organisation's Documents and emailed from the organisation's domain.
- **Organisation side**: online payments listed on the invoice with the shared status chips
  (succeeded, payment pending, failed, refunded, disputed) and the revision they paid; a pending
  PAD is shown next to the amount due ("not deducted until it clears"); the pay link can be
  copied, regenerated, given an expiry, allowed partial payments and revoked.
- **Mobile first**: 360 px, touch targets ≥ 44 px, Enter submits.

### P-02.1 Pay page — mobile and desktop

![Pay page — mobile and desktop](wireframes/p02-610-pay-page.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Organisation logo and legal name, invoice number (current revision) and due date |
| 2 | Revision banner | Shown when the link was for an earlier revision: what changed and when |
| 3 | Invoice summary | Collapsed on phones: items count and tax; expands to the lines |
| 4 | Payment Element | Stripe's component: card, wallets, PAD — Numo9 never sees the details |
| 5 | Pay button | "Pay $amount" — the current balance; disabled while working, a second click does nothing |
| 6 | Status | Live region: ready, processing, succeeded, failed with the reason |
| 7 | Invoice (desktop) | Lines, subtotal, tax, total, paid, amount due; "Revised" chip |
| 8 | Partial payment | Only when allowed on the link: another amount ≤ the balance |

### P-02.2 States

![Pay page — states](wireframes/p02-611-pay-page-states.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Paid | Paid in full on <date>; Download receipt |
| 2 | Partially paid | Paid so far and still due; Pay the rest |
| 3 | Voided | Nothing owing; contact the organisation |
| 4 | Link expired | Expired or revoked link; ask for a new one |
| 5 | Unavailable | Stripe unreachable or the account can't take payments: nothing charged, other ways to pay, Try again |
| 6 | Payment pending (PAD) | Processing 3–5 business days; receipt by email when it clears |

### P-02.3 Revised during checkout; receipt

![Revised during checkout and receipt](wireframes/p02-612-revised-and-receipt.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Changed banner | No charge; the new amount; the pay button shows it |
| 2 | Receipt screen | Amount, masked method, date, invoice, receipt number, remaining |
| 3 | Download | The stored PDF (the same file the organisation keeps) |
| 4 | Receipt PDF | Letter / inch margins, customer's language, organisation's Documents |

### P-02.4 Invoice — online payments and pay link

![Invoice — online payments and pay link](wireframes/p02-613-invoice-online-payments.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Online payments | Date, masked method, amount, status chip, the revision paid |
| 2 | Pending PAD | Shown beside the amount due, not deducted until it clears |
| 3 | Link | Copy, Regenerate (the old token stops working) |
| 4 | Link settings | Expiry, partial payments, Revoke (the old link shows "expired"), history |

## O-03 · Document requests (O-03-T01)

Phase 4, deliverable O-03 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-03 card; gaps 32 and 51). Low-fidelity frames 620–623 for the accountant's request builder, the
accountant's request status view and the client's checklist in the portal (desktop and a 360 px
phone). Same conventions as above (yellow numbered markers, legend tables). Sample data continues
O-01 / O-02 (Lakeview CPA, Ontario; client Maple & Pine Supply Co., owner Ana). Xero has no
document-request checklist (teardown, gap 32 area), so the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task.

UNDERSTAND note (O-03):

- **Who:** practice staff assigned to an organisation build and send its requests
  (`practice.requests.manage`) and review what the client sends (`practice.requests.review` —
  accept, reject with a comment, not applicable); every practice member sees the requests of the
  organisations they may access (`practice.requests.view`). On the client side the organisation's
  people with document upload rights (owners first) answer the checklist in the portal.
- **What exists:** O-01 services (deliverables of kind `document`), O-02 engagements and their
  `engagement.engaged` event, A-06 documents (25 MB, content-detected type, virus scan, SHA-256
  duplicates, period / tax-year tags), A-07 email templates, A-08 jobs and beat, A-09 search, the
  V-04 practice home widgets. The O-05 portal shell does not exist yet: the checklist is a
  standalone component and route that O-05-T13 embeds.
- **Rules:** a request belongs to the practice and names one organisation; uploads land only in
  that organisation's Documents inbox, tagged with the request's period and tax year; an item is
  pending → uploaded → accepted / rejected (or not applicable with a reason); only practice staff
  accept, never the person who uploaded the file, and only a file that passed the virus scan; the
  request closes when every required item is accepted or not applicable; replacing a file keeps
  the earlier version; the same file twice (SHA-256) warns; reminders 10 / 5 / 2 days before and
  2 / 5 / 10 days after the due date, once per step, never after completion or cancellation.

Rules fixed here (binding for O-03-T02 … T15):

- **Builder** — client, template (Year-end, GST/HST quarter, Payroll onboarding, New client or
  blank), tax year and period, title, due date and a message; items with label, required /
  optional and an own due date (empty = the request's), reordered by dragging or with ↑ / ↓
  (keyboard); "Preview as the client" renders the real portal checklist read-only. "Send to
  client" is refused without items; an organisation without an owner shows "Invite the owner
  first".
- **Status view** — status chip per item (Pending, Uploaded, Accepted, Rejected, Not applicable;
  text, never colour alone), the latest file with its version, scan state and uploader, review
  actions only where they apply; the completion bar updates in place after a review.
- **Portal checklist** — one column of large cards with the progress bar on top; each open item
  has a drop zone (drag-drop, browse, "Take a photo" with the rear camera), an upload progress
  bar, "Replace the file" after a rejection and "Not applicable…" asking for a reason. Accepted
  types and the 25 MB limit are stated; on a 360 px phone every target is at least 44 px.

### O-03.1 Request builder

![Document request builder](wireframes/o03-620-request-builder.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Request | Client (organisations the user works on), template picker, tax year and period (YYYY-MM), title, due date, message |
| 2 | Reorder | Drag the handle or use ↑ / ↓; order is saved as positions |
| 3 | Item row | Label, required / optional, own due date, remove |
| 4 | Send | Save draft or send; no owner → prompt to invite the owner (A-02) |
| 5 | Preview | The portal checklist as the client will see it, read-only, mobile or desktop width |

### O-03.2 Request status (accountant)

![Document request status view](wireframes/o03-621-request-status.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Status, organisation, tax year / period, due date, who sent it; Cancel… (reason) |
| 2 | Completion | Required items accepted or not applicable, as a bar and a percentage |
| 3 | Review | Accept (clean file, not the uploader), Reject… (comment), N/A… (reason) |
| 4 | Reject dialog | Comment required; the client sees it on the item |

### O-03.3 Portal checklist (desktop)

![Portal document checklist, desktop](wireframes/o03-622-portal-checklist-desktop.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Progress | Done (accepted or not applicable) of all items, and what is left |
| 2 | Done item | Accepted file, read-only |
| 3 | Uploading | Per-file progress bar; refused files explain why (type, 25 MB) |
| 4 | Open item | Drop zone, browse, take a photo; Not applicable… |
| 5 | Not applicable | Reason required; types and limits; duplicate warning |

### O-03.4 Portal checklist (mobile, 360 px)

![Portal document checklist, mobile](wireframes/o03-623-portal-checklist-mobile.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Progress | Same bar, compact |
| 2 | Item card | Tap to choose a file, "Take a photo" (`capture="environment"`), Not applicable… |
| 3 | Targets | One column, every target ≥ 44 px |

## P-03 · Pay-per-service checkout (P-03-T01)

Phase 4, deliverable P-03 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
P-03 card, §3.1 principles, §3.4 flow F6, §3.5 microcopy rules). Low-fidelity frames 620–623: the
portal shop, a service's detail with the tax preview, the outcomes after Stripe Checkout (success,
pending PAD, failed, expired) with the gated and not-onboarded states, and the practice's list of
service sales. Same conventions as above; sample: Maple & Pine Supply Co. (Ontario) buys the
"T2 year-end package" ($1,850.00 + HST 13 % = $2,090.50) from Lakeview CPA. The service card is
the O-01 "Client sees" card (O-01-T12): what the practice previews is what the client gets.

**UNDERSTAND.** Who: an owner (or a user allowed to buy) of an organisation served by a practice;
the practice's admins on the other side. Outcome: buy a practice service in the portal and have
both sides' books right without re-keying — the practice's invoice and payment, the
organisation's paid bill and the engagement. Inputs: the portal-visible, live, priced services of
the practices serving the organisation; the organisation's province (tax). Outputs: a Stripe
Checkout session on the practice's connected account; after payment, the records above and a
receipt. Rules: price snapshot when checkout starts, tax by place of supply (G-02) from the
practice's registrations and the organisation's province, one fulfilment per checkout session,
the bill optional per organisation setting. What can go wrong: practice not onboarded, price
changed mid-session, checkout expired or payment failed, organisation without Accounting.
Smallest useful version: list, buy, fulfil on the webhook, show outcomes.

**Sign-off: pending — review with the project lead.** No Figma access here; the SVG frames import
into Figma as editable layers.

Rules fixed here (binding for P-03-T02 … T13):

- **Explicit states, never a silent redirect**: a practice not onboarded shows its services with
  "Contact your accountant to buy" instead of Buy; checkout cancelled, expired or failed says
  that nothing was charged; an organisation without Accounting is told the bill was skipped.
- **Tax shown before paying**, for the organisation's province (HST 13 % in Ontario, GST 5 % +
  QST 9.975 % in Quebec); Stripe's page shows the same lines.
- **Price snapshot**: the price is taken when checkout starts; if the practice changed it since
  the page loaded, the new total is shown and must be confirmed.
- **Success page links to the engagement**; a pending PAD says the engagement starts when it
  clears.
- **Practice side**: one row per purchase with status and links (invoice, engagement, the
  client's bill when visible); the list reads Numo9 records only.

### P-03.1 Portal shop

![Portal shop](wireframes/p03-620-portal-shop.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Heading | Services from each practice serving the organisation |
| 2 | Service card | The O-01 card: name, practice, description |
| 3 | Price | Price with billing period, "+ tax" when the code charges tax |
| 4 | Buy | Opens the detail; replaced by "Contact your accountant to buy" when not onboarded |
| 5 | Tax note | Tax worked out for the organisation's province at checkout |
| 6 | Your purchases | The organisation's purchases with status and the engagement link |

### P-03.2 Service detail

![Service detail](wireframes/p03-621-service-detail.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Title | Service name, practice, billing type |
| 2 | What's included | The service's deliverables checklist |
| 3 | Tax preview | Price, tax lines for the province, total |
| 4 | Buy | "Buy — $total": creates the checkout session and opens Stripe |
| 5 | Letter | When the practice uses an engagement letter, it is signed after paying |
| 6 | Price changed | Shown when the price changed since the page loaded; confirm the new total |

### P-03.3 Outcomes and gated states

![Checkout outcomes](wireframes/p03-622-checkout-outcomes.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Success | Amount, method, receipt, engagement link, bill recorded |
| 2 | Pending | PAD clearing: engagement starts when it clears |
| 3 | Failed | Nothing charged, reason, try again |
| 4 | Expired | Nothing charged, nothing created, start again |
| 5 | Not onboarded | "Contact your accountant to buy" |
| 6 | No Accounting | Bill skipped, receipt kept, compare packages |

### P-03.4 Practice — service sales

![Practice purchases](wireframes/p03-623-practice-purchases.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Heading | Service sales of the practice |
| 2 | Filters | Status, client |
| 3 | Status | Pending, paid (fulfilled), failed, expired |
| 4 | Links | Practice invoice, engagement, client's bill |

## P-05 · Refunds & disputes (P-05-T01)

Phase 4, deliverable P-05 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
P-05 card; ADR-0020 accounting consequences). Low-fidelity frames 630–632: the organisation's
Refunds & disputes list with the "Needs response by" countdown, the refund dialog with its posting
preview, and a dispute's detail with the evidence checklist. Sample: Maple & Pine Supply Co. was
paid $1,017.00 by card for invoice 101-1 (P-02).

**UNDERSTAND.** Who: an organisation's owner / admin / accountant delegate with the refund
permission (and an approval limit that covers the amount, A-03); everyone who sees Sales for
disputes. Outcome: give money back for an online payment, in full or in part, and answer a card
dispute before Stripe's deadline — with the books right in both cases. Inputs: the online
payment, the amount and reason; Stripe's dispute events and the organisation's records (invoice
and its revisions, receipt, emails, signed engagement letter). Outputs: a Stripe refund (or
evidence submission) and its posting. Rules: refund ≤ captured − already refunded; a PAD still
processing can't be refunded; a refund in a locked period posts in the open period with a
reference; lost dispute = reversal + dispute fee, won = reinstated; everything audited. What can
go wrong: refunds made in the Stripe dashboard (must appear once), a dispute on a payment already
refunded, missed deadlines, wrong fee mapping. Smallest useful version: refund dialog + webhook
reconciliation + dispute tracking with evidence submission.

**Sign-off: pending — review with the project lead.** No Figma access here; the SVG frames import
into Figma as editable layers.

Rules fixed here (binding for P-05-T02 … T11):

- **Disputes needing a response come first**, with the deadline as a date and a countdown (red
  under 3 days, amber under 7).
- **The refund dialog shows the posting before anything happens**: date, Dr Accounts receivable /
  Cr Stripe Clearing, what happens to the invoice, the locked-period note; the maximum is shown
  next to the amount; refusals (over the remaining amount, PAD processing, over the approval
  limit) are explicit sentences, never a disabled button without reason.
- **Evidence is built from Numo9's records** — current invoice PDF, revision history, receipt,
  emails log, signed engagement (service purchases) — plus files the user adds; submitted once.
- **The outcome's posting is explained on the dispute**: lost = reversal + fee to the processing
  fees account; won = the payment stands (reinstated if it had been reversed).

### P-05.1 Refunds & disputes list

![Refunds and disputes list](wireframes/p05-630-refunds-disputes-list.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Heading | Sales ▸ Refunds & disputes |
| 2 | Filter | Needs response, refunds, disputes, all |
| 3 | Urgent card | Disputes needing a response, with Respond |
| 4 | Countdown | "Dec 18 · 6 days": red < 3 days, amber < 7 |
| 5 | Posted | The journal of the refund / the outcome |

### P-05.2 Refund dialog

![Refund dialog](wireframes/p05-631-refund-dialog.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Title | Invoice, method, paid, refunded so far |
| 2 | Amount | ≤ what's left; the maximum shown |
| 3 | Reason | Requested by customer, duplicate, fraudulent, other + note |
| 4 | Posting preview | Date, lines, the invoice's balance after, locked-period reference |
| 5 | Refusal | Explicit reason (PAD processing, over the limit, nothing left) |
| 6 | Refund | "Refund $amount" — one click, idempotent |

### P-05.3 Dispute detail

![Dispute detail](wireframes/p05-632-dispute-detail.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Invoice, amount, deadline countdown, reason, fee |
| 2 | Evidence checklist | Built from records; add files |
| 3 | Submit | Sends the pack to Stripe once; then read-only |
| 4 | Books | What opened / lost / won post |
| 5 | Timeline | Stripe's events |

## Q-02 · Lead capture & demo requests (Q-02-T01)

Phase 4, deliverable Q-02 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
Q-02 card; dependencies Q-01, A-07, U-06, U-08). Low-fidelity frames 620–621: the four website
forms (Contact, Book a guided demo, Accountant partnership, Newsletter) with inline validation and
the error summary, their success and failure states, the auto-reply, and the platform console's
Leads list. Same conventions as above; sample people and businesses are invented.

**UNDERSTAND.** *Who*: website visitors (business owners, accountants, newsletter readers) send an
enquiry; Platform owner roles read, assign and export them. *Outcome*: every genuine enquiry is
stored once with where it came from (UTM / referral, first touch), routed to the right inbox, and
acknowledged in the visitor's language; bots are dropped. *Inputs*: type, name, email, phone,
company, province, message, preferred demo time, consent boxes, hidden honeypot and source fields,
CAPTCHA token. *Outputs*: a `Lead` row, a notification email to the routed recipients, one
auto-reply, a console row. *Rules*: CASL — newsletter consent explicit (unticked by default),
timestamped, with the wording's version; PII minimal (only the fields shown); leads visible only to
Platform owner roles; retention configurable. *What could go wrong*: spam floods (honeypot,
CAPTCHA, 10 per minute per address), duplicate submits (button disabled while sending), network
failure (values kept), a visitor without JavaScript-free CAPTCHA (widget hidden when no site key).

The design is **original**: no layout, copy or code is taken from Xero or from any other company's
site, including sites shown only as a quality reference.

**Sign-off: pending — review with the project lead.** No Figma access was available for this task;
the SVG frames import into Figma as editable layers.

Rules fixed here (binding for Q-02-T02 … T10):

- **Labels above fields**; required fields carry no marker, optional ones say "(optional)".
- **Inline validation** on blur and on submit: red 2 px border + icon + text under the field (never
  colour alone), and an error summary at the top (`role="alert"`, focused, entries link to fields).
- **One primary button** per form, disabled while sending (a double click sends once).
- **Consent (CASL)**: the newsletter box is unticked by default and required to subscribe; the
  optional "product news" box on the other forms is unticked; the stored record is the box state,
  the time and the version of the wording shown.
- **Hidden fields**: honeypot `website` (filled → silently accepted and dropped), `utm_*` and `ref`
  from the visitor's first touch (sessionStorage, no cookie — Q-02-T06).
- **Success replaces the form**: heading focused and announced, repeats the address the auto-reply
  went to, offers "Send another message".
- **Failures keep what was typed**: 429 says to wait a minute; network / 5xx says try again.
- **Console → Leads**: filters (type, status, province, search), status and assignee changes on the
  row (audited), "Export CSV" exports exactly the filtered list.

### Q-02.1 The four forms

![Lead forms — Contact, Demo, Partner, Newsletter](wireframes/q02-620-lead-forms.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Labels | Required plain, optional "(optional)"; real `<label>` elements |
| 2 | Inline error | Under the field, border + icon + text |
| 3 | CAPTCHA | Turnstile or hCaptcha widget; the server verifies the token; hidden without a site key |
| 4 | Hidden fields | Honeypot, UTM and referral from first touch |
| 5 | Demo time | Radio group morning / afternoon / any time, optional date, Eastern time |
| 6 | Partner | Firm name required; routed to the partnerships recipients |
| 7 | Newsletter consent | Unticked, required; version + time stored |
| 8 | Error summary | `role="alert"`, focused, links to fields |

### Q-02.2 States, auto-reply and Console → Leads

![Lead states and console list](wireframes/q02-621-lead-states-console.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Success | Focus on heading; address repeated; send another |
| 2 | Rate limited | 10 per minute per address; values kept |
| 3 | Failure | Network / server error; values kept; try again |
| 4 | Auto-reply | EN / FR templates, once per lead |
| 5 | Export CSV | Same rows as the filtered list |
| 6 | Filters | Type, status, province, search |
| 7 | Row actions | Status and assignee (audited) |

## T-01 · Move to Numo9 (Xero importer) (T-01-T03)

Phase 5, deliverable T-01 (`docs/phase_plans/Phase_5_Migration_UAT_and_Go-Live.md`, T-01 card,
§3.1 principles 1–14, §3.2 Settings › Data, §3.3 rows "Move to Numo9 — Start" through "Import
history", flows A and B). Low-fidelity frames 700–707 for the six wizard steps, the column
mapping, the review grids, the dry-run report, the reconciliation screen and finalisation. Same
conventions as above. Sample data: the teardown organisation's chart and journals and the
invented Ontario retailer of the T-01 fixtures (`backend/tests/fixtures/xero/`). Xero's own
conversion is a balances grid with a guide (teardown §6.11); the design here is original.

**Sign-off: pending — review with the Profitex accountant and the project lead.** No Figma
access was available for this task.

UNDERSTAND note (T-01):

- **Who:** an accountant (any practice) or the organisation's owner with `data.import` moves an
  organisation's books from Xero; reviewers read the reconciliation; the organisation owner is
  told when the batch is finalised.
- **What exists:** B-03 parser and column mapping, A-06 storage and virus scan, A-08 jobs and the
  job tray, C-05 conversion balances (difference, finalise, lock), C-02 posting engine, G-01 tax
  codes with effective dates, G-07 GIFI suggestions, I-03 CCA classes, K-09 exceptions.
- **Rules:** nothing is written before the import; every automatic choice is a suggestion with a
  reason that needs Accept / Change / Skip (bulk accept only where safe: GIFI); rejects block the
  import; the difference must be 0.00 to finalise; finalise needs a typed confirmation and sets
  per-module lock dates at the conversion date; undo is possible until finalised.

Rules fixed here (binding for T-01-T25 … T30 and the later screens):

- The stepper (left, with a percentage) has six steps: conversion date & files, check files,
  review mappings, dry run, import & reconcile, finalise & lock; each step can be revisited.
- Step 1 lists the 11 Xero exports and the tax rates list with "How to export" help in Numo9's
  own words; the drop zone takes several files at once (Ctrl+U); "Check my files" is the primary
  action, never "Import".
- File cards show the detected type, encoding, delimiter, date format and row count; an unknown
  file shows the closest types and opens column mapping; dates in the preview are shown as read.
- The review grid uses ↑/↓, Enter (accept), E (edit), S (skip), `/` (search), Shift+A (accept the
  group); every suggestion has its reason as a tooltip on focus or hover.
- The dry-run report's export holds exactly the rows on screen; rejects disable Import with the
  reason.
- The hero difference is green at 0.00 and amber otherwise with "Explain this difference".

### T-01.1 Step 1 — conversion date and files

![Move to Numo9 — start](wireframes/t01-700-start-files.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Conversion date | Default start of the fiscal year; editable until finalised |
| 2 | File checklist | 11 exports + tax rates, ticked when a file of that type is detected; help per file |
| 3 | Drop zone | Several files at once, CSV or XLSX, up to 100 MB each; Ctrl+U |
| 4 | States | Empty / partial / locked (finalised → read-only summary, history import only) |

### T-01.2 Step 2 — file check and preview

![Move to Numo9 — file check](wireframes/t01-701-file-check.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | File card | Type, encoding, delimiter, date format, rows; Change type |
| 2 | Unknown file | Closest types with a score; Map columns |
| 3 | Preview | First 20 rows, dates as read |
| 4 | Date format / errors | Decided by an unambiguous row, editable; loading and unreadable-file states |

### T-01.3 Column mapping

![Move to Numo9 — column mapping](wireframes/t01-702-column-mapping.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Saved profile | Practice profiles first, else the organisation's saved mappings |
| 2 | Mapping grid | File column, samples, Numo9 field, status; ↑/↓, Enter, `/` |
| 3 | Confirm | ≤ 3 clicks for a renamed-header file; save as profile |
| 4 | States | Auto-mapped / needs attention / profile applied |

### T-01.4 Review — accounts

![Move to Numo9 — review accounts](wireframes/t01-703-review-accounts.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | Accounts, tax codes, contacts, items, fixed assets with counts |
| 2 | Bulk bar | Accept all in a safe group (GIFI); retypes and the 820 split one by one |
| 3 | Suggestions | Retype, renumber, split, GIFI with confidence; Accept · Change · Skip |
| 4 | Reason | Tooltip on focus or hover |
| 5 | Keyboard | Enter, E, S, `/`, Shift+A |

### T-01.5 Review — tax codes, contacts, items, fixed assets

![Move to Numo9 — other review tabs](wireframes/t01-704-review-other-tabs.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tax codes | Effective-dated code per Xero rate; expired rates by document date; zero-rated vs exempt question |
| 2 | Contacts | Duplicate merge card (M), keep both; role picker from documents |
| 3 | Items | Tracked → inventory account; services never stock |
| 4 | Fixed assets | CCA class picker with reason; register vs CoA difference |

### T-01.6 Step 4 — dry run report

![Move to Numo9 — dry run](wireframes/t01-705-dry-run-report.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tiles | Create / update / skip / reject counts, projected TB difference |
| 2 | Filters | By action and type (F) |
| 3 | Rows | Virtualised; file and row, type, action, reason |
| 4 | Import | Disabled with the reason while rejects remain |
| 5 | Export | CSV / XLSX / PDF = the screen |

### T-01.7 Step 5 — import and reconcile

![Move to Numo9 — import and reconcile](wireframes/t01-706-import-reconcile.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Progress | Type, rows, ETA; notification when done |
| 2 | Hero difference | 0.00 green, otherwise amber with Explain |
| 3 | Month strip | `[` `]`; first month with a difference highlighted |
| 4 | Comparison | By code, opening / movement / closing |
| 5 | Drill-down | Source rows and Numo9 records side by side (D) |

### T-01.8 Step 6 — finalise and lock, import history

![Move to Numo9 — finalise](wireframes/t01-707-finalise-history.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Preconditions | Difference 0.00, 0 rejects, all decisions, GIFI unmapped 0; blocked with the reason |
| 2 | Lock dates | Per module at the conversion date |
| 3 | Typed confirmation | FINALISE; owner notified |
| 4 | History | Audit report per batch; Undo until finalised |

## D-08 · Online invoice pay link (D-08-T01)

Phase 4, deliverable D-08 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
D-08 card; [EXTRA E7] QR on the PDF; builds on P-02's pay page and its frames 610–613). Low-fidelity
frames 630–632: the "Pay now" block in the invoice, reminder and statement emails, the reserved
payment box with QR on the invoice PDF (current and superseded revision), and the pay link on the
invoice page with the pay-link settings. Same conventions as above; sample: Maple & Pine Supply Co.
invoices Birch Lane Bakery Ltd. — invoice 101 ($1,130.00) revised to 101-1 ($1,017.00).

**UNDERSTAND.** Today invoices are emailed with a "View invoice" link and a PDF with a cheque
pay-advice slip only; P-02 built the pay page and pay links, but a link must be created by hand and
copied into an email. D-08 puts one **chain pay link** per invoice on every channel the customer
already receives — email, reminder, statement, PDF (with QR) — and keeps it the same across
revisions: it always pays the current revision (P-02 resolves it and shows the "updated to 101-1"
banner). It is included only when online payments are active and the invoice is approved, and the
organisation, a contact or one invoice can turn it off.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for D-08-T02 … T09):

- **One chain link per invoice**, created on approval when online payments are active; never
  regenerated on revision — 101, 101-1 and 101-2 print and email the same URL.
- **Pay now block** under the amount due in the invoice, reminder and statement emails: heading
  "Pay online", the methods, one button stating the amount ("Pay $1,017.00 now"), "Always pays the
  current version of the invoice"; the plain-text part carries the URL. EN / FR wording per the
  email's language.
- **PDF payment box** reserved under the totals and above the pay-advice slip, never split across
  pages: QR (error correction M, quiet zone 4 modules) + short URL + amount due. A superseded
  revision's PDF keeps the same link and says it pays the current version.
- **Statement link** pays the open invoices **oldest first**; the statement email shows the total.
- **Not shown** when online payments are off, the invoice is a draft / void / paid, or the pay link
  is turned off: invoice toggle → contact override → organisation default (on).
- **Invoice page**: link status chip (active, not included, online payments off, paid, revoked),
  Copy link (announced to screen readers), QR preview, views, the per-invoice toggle.

### D-08.1 Pay now block in emails

![Pay now block in invoice, reminder and statement emails](wireframes/d08-630-email-pay-now.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Pay now block | Heading, methods, one button with the amount, "always the current version" |
| 2 | Plain-text part | "Pay online: <URL>" for mail apps without HTML |
| 3 | French | Same block in fr-CA wording and number format |
| 4 | Not shown | Gateway off, not approved / void, nothing owing, link turned off |

### D-08.2 PDF payment box with QR

![Invoice PDF payment box with QR](wireframes/d08-631-pdf-payment-box.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Payment box | Reserved under the totals, Letter / 1 in margins, never split across pages |
| 2 | QR code | Decodes to the chain link; error correction M |
| 3 | Pay advice | Kept for cheque payers, below the box |
| 4 | Superseded PDF | Same link; pays the current revision (P-02 banner) |

### D-08.3 Invoice page pay link and settings

![Invoice page pay link and pay-link settings](wireframes/d08-632-invoice-pay-link-panel.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Status | Active, not included, online payments off, paid, revoked |
| 2 | Copy link | Copies the chain URL; "Copied" announced |
| 3 | QR preview | The code printed on the PDF; views and last viewed |
| 4 | Invoice toggle | Include on this invoice's emails and PDF; shows the inherited default |
| 5 | Organisation default | Settings ▸ Payments: include pay links (on by default) |
| 6 | Contact override | Use organisation default / Always include / Never include |

## P-04 · PAD mandates & recurring billing (P-04-T01)

Phase 4, deliverable P-04 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
P-04 card; gap 13; builds on P-01 / P-02 and D-08's settings). Low-fidelity frames 640–642: the
public mandate setup page and its outcomes, the contact's "Payment method on file" panel, and the
"Collect automatically" toggles with the retry settings. Same conventions as above; sample: Maple &
Pine Supply Co. collects Birch Lane Bakery Ltd.'s monthly recurring invoice by pre-authorized
debit.

**UNDERSTAND.** Recurring invoices (D-04) are generated and approved on schedule but someone still
has to chase each payment. P-04 lets the customer authorize a pre-authorized debit (ACSS Debit,
Canadian PAD) or a card once, on a public page — Stripe collects the bank or card details and shows
the PAD agreement, Numo9 keeps only Stripe's ids, the status, the last 4 digits and the bank name —
and then charges each approved invoice with "Collect automatically" on, once per invoice revision
per day, through the P-02 posting path, retrying per the organisation's policy and telling the
organisation and the payer when it fails.

**Sign-off: pending — review with project lead.** No Figma access was available for this task; the
SVG frames import into Figma as editable layers.

Rules fixed here (binding for P-04-T02 … T13):

- **Mandate page** (public, mobile first): organisation header, bank (PAD) / card choice, Stripe's
  element in setup mode with the PAD agreement, one primary "Authorize debits" button, trust note,
  live status; outcomes: authorized, verification pending (micro-deposits), link expired / used,
  already set up (a new one replaces it).
- **Payment method on file** on the contact: method, bank or brand and last 4, status chip (active,
  setup link sent, verification pending, revoked, none), Remove, Send / Copy setup link, the
  contact's "Collect automatically" switch; failed collections with their retry state.
- **Collect automatically**: invoice → recurring invoice → contact → organisation (off by
  default); only approved invoices with a balance and an active method on file are charged, at most
  once per invoice revision per day.
- **Retries**: organisation setting (default 2 retries, 3 days apart); after the last one: stop,
  notify owners and admins, email the customer a pay link. A mandate revoked by the customer turns
  automatic collection off and notifies the organisation.
- **Never stored or logged**: account, transit or institution numbers, card numbers — Stripe keeps
  them.

### P-04.1 Mandate setup page

![Mandate setup page](wireframes/p04-640-mandate-setup.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Header | Organisation and the contact the authorization is for |
| 2 | Method | Bank account (PAD, CAD) or card |
| 3 | Stripe element | Setup mode; bank login or numbers entered at Stripe; PAD agreement text |
| 4 | Authorize | One primary button; disabled while working |
| 5 | Status | Live region (ready, working, done, error) |
| 6–9 | Outcomes | Authorized; verification pending; link expired / used; already set up |

### P-04.2 Contact — payment method on file

![Contact payment method on file](wireframes/p04-641-contact-payment-method.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Panel | Payment method on file |
| 2 | Method | Bank / brand, last 4, status chip, Remove (detached at Stripe) |
| 3 | Auto-collect | The contact's "Collect automatically" switch |
| 4 | Setup link | Send (email in the contact's language) or copy; expiry |
| 5 | States | Setup link sent, verification pending, revoked (auto-collect off + notice), none |
| 6 | Failures | Failed collections with retry number and next date, or stopped |

### P-04.3 Collect automatically and retries

![Collect automatically toggles](wireframes/p04-642-auto-collect-toggles.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Recurring invoice | "Collect automatically" on the template; the method on file, or the setup shortcut |
| 2 | Invoice | Toggle with where the value comes from; debit pending chip |
| 3 | Settings | Retries (default 2) and days between them (default 3); what happens after |

## O-05 · Client portal (O-05-T01)

Phase 4, deliverable O-05 (`docs/phase_plans/Phase_4_Practice_Payments_Tax_Payments_and_Website.md`,
O-05 card; gaps 41, 6 / 14, D-03b revision visibility). Low-fidelity frames 640–643 for the portal
shell and its home ("What needs you"), the 360 px phone layout with the navigation drawer and the
organisation switcher, the Money section (invoices with revisions, tax payments, loans) with the
Account panel and an explicit gate panel, and the action screens (approvals, signature, documents,
messages) with the "view as client" banner. Same conventions as above. Sample data continues O-01 …
O-04 (Lakeview CPA, Ontario; client Maple & Pine Supply Co., owner Ana Ruiz). Xero has no client
portal tied to the practice (card "current behaviour"), so the design is original.

**Sign-off: pending — review with project lead.** No Figma access was available for this task.

UNDERSTAND note (O-05) — owner jobs-to-be-done:

- **Who:** the people of an organisation (owners first, then admins and the other organisation
  roles) who are members with portal access; practice staff assigned to the organisation, who may
  open the portal "as the client" read-only. Several organisations per person (switcher).
- **Jobs to be done:** (1) *"Tell me what needs me and let me do it in one click"* — sign the
  engagement letter, approve a bill / pay run / tax payment within my limit, answer my accountant's
  document requests, fix a failed Numo9 payment; (2) *"How is my business doing right now?"* —
  cash, what customers owe, what I owe, the next tax deadline; (3) *"Show me the invoice my customer
  sees"* — the current revision, its pay link, earlier versions marked superseded; (4) *"Talk to my
  accountant in one place"* — a thread per subject with files; (5) *"What am I paying Numo9 for?"*
  — package, products, renewal, trial days, invoices; what a locked area needs.
- **What exists:** O-02 engagement letters and click-to-sign (`signature_flow`, evidence and
  certificate), O-03 document requests and the `PortalChecklist`, O-04 deadlines and the
  `MiniCalendar`, G-09 tax payments (`portal_summary`, `PortalTaxPayments`), D-03b revisions and
  `RevisedBadge`, P-02 pay links, U-03 entitlements (mode, reason, products, features), U-04
  subscription overview and platform invoices, FN-05 loan schedule summary and interest report, the
  A-03 approval limits and the C-04 approvals inbox, A-06 documents, A-07 notifications.
- **Rules:** a portal user sees only their own organisation; every figure comes from the service the
  full app uses (no separate math); approvals keep the A-03 limits and segregation of duties;
  messages are per organisation thread with the assigned practice; trial / grace / read-only never
  block reading; a gated area shows a panel, never a redirect; "view as client" is read-only and
  audited.

Rules fixed here (binding for O-05-T02 … T20):

- **Shell:** `/portal/<org>/…`; at most **six** navigation items — Home, To approve, Money,
  Documents, Messages, Account (loans, invoices and tax payments are tabs of Money; the package and
  notification settings are tabs of Account). Counts are text badges. Person without portal access
  to the organisation → the not-found page (no hint the organisation exists).
- **Home:** greeting and "*n* things need you", four KPI tiles (cash, owed to you, to pay, next
  deadline), large action cards in priority order (signatures, approvals, document requests, tax
  payments, invoices to approve or pay, subscription issues), each with one primary button; empty
  state "You're all caught up"; the deadlines mini-calendar on the side (below on phones).
- **Money:** invoices show the current revision's number with the *Revised* badge and a link to
  superseded versions, which open read-only with a "Superseded" watermark; "Copy pay link" for
  invoices with an active P-02 link. Tax payments: "Approve & pay" only for people who may approve,
  a view-only sentence otherwise. Loans: balance, next payment, interest year to date.
- **Account:** package, products, interval and renewal, trial days, founding badge, feature
  matrix, Numo9 invoices; gate panels name the product and the packages that include it, with
  *Compare packages*.
- **Banners:** trial (days left, choose a package), grace (payment failed, update payment),
  read-only (what still works: view and export; what to do); "Viewing as client" with Exit.
- **Mobile:** one column at 360 px, tiles 2 × 2, every target ≥ 44 px, no horizontal scroll.

### O-05.1 Shell and home (desktop)

![Client portal home, desktop](wireframes/o05-640-portal-home-desktop.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Shell | Organisation switcher, six navigation items, the person and role |
| 2 | State banner | Trial / grace / read-only: explain and one action; never blocks reading |
| 3 | Greeting | "*n* things need you" — the action feed's count |
| 4 | KPI tiles | Cash, owed to you, to pay, next deadline (the dashboard's services) |
| 5 | Action cards | Priority order; one primary button each, straight to the action |
| 6 | Empty state | "You're all caught up" |
| 7 | Mini-calendar | O-04-T16 `MiniCalendar` |

### O-05.2 Phone (360 px), navigation and organisation switcher

![Client portal on a phone](wireframes/o05-641-portal-mobile-nav.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Banner | Compact state banner |
| 2 | Cards | Full-width buttons; tiles 2 × 2 |
| 3 | Drawer | The same six items; badges as text |
| 4 | Switcher | Only organisations with portal access |

### O-05.3 Money and Account

![Client portal money and account](wireframes/o05-642-portal-money-account.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | Tabs | Invoices, Tax payments, Loans |
| 2 | Invoice row | Current number + *Revised*; "Revised → 101-1"; copy pay link |
| 3 | Superseded | Read-only with watermark, link to the current version |
| 4 | Tax payments | Approve & pay for authorised roles; view-only sentence otherwise |
| 5 | Loans | Balance, next payment, interest year to date (FN-05) |
| 6 | Package | Package, products, renewal, trial days, founding badge, invoices |
| 7 | Gate panel | Product, packages that include it, Compare packages — no redirect |

### O-05.4 Approvals, signature, documents, messages

![Client portal approvals and signature](wireframes/o05-643-portal-approvals-sign-messages.svg)

| Marker | Region | Behaviour |
|---|---|---|
| 1 | View as client | Read-only banner for practice staff; writes blocked; Exit |
| 2 | Approvals | Bills, pay runs, tax payments, engagements; over-limit message names the next approvers |
| 3 | Signature | Letter facts, consent text, typed name, Sign; evidence summary afterwards |
| 4 | Documents | The O-03 checklist embedded; signatures waiting and signed letters |
| 5 | Messages | Threads with unread counts, messages with attachments |
