# UAT scripts — Component B · Contacts

The contact record (roles, province defaults, terms, credit limit, duplicates, merge), customer
and supplier statements, and contact import / export. Data set and conventions:
[UAT test scripts](index.md).

## B-01 · Contact model

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| B-01-AC1 | Quebec contact defaults to GST+QST | 1. At `/o/<org>/contacts/new` create customer "Café Rivière inc." with a billing address in Montréal, province QC.<br>2. Start a new invoice for it (`N I`) and add a line. | Province QC, postal code H2X 1Y4.<br>Automated: `backend/tests/test_contacts_gaps.py` | The contact's tax default derived from its province is GST + QST; on an invoice the line defaults to "GST 5 % + QST 9.975 % (Quebec) on sales" once Maple & Pine is QST-registered (Settings → Tax) — before that GST only, with the explanation chip saying why. | gap-09, gap-20 |
| B-01-AC2 | duplicate name/email/tax-ID warning while typing | 1. At `/o/<org>/contacts/new`, type the name "Lakeshore Hardwre" (typo).<br>2. Clear it and type the email priya@lakeshorehw.example.<br>3. Clear it and enter BN 151743408. | Existing contact Lakeshore Hardware Ltd. (BN 151743408).<br>Automated: `backend/tests/test_contacts_duplicates.py` | While typing, "Possible duplicates (1)" lists Lakeshore Hardware Ltd. for each of the three fields, with a link to open it; saving is still allowed (warning, not a block). | gap-20 |
| B-01-AC3 | merge preserves history inside a transaction | 1. Create a duplicate customer "Lakeshore Hardware" and one draft invoice for it.<br>2. Open Lakeshore Hardware Ltd., choose **Merge…**, pick the duplicate, confirm.<br>3. Open the merged contact's activity, its invoices, and search the old name. | Duplicate contact with one invoice.<br>Automated: `backend/tests/test_contacts_merge.py` | One contact remains with the duplicate's invoice and timeline; the old name is kept as an alias (search finds it); the merge is one audit event. If any part fails nothing is merged. | — |

## B-02 · Contact activity and statements

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| B-02-AC1 | statement total equals AR aging total for that contact on the same date | 1. Open Lakeshore Hardware Ltd. at `/o/<org>/contacts/<id>` and produce its **outstanding** statement as at today.<br>2. Open `/o/<org>/reports/aged-receivables-summary` for the same date and find Lakeshore. | Opening AR 8,640.00 plus any UAT invoices.<br>Automated: `backend/tests/test_statement_vs_ar_aging.py` | The statement's total due equals Lakeshore's total on the AR aging summary to the cent, with the same aging buckets. | gap-23, gap-54 |

## B-03 · Import / export

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| B-03-AC1 | re-importing the same file creates zero duplicates and changes zero fields | 1. At `/o/<org>/contacts` export all contacts (CSV).<br>2. At `/o/<org>/contacts/import` import that file: map the columns, run the dry run, apply.<br>3. Import the same file a second time. | Exported contacts file (25+ contacts, with external IDs).<br>Automated: `backend/tests/test_contacts_import_apply.py` | The dry run and the applied import report 0 created and 0 changed for every row, both times; the contact count is unchanged. | gap-15, gap-21 |
| B-03-AC2 | a renamed contact updates in place | 1. In the exported file, change "Rideau Home & Garden Inc." to "Rideau Home and Garden Inc." and blank its phone cell.<br>2. Import it (dry run, then apply).<br>3. Open the contact. | Same file, one renamed row with a blank cell.<br>Automated: `backend/tests/test_contacts_import_match.py` | The dry run shows one *update* (name) matched by the external ID — never a new contact; after applying the contact has the new name and its phone is unchanged (a blank cell never clears a field). | gap-21 |
