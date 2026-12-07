# Training plan

Role-based training so every kind of user can work in Numo9 from day one (Phase 5, T-03).
Recorded sessions of 5–15 minutes per chapter, with captions and a transcript, published in the
in-app **Help › Training** library; quick-reference cards (PDF) per role; live Q&A sessions at
go-live. Every recording uses the **training organisation** (demo data only — never real client
data on screen), prepared and reset with `manage.py seed_training_org`.

## Roles × modules { #matrix }

● = core for the role (must watch) · ○ = optional · — = not relevant

| Module (session) | Platform owner | Practice admin | Accountant | Payroll specialist | Org owner | Org user | Employee |
|---|---|---|---|---|---|---|---|
| S01 Platform console | ● | — | — | — | — | — | — |
| S02 Practice workspace | ○ | ● | ● | ○ | — | — | — |
| S03 Move from Xero | ○ | ● | ● | — | ○ | — | — |
| S04 Core books | — | ○ | ● | — | ○ | ● | — |
| S05 Sales tax | — | ○ | ● | — | ○ | — | — |
| S06 Two books, CCA, corporate tax, Sheets | — | ○ | ● | — | — | — | — |
| S07 Inventory and finance | — | — | ● | — | ○ | ○ | — |
| S08 Payroll and HR | — | ○ | ○ | ● | ○ | — | — |
| S09 Owner portal and employee self-service | — | — | ○ | ○ | ● | ○ | ● |
| S10 SaaS administration | ● | ○ | — | — | ○ | — | — |

Every role has at least one core session.

## Sessions { #sessions }

| Id | Session | Script | Chapters | Recording length | Live Q&A |
|---|---|---|---|---|---|
| S01 | Platform console: packages and prices, founding counter, demo manager, support sign-in audit, feature flags, monitoring and backups | [Script](scripts/s01-platform-owner.md) | 6 | 35 min | 30 min |
| S02 | Accountant workspace: directory, groups and tags, saved views, bulk edit, practice home, staff assignment | [Script](scripts/s02-accountant-workspace.md) | 6 | 30 min | 30 min |
| S03 | Move from Xero: wizard, mapping review, reconciliation, finalise | [Script](scripts/s03-move-from-xero.md) | 5 | 30 min | 30 min |
| S04 | Core books: chart of accounts, journals, sales incl. revision 101-1, purchases with 3-way match, banking without feeds, rules, reconciliation | [Script](scripts/s04-core-books.md) | 7 | 50 min | 45 min |
| S05 | Tax: codes and place of supply, GST/HST and QST returns, cycle switch, out-of-cycle, stop/restart, tax payments | [Script](scripts/s05-tax.md) | 6 | 40 min | 30 min |
| S06 | Two books, CCA (incl. full CCA as a loss), corporate tax, adjusted TB, Sheets | [Script](scripts/s06-two-books.md) | 5 | 40 min | 30 min |
| S07 | Inventory, analytics, EOQ, pricing; loans | [Script](scripts/s07-inventory-finance.md) | 5 | 35 min | 20 min |
| S08 | Payroll and HR: CRA tables, worker classification, pay run, remittance, slips | [Script](scripts/s08-payroll.md) | 6 | 45 min | 30 min |
| S09 | Org owner and portal: dashboard, approvals, subscription, paying invoices and taxes; employee self-service | [Script](scripts/s09-owner-and-employee.md) | 5 | 25 min | 20 min |
| S10 | SaaS administration: subscriptions, trials, dunning, cancellation and export | [Script](scripts/s10-saas-admin.md) | 4 | 20 min | 20 min |

Total recordings ≈ 5 h 50 min; live Q&A ≈ 4 h 45 min, grouped by audience over go-live week.

## Paths per role { #paths }

| Role | Watch (in order) | Time |
|---|---|---|
| Platform owner | S01, S10 (+ S02, S03 optional) | 55 min |
| Practice admin | S02, S03 (+ others optional) | 1 h |
| Accountant | S02, S03, S04, S05, S06, S07 | 3 h 45 min |
| Payroll specialist | S08 (+ S02 optional) | 45 min |
| Organisation owner | S09 (+ S04 optional) | 25 min |
| Organisation user | S04 | 50 min |
| Employee | S09 chapter "Employee self-service" | 5 min |

## Quick-reference cards { #quickref }

One or two pages per role, generated from these pages as PDFs (`python tools/docs/build_pdf.py
--kind quickref`; a card over two pages fails the build) and attached to each release:
[platform owner](quickref/platform-owner.md) · [practice admin](quickref/practice-admin.md) ·
[accountant](quickref/accountant.md) · [payroll specialist](quickref/payroll-specialist.md) ·
[organisation owner](quickref/org-owner.md) · [organisation user](quickref/org-user.md) ·
[employee](quickref/employee.md).

## Rules { #rules }

- Record after the UAT freeze (T-02 day 1); a feature that changes afterwards gets only its
  chapter re-recorded.
- Captions (English) are reviewed by a person; French versions follow in Phase 6.
- Recordings, transcripts, quick-reference PDFs and the attendance log go into the acceptance
  package (Agreement 5.3).
