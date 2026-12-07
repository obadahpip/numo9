# UAT scripts — Component K · Reporting (two books)

The report engine, the core financial statements, AR / AP reports, budgets, the organisation
dashboard, management packs and engagement templates, the two-book engine, the tax-purpose
statements, the exceptions engine and the adjusted trial balance. User guides:
`docs/user-guide/how-the-two-books-work.md`, `budgets.md`, `management-packs.md`,
`tax-statements.md`, `adjusted-trial-balance.md`; reference `docs/reference/assurance-rules.md`.
Data set and conventions: [UAT test scripts](index.md).

## K-01 · Report engine

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-01-AC1 | 12-month report on a 100k-line GL renders under 3 s (p95) | 1. GMA seeds the report-performance books on staging (`manage.py seed_report_books`, 100,000 lines) and runs the perf target (`make perf-reports`).<br>2. In that organisation open `/o/<org>/reports/profit-and-loss` with 12 monthly columns and time it. | Automated: `backend/tests/test_report_aggregation_performance.py` | The k6 summary shows p95 < 3 s for the 12-month report; on screen it renders within 3 seconds. Attach the summary. | — |
| K-01-AC2 | a numeric-only legal name is rejected at settings | 1. At `/o/<org>/settings/general` set the legal name to "1001633222" and save.<br>2. Set "Maple & Pine Supply Co. Ltd." and print the balance sheet PDF. | Automated: `backend/tests/test_report_legal_name.py` | "1001633222" is refused with a message naming it; with a real name every statement header prints the display name and the legal name. | gap-55 |

## K-02 · Core financial statements (accounting book)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-02-AC1 | BS balances | 1. Open `/o/<org>/reports/balance-sheet` as at today (accounting book) and as at 31 Dec 2025. | Automated: `backend/tests/test_report_statements_integrity.py` | Assets = Liabilities + Equity on both dates; the Assets, Liabilities and Equity sections always print (empty ones say "no activity"); an overdrawn bank shows under current liabilities; contra accounts sit beside their assets. | gap-55, gap-56 |
| K-02-AC2 | P&L net income equals change in retained earnings | 1. Run `/o/<org>/reports/profit-and-loss` for 2026 year to date.<br>2. Run `/o/<org>/reports/retained-earnings` (movements in equity) for the same period. | Automated: `backend/tests/test_report_retained_earnings.py` | The P&L net income equals the change in retained earnings (current-year earnings) for the period. | — |
| K-02-AC3 | every figure drills down | 1. On the P&L, click Sales; on the balance sheet click Accounts receivable; on `/o/<org>/reports/trial-balance` (sorted by code, opening / movement / closing) click a movement.<br>2. Open `/o/<org>/reports/cash-flow` (indirect) and `/o/<org>/reports/cash-flow-direct`; `/o/<org>/reports/journal-report` with the order direction switched. | Automated: `backend/tests/test_report_drill.py` | Each figure opens the lines behind it and they sum to the figure; the TB is sorted by code with three column groups; both cash-flow methods exist; the journal report sorts ascending or descending. | gap-54, gap-57, gap-58 |

## K-03 · Receivables / payables reports

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-03-AC1 | aging total equals control balance | 1. Run `/o/<org>/reports/aged-receivables-summary` and `/o/<org>/reports/aged-payables-summary` as at today.<br>2. Compare with 1100 and 2000 on the trial balance. | Automated: `backend/tests/test_report_aging_property.py` | The AR aging total equals 1100 Accounts receivable and the AP aging total equals 2000 Accounts payable to the cent. | gap-54 |
| K-03-AC2 | reconciliation report shows zero difference on fixtures and names the offending journal when not | 1. Run `/o/<org>/reports/ar-control-reconciliation`.<br>2. Post a manual journal straight to 1100 without a contact (as an adviser) and run it again. | Automated: `backend/tests/test_report_control_reconciliation.py` | Difference 0.00 on clean books; after the journal the difference equals its amount and the journal is named; same for `ap-control-reconciliation`. | gap-54 |

