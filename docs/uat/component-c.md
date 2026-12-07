# UAT scripts — Component C · General ledger and journal entries

Chart of accounts, the posting engine, journal types and controls, approval and recurring
journals, conversion balances, period close and year-end, find and recode. User guides:
`docs/user-guide/journal-types-and-controls.md`, `journal-approval-and-recurring.md`,
`conversion-balances.md`, `period-close-and-year-end.md`, `find-and-recode.md`. Data set and
conventions: [UAT test scripts](index.md).

## C-01 · Chart of accounts

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-01-AC1 | template loads with 0 unmapped GIFI accounts | 1. Create a new organisation (Ontario) from the organisation switcher; the Canadian chart template loads.<br>2. Open `/o/<org>/tax/gifi` (GIFI mapping) and filter **Unmapped**.<br>3. Open `/o/<org>/accounting/chart-of-accounts` and check Inventory, intangibles and the tax control accounts. | New organisation, province ON.<br>Automated: `backend/tests/test_ledger_template.py` | 0 unmapped accounts; Inventory is typed *Inventory*; intangibles sit under non-current assets; GST/HST payable, ITC receivable, PST payable, QST payable and QST ITR are separate control accounts; expense accounts default to the home-province purchase code (HST 13 %), never Exempt. | gap-29, gap-30, gap-45 |
| C-01-AC2 | a system account cannot be archived | 1. At `/o/<org>/accounting/chart-of-accounts`, open *Accounts receivable* (system account) and choose **Archive**.<br>2. Try the same on an ordinary expense account with a zero balance, then on one with a balance. | Automated: `backend/tests/test_ledger_guards.py` | The system account can't be archived (the action is refused with the reason); the zero-balance expense account archives; the account with a balance is refused ("balance must be 0"). | gap-29 |
| C-01-AC3 | renumbering updates every reference | 1. Open the expense account *6080 Office supplies* (used on bills and journals) and change its code to 6085.<br>2. Open a bill and a journal that use it, the trial balance and the GIFI mapping. | Account with posted lines.<br>Automated: `backend/tests/test_ledger_renumber.py` | Every document, report and mapping shows 6085 at once (references are by the account, not its code); the change is in the audit log; a code already in use is refused. | gap-29 |

## C-02 · Journal entry posting engine

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-02-AC1 | unbalanced rejected | 1. At `/o/<org>/accounting/journals/new` enter a debit of 100.00 to 6080 Office supplies and a credit of 99.99 to 2010 Accrued liabilities.<br>2. Choose **Post journal**. | Automated: `backend/tests/test_ledger_validation.py` | The difference (0.01) is listed under the lines before posting and the post is refused; nothing is written. | — |
| C-02-AC2 | 1,000 concurrent postings produce gap-free sequence | 1. Open the CI run of `tests/test_ledger_sequence.py` (concurrent allocations on PostgreSQL).<br>2. On staging, open `/o/<org>/reports/journal-report` sorted by number for the UAT day. | Automated: `backend/tests/test_ledger_sequence.py` | The test's concurrent postings get consecutive numbers with no gap and no duplicate; the journal report on staging shows consecutive numbers. | — |
| C-02-AC3 | trial balance of each book sums to zero | 1. Open `/o/<org>/reports/trial-balance` with **Book: Accounting**, then **Book: Tax**. | Maple & Pine at today.<br>Automated: `backend/tests/test_ledger_trial_balance.py` | Debits equal credits in each book (difference 0.00). | — |

## C-03 · Journal types, contacts on lines and negative-balance controls

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-03-AC1 | a journal crediting Petty Cash below zero is blocked for non-advisers and warned for advisers | 1. As the Maple & Pine **Admin** (not an adviser), create a journal crediting Petty Cash 1,294.17 and debiting 6080 Office supplies (Petty Cash holds 300.00).<br>2. Choose **Post journal**.<br>3. As the practice **Accountant** (adviser), open the same draft and post it. | Petty Cash balance 300.00 → −994.17.<br>Automated: `backend/tests/test_ledger_cash_override.py` | The bank line shows the chip "Petty Cash would be −994.17 on …"; the Admin is blocked ("A journal can't take a bank or cash account below zero…"); the adviser gets a dialog asking for a reason of at least 10 characters and the journal posts with the reason stored in the audit log. | gap-33, gap-56 |
| C-03-AC2 | an expense journal without attachment refused when the rule is on | 1. GMA turns on the organisation setting `journal_expense_requires_attachment` for Maple & Pine on staging (there is no screen for it in this release).<br>2. At `/o/<org>/accounting/journals/new` post a journal debiting 6080 Office supplies 50.00, crediting 2010 Accrued liabilities, without a document.<br>3. Drop a receipt PDF on **Supporting documents** and post again. | Automated: `backend/tests/test_ledger_policy_expense.py` | Without a document the journal is refused (the documents area is outlined in red and the message names the rule); with the receipt it posts. | gap-33 |

