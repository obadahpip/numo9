# UAT scripts — Component F · Banking

Bank, credit-card and cash accounts that work without a feed, statement import, bank rules,
optional reconciliation, transfers and the negative-balance controls. User guides:
`docs/user-guide/bank-accounts-without-feeds.md`, `reconciliation-is-optional.md`,
`negative-cash.md`. Data set and conventions: [UAT test scripts](index.md).

## F-01 · Never-locked bank, credit-card and cash accounts

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-01-AC1 | a new organisation records a spend-money transaction from a new chequing account with no import and no reconciliation and sees it on the Balance Sheet | 1. Create a new organisation; open `/o/<org>/banking` and add a bank account of type **Chequing** ("TD Business Chequing").<br>2. Record **Spend money** (`/o/<org>/banking/spend`) of 113.00 incl. HST to 6080 Office supplies.<br>3. Open `/o/<org>/reports/balance-sheet`. | New organisation, no plan add-on, no feed.<br>Automated: `backend/tests/test_banking_gap27.py` | The account is created in seconds with its ledger account and the full type list (Chequing, Savings, Credit card, Line of credit, Loan, Cash / Petty cash, Clearing); the spend posts at once (Dr 6080 100.00, Dr ITC 13.00, Cr chequing 113.00) and the chequing balance −113.00 shows on the balance sheet — no import, no reconciliation, no plan gate. | gap-27 |
| F-01-AC2 | deleting an account with transactions is refused | 1. Try to delete the chequing account of F-01-AC1.<br>2. Archive it instead. | Automated: `backend/tests/test_banking_lifecycle.py` | Deleting is refused ("has transactions") and archiving is offered; an account without transactions can be deleted. | — |
| F-01-AC3 | an organisation with no bank account at all gets a persistent set-up prompt (not a hard block) | 1. Create another new organisation; do not add a bank account.<br>2. Open the dashboard, `/o/<org>/banking`, and create an invoice and a manual journal. | Automated: `backend/tests/test_banking_gap27.py` | A set-up prompt to add a bank account stays visible on the dashboard and banking page until one exists; every other action works (no hard block). | gap-27 |

## F-02 · Statement import (CSV / OFX / QFX / QBO / XLSX)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-02-AC1 | same file twice adds zero lines | 1. At `/o/<org>/banking/<account>/import` upload an RBC CSV export of last month for RBC Business Chequing; the RBC mapping is detected; preview and commit.<br>2. Upload the same file again and preview. | RBC CSV (and an OFX of the same period).<br>Automated: `backend/tests/test_banking_statement_regression.py` | The second preview shows every line as *duplicate* and committing adds 0 lines; an overlapping OFX adds only its new lines. | — |

## F-04 · Bank rules

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-04-AC1 | rule order respected | 1. At `/o/<org>/banking/rules/new` create rule A "contains HYDRO → 6120 Utilities" and rule B "regex `^TORONTO HYDRO` → 6080 Office supplies"; order B above A.<br>2. Apply rules to the imported lines.<br>3. Swap the order and apply to a new line. | Statement line "TORONTO HYDRO 0425".<br>Automated: `backend/tests/test_bank_rule_engine.py` | The first matching rule in order wins (B, then A after the swap); the line shows which rule applied and which other rule it shadowed. | gap-28 |
| F-04-AC2 | preview shows affected historical lines | 1. On a rule with conditions *does not contain* "REFUND" and amount between 50.00 and 500.00 and a 60 % / 40 % allocation, choose the preview (last 90 days). | Automated: `backend/tests/test_bank_rule_preview.py` | The preview lists the historical lines the rule would code, with the allocation (fixed lines first, the remainder by percentage, rounding on the last line), and writes nothing. | gap-28 |

## F-05 · Optional reconciliation

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-05-AC1 | reconciled balance equals statement balance | 1. Turn reconciliation on for RBC Business Chequing (`/o/<org>/banking/<account>/reconcile`), match last month's statement lines (1:1, one deposit to two invoices with **Find & match**, one split).<br>2. Open the reconciliation report (`/o/<org>/banking/<account>/reconcile/report`) and export it. | Statement closing balance from the OFX.<br>Automated: `backend/tests/test_reconciliation_report.py` | The report shows statement balance = reconciled ledger balance, with the unreconciled lines listed; a second account left *not reconciled* posts and reports normally. | — |
| F-05-AC2 | a line matched once only | 1. Try to match an already matched statement line to another transaction.<br>2. Unreconcile it (reason), then match it again. | Automated: `backend/tests/test_reconciliation_match.py` | The second match is refused (already matched); unreconcile is audited and frees the line; amounts that don't equal to the cent are refused. | — |

## F-06 · Transfers

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-06-AC1 | nets to zero in the GL | 1. At `/o/<org>/banking/transfer` choose the preset **Fund petty cash**: 1,000.00 from RBC Business Chequing to Petty Cash.<br>2. Open the transfer's journal and `/o/<org>/reports/general-ledger` for both accounts. | Automated: `backend/tests/test_banking_transfer_functional.py` | One journal Dr Petty Cash 1,000.00 / Cr Chequing 1,000.00, net zero; both sides show the transfer and match each other; voiding reverses it. | — |

## F-07 · Negative-balance and cash controls

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| F-07-AC1 | the teardown scenario (Petty Cash −994.17) is caught at entry and listed by the exceptions engine | 1. At `/o/<org>/banking/settings` check the negative-balance policy per account type (cash: block for people who aren't advisers).<br>2. Enter the teardown journals (417.22 and 576.95 out of Petty Cash, Petty Cash holding 0.00) as the Admin, then as the adviser with a reason.<br>3. Open `/o/<org>/accounting/assurance` and `/o/<org>/reports/balance-sheet`. | Teardown fixture amounts 417.22 + 576.95 = 994.17.<br>Automated: `backend/tests/test_banking_cash_teardown.py` | The Admin is blocked at entry with the projected −994.17 and suggested remedies (transfer from a funded account, shareholder loan); the adviser posts with the reason (audited); the exceptions engine lists *negative cash* on Petty Cash; the balance sheet presents the overdrawn amount under current liabilities. | gap-27, gap-33, gap-36, gap-56, gap-59 |