## K-04 · Budgets

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-04-AC1 | variance = actual − budget | 1. At `/o/<org>/accounting/budgets` create budget 2026 (fill from last year's actuals +5 %).<br>2. Run budget vs actual for Q1 and drill into a variance. | Automated: `backend/tests/test_budgets_variance.py` | Every line's variance = actual − budget with the favourable / unfavourable flag by account type; the actual drills to its lines. | — |

## K-05 · Dashboard

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-05-AC1 | dashboard figures equal report totals | 1. Open the organisation home `/o/<org>/home`: bank balances, cash in / out, invoices owed, bills to pay, upcoming tax and payroll deadlines, P&L snapshot, watchlist.<br>2. Compare each figure with its report (bank register, aging, P&L) for the same date. | Automated: `backend/tests/test_org_dashboard_data.py` | Each widget figure equals its report total; the bank balances widget is there by default; no advertising widget. | gap-04, gap-60 |
| K-05-AC2 | empty charts show 0, never "—k" | 1. Open the home of a new, empty organisation. | Automated: `backend/tests/test_org_dashboard_gaps.py` | Empty charts and tiles show 0 (or an empty-state message), never "—k". | gap-04 |

## K-06 · Management pack and adviser templates

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-06-AC1 | pack under 10 s | 1. At `/o/<org>/reports/packs` generate the standard pack for 2026 YTD (cover, P&L, balance sheet, cash flow, aging, notes); time it.<br>2. Publish it, post a journal, download the published PDF again. | Automated: `backend/tests/test_packs_generator.py` | The pack is ready in under 10 seconds (Letter, 1 in margins); a draft is watermarked; the published PDF doesn't change after new postings. | — |
| K-06-AC2 | templates editable per practice | 1. As the practice admin open `/o/<org>/reports/engagement-templates`; copy the Notice to Reader (Compilation, CSRS 4200) template to the practice and edit a paragraph with a placeholder.<br>2. Use it in a pack of another client of the practice. | Automated: `backend/tests/test_packs_template_models.py` | The practice version is used for every client of the practice (Numo9's own wording otherwise); an unknown placeholder is flagged before generating. | — |

## K-07 · Two-book engine

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-07-AC1 | accounting net income − tax adjustments = tax-book net income on every fixture | 1. Post a tax-adjustment journal (type **Tax adjustment**): add back 50 % of meals (6010) 400.00.<br>2. Run the P&L in the accounting book and in the tax book for the year. | Automated: `backend/tests/test_two_book_properties.py` | Tax-book net income = accounting net income + 400.00 (the adjustment); the property tests over random journals pass. | — |
| K-07-AC2 | the reconciliation report nets to zero against the two P&Ls | 1. Run `/o/<org>/reports/book-reconciliation` for the year. | Automated: `backend/tests/test_reports_book_reconciliation.py` | Each account's accounting balance + accounting-only − tax-only entries = its tax balance, with the journals that cause each difference; the total difference equals the two P&Ls' difference (nets to zero). | — |

## K-08 · Tax-purpose Balance Sheet and Income Statement with tax amount

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-08-AC1 | on the T2 fixture the tax IS shows net income for tax and the computed tax equal to the known answer | 1. On the T2 fixture corporation (G-08-AC1), open `/o/<org>/reports/tax-statements/income-statement/<year>` and `/o/<org>/reports/tax-statements/balance-sheet/<year>`. | Automated: `backend/tests/test_tax_statements_t2_fixture.py` | Amortization replaced by CCA, non-deductible items removed; net income for tax and the "Income tax" line (computed by G-08) equal the known answer; the tax balance sheet shows the current-tax liability. | — |
| K-08-AC2 | the side-by-side columns reconcile per line | 1. Switch the tax statements to **Side by side** (Accounting · Adjustments · Tax); export PDF / XLSX. | Automated: `backend/tests/test_tax_statements_side_by_side.py` | On every line accounting + adjustments = tax; each adjustment opens its journal; the export holds the same figures. | — |

## K-09 · Exceptions engine (assurance)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-09-AC1 | the teardown organisation's issues (negative petty cash, journal-only expenses, all-exempt tax, no BN, no lock date, 0 GIFI) are all flagged by the engine on the migrated fixture | 1. GMA loads the teardown fixture organisation on staging (REFINED-like, `tests/test_assurance_teardown.py` fixture) — or imports the teardown Xero export (T-01).<br>2. Open `/o/<org>/accounting/assurance`, run the rules, open each finding and its proposed fix. | Automated: `backend/tests/test_assurance_teardown.py` | Findings for negative petty cash, expense journals without contact / attachment, tax-exempt on taxable accounts, missing BN, missing lock date and unmapped GIFI — each with severity; fixable findings propose the correcting entry as a draft journal; the user-activity heatmap equals the audit counts. | gap-36, gap-53, gap-59 |

## K-10 · Adjusted trial balance

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| K-10-AC1 | adjusted TB equals TB + adjustments per line | 1. Open the adjusted trial balance (`/o/<org>/reports/adjusted-trial-balance`), add two proposed adjustments (an accrual in the accounting book, a reserve in the tax book).<br>2. Post the adjustments to their books from the working paper; export. | Automated: `backend/tests/test_adjustments_adjusted_tb.py` | Each line's adjusted balance = TB + its adjustments; posting creates the journals in the chosen book and the TB then equals the former adjusted column. | gap-57 |