## C-04 · Manual, recurring and approval workflow

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-04-AC1 | recurring JE created once per period | 1. At `/o/<org>/accounting/journals/recurring` create a monthly recurring journal "UAT rent accrual" starting the 31st of last month (preview the next dates).<br>2. Let the hourly tick run (or GMA runs it twice on staging).<br>3. Open `/o/<org>/accounting/journals` filtered by the narration. | 2,000.00 monthly, day 31.<br>Automated: `backend/tests/test_recurring_generation.py` | Exactly one journal per occurrence, even after the tick runs twice; month-end dates clamp (31 Jan → 28/29 Feb). | — |
| C-04-AC2 | self-approval impossible | 1. GMA sets the organisation setting `journal_approval_threshold` to 1,000.00 for Maple & Pine on staging (no screen for it in this release).<br>2. At `/o/<org>/accounting/journals/new`, as the Admin, write a 1,500.00 journal and **Submit for approval**.<br>3. As the same Admin, open it and try **Approve and post**.<br>4. As the Owner, approve it. | Threshold 1,000.00; journal 1,500.00.<br>Automated: `backend/tests/test_journal_approval.py` | The author can't approve (refused: `ledger.journal.self_approval`, the button isn't offered); posting it directly is refused (*Approval required*); the Owner's approval posts it. | gap-33, gap-36 |

## C-05 · Conversion balances

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-05-AC1 | conversion cannot be finalised while difference ≠ 0.00 | 1. In a new organisation open `/o/<org>/accounting/conversion` and follow **Conversion date → Bank and cash → Open invoices → Open bills → Other balances → Review and finalise**.<br>2. Enter balances whose debits exceed credits by 125.40.<br>3. Choose **Finalise**. | Conversion date 1 Jan 2026; unbalanced by 125.40.<br>Automated: `backend/tests/test_conversion_finalise.py` | Finalise is refused; nothing is posted and no "historical adjustment" is created silently. | gap-47 |
| C-05-AC2 | the blocked state names the difference | 1. On the **Review and finalise** step of the same conversion, read the summary.<br>2. Correct the balance and finalise. | Automated: `backend/tests/test_conversion_difference.py` | The step shows "Difference 125.40" (debits, credits and the difference) and, if AR/AP don't equal their open documents, names the control line; after the correction one opening journal posts and the option to lock balances moves the GL, AR and AP lock dates to the conversion date. | gap-47 |

## C-06 · Period close and year-end

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-06-AC1 | closed-period posting blocked | 1. Open `/o/<org>/accounting/period-close`, read the checklist for January 2026 and **Close** January for the general ledger.<br>2. Post a journal dated 15 January 2026 (as Owner and as the adviser). | Automated: `backend/tests/test_period_close_service.py` | Both are refused: the period is *Closed* — nothing dated in it posts in that module, by anyone; reopening needs an adviser and a reason (audited). | — |
| C-06-AC2 | year-end roll correct on fixture | 1. Open the CI run of `tests/test_year_end_fixture.py`.<br>2. On a copy of Maple & Pine for 2025 (staging), choose **Close the fiscal year** 2025, then open the 2026 opening balance sheet. | Automated: `backend/tests/test_year_end_fixture.py` | A closing journal per book on 31 Dec moves the year's net income to Retained earnings (accounting and tax each with its own net income); income and expense accounts open 2026 at zero; closing again is refused. | — |

## C-07 · Find and recode with undo

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| C-07-AC1 | recode of 500 lines produces one audit batch | 1. Open `/o/<org>/accounting/recode`; find lines on 6080 Office supplies from supplier Toronto Hydro Services (sample) in 2026 (GMA seeds 500 such lines on staging).<br>2. Choose the new account 6120 Utilities, **Preview the recode**, then recode.<br>3. Open the audit log. | 500 posted lines.<br>Automated: `backend/tests/test_recode_execute.py` | The preview shows before / after with unchanged totals; the recode runs as one batch (background job above 200 lines); the audit log shows one batch with 500 line changes; the batch report exports as CSV / Excel / PDF. | gap-35 |
| C-07-AC2 | undo restores every line | 1. In the recode history, open the batch and choose **Undo**.<br>2. Run the same find again on 6080. | Automated: `backend/tests/test_recode_undo.py` | All 500 lines are back on 6080 with their original coding; undo is refused (listing why) if a line is in a locked or filed period since. | gap-35 |
