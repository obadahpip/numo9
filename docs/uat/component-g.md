# UAT scripts — Component G · Tax engine and tax payments

Tax codes and rates, place of supply, the GST/HST return, the filing-cycle engine (switch,
out-of-cycle periods), stop and restart, the QST return, tax reports, the tax settings page,
GIFI and the T2 export, the corporate tax computation and tax payments. User guides:
`docs/user-guide/gst-hst-return.md`, `changing-filing-frequency.md`,
`stopping-and-restarting-filing.md`, `qst-return.md`, `gifi-and-t2-export.md`,
`corporate-tax.md`, `pay-your-taxes.md`. Data set and conventions: [UAT test scripts](index.md).

## G-01 · Tax codes and rates

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-01-AC1 | every provincial combination computes to the cent on 2026 fixtures | 1. Open the CI run of `tests/test_tax_compliance.py` (fixtures `tests/fixtures/compliance/sales_tax_2026.yaml`, 13 jurisdictions).<br>2. On staging, invoice 1 × 1,000.00 to a customer in each of ON, QC, BC, MB, SK, NS and AB with the province's standard sales code (pick it on the line where Maple & Pine has no provincial registration — the PST warning is expected) and compare the tax. | ON HST 130.00; QC GST 50.00 + QST 99.75; BC GST 50.00 + PST 70.00; MB GST 50.00 + RST 70.00; SK GST 50.00 + PST 60.00; NS HST 140.00 (14 % from 1 Apr 2025); AB GST 50.00.<br>Automated: `backend/tests/test_tax_compliance.py` | Every fixture case passes in CI; each staging invoice shows the expected tax per component to the cent. | gap-45 |
| G-01-AC2 | MB RST 8 % pre-2019 cannot be selected on a 2026 document | 1. On a 2026 invoice for Red River Renovations (MB), search the tax picker for "RST 8".<br>2. Open `/o/<org>/settings/tax-codes` and the MB code's versions. | Automated: `backend/tests/test_tax_resolver.py` | "GST 5 % + RST 8 % (Manitoba)" is not offered (it ended 30 June 2019) and is refused if sent; the code's versions show 8 % to 2019-06-30 and 7 % from 2019-07-01. | gap-08 |
| G-01-AC3 | 50 % ITC posts half the tax to expense | 1. Enter a bill from a restaurant supplier: 100.00 meals on 6010 Meals and entertainment, code "HST 13 % (Ontario) on purchases, 50 % ITC (meals and entertainment)".<br>2. Approve and open its journal; run `/o/<org>/reports/itc-detail`. | Bill 113.00.<br>Automated: `backend/tests/test_bill_itc.py` | Dr 6010 106.50 (100.00 + 6.50 non-recoverable), Dr 1400 ITC 6.50, Cr AP 113.00; the ITC detail shows 6.50 recoverable and 6.50 non-recoverable. | gap-45 |

## G-02 · Place-of-supply defaulting

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-02-AC1 | Ontario customer → HST 13 % | 1. New invoice for Lakeshore Hardware Ltd. (ON), add a line without choosing a code. | Automated: `backend/tests/test_tax_gaps_place_of_supply.py` | The line defaults to "HST 13 % (Ontario) on sales"; the code can be overridden per line. | gap-09 |
| G-02-AC2 | US customer → zero-rated | 1. Create customer "Lakeview Builders LLC" with a billing address in Buffalo, NY, USA.<br>2. New invoice for it, add a line.<br>3. Also invoice Coastal Timber Homes Ltd. (BC) while Maple & Pine has no BC PST registration. | Automated: `backend/tests/test_tax_gaps_place_of_supply.py` | The US invoice line defaults to "Zero-rated on sales (0 %)" (export); the BC sale defaults to GST and warns that the organisation isn't registered for BC PST. | gap-09 |

## G-03 · GST/HST return worksheet

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-03-AC1 | line 105 equals tax collected per tax report | 1. At `/o/<org>/tax/returns` choose **Prepare return** for the last quarter.<br>2. Run `/o/<org>/reports/tax-summary` for the same dates. | Automated: `backend/tests/test_gst_return_compliance.py` | Line 105 (total GST/HST and adjustments) equals the GST/HST collected on the tax summary; each line opens the documents behind it. | gap-54 |
| G-03-AC2 | filed period refuses back-dated documents without the late-adjustment flag | 1. Have another person **Mark as reviewed**, then **Mark as filed** with a confirmation number.<br>2. Approve an invoice dated inside the filed period.<br>3. Approve it again ticking *Report the tax difference on the next open GST/HST return (late adjustment)*. | Automated: `backend/tests/test_tax_late_adjustment.py` | Filing moves the Tax lock to the period end; step 2 is refused naming the filed period; step 3 posts and its tax appears on the next open period's return, the filed return unchanged. | — |

## G-03a · Filing-cycle engine (switch and out-of-cycle periods)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-03a-AC1 | switching quarterly → monthly effective 1 July produces Jul, Aug, Sep … periods and leaves Q1/Q2 filed periods intact | 1. With Q1 and Q2 2026 filed, open **Settings → Tax**, the GST/HST registration, **Filing periods** (`/o/<org>/settings/tax/registrations/<id>/filing`).<br>2. **Change frequency** → Monthly, effective 1 July 2026, with the CRA approval reference; **Preview**, then **Confirm change**. | Automated: `backend/tests/test_filing_regenerate.py` | The preview lists the periods removed and added; after confirming there are monthly periods Jul, Aug, Sep … with their due dates, Q1/Q2 untouched and filed; the frequency history lists the change with its reference. | — |
| G-03a-AC2 | an out-of-cycle period 1 Jan–15 Mar followed by regular quarters from 16 Mar is accepted and every document falls into exactly one period | 1. On Birch Test Org's registration, **Add out-of-cycle period** 1 Jan–15 Mar 2026; **Preview**, **Add period**.<br>2. Post invoices dated 15 Mar and 16 Mar; open each period's return. | Automated: `backend/tests/test_filing_custom_periods.py` | The timeline shows 1 Jan–15 Mar, then quarters from 16 Mar; the 15 Mar invoice is only in the first period and the 16 Mar invoice only in the next. | — |
| G-03a-AC3 | no overlapping or missing days across the year (property test) | 1. Open the CI run of `tests/test_filing_property.py`.<br>2. On the timeline of both registrations above, check the year's periods end-to-end. | Automated: `backend/tests/test_filing_property.py` | The property test passes; every day of the year is in exactly one period on both timelines. | — |

## G-03b · Stop and restart filing

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-03b-AC1 | after stop on 30 June no July period exists | 1. On Birch's GST/HST registration choose **Stop filing**: last day registered 30 June 2026, reason, note; type the registration number to confirm.<br>2. Open the filing timeline. | Automated: `backend/tests/test_filing_stop.py` | The open period ends 30 June (final return); no period exists after it; the nightly generator creates none; the stop is in the history with the person and reason. | — |
| G-03b-AC2 | a document dated 15 July with a GST code raises a warning | 1. In Birch, create an invoice dated 15 July 2026 and add a line; then pick a GST/HST code by hand. | Automated: `backend/tests/test_documents_stop_warning.py` | The new line defaults to out of scope; choosing a GST/HST code shows the warning that the registration stopped on 30 June. | — |
| G-03b-AC3 | restart on 1 January recreates periods | 1. **Restart filing** on 1 January 2027, frequency quarterly; review the preview; **Restart**. | Automated: `backend/tests/test_filing_restart.py` | Quarterly periods start again on 1 January 2027; nothing between 1 July and 31 December 2026; the restart is in the history. | — |

## G-04 · QST return worksheet

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-04-AC1 | parallel to G-03 | 1. Register Maple & Pine for QST (number 1234567890TQ0001) and invoice Quincaillerie Saint-Denis inc.<br>2. At `/o/<org>/tax/returns/qst` prepare, review and file the QST return (FPZ-500); open `/o/<org>/tax/returns/combined`. | Automated: `backend/tests/test_tax_qst_return_tieout.py` | The QST return follows the same workflow (prepare → review by someone else → file with confirmation) on its own filing cycle; it ties out to QST payable / QST ITR (difference 0.00); the combined view shows GST/HST and QST side by side. | — |

## G-05 · Tax reports

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-05-AC1 | totals tie to the GL control accounts | 1. Run `/o/<org>/reports/tax-tie-out` for the quarter.<br>2. Post a manual journal straight to 2100 GST/HST payable and run it again. | Automated: `backend/tests/test_tax_report_tie_out.py` | Difference 0.00 per control account on clean books; after the journal the difference equals its amount and the journal is named; tax summary, detail, audit and ITC/ITR reports are in the same report engine (Tax). | gap-54 |

## G-06 · Tax settings on one page

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-06-AC1 | no tax setting exists on more than one page | 1. Open **Settings → Tax** (`/o/<org>/settings/registrations`) and list what it holds: registrations and numbers (BN, RT, RP, RC, QST), frequencies, basis for tax, defaults.<br>2. Look for any of these on other settings pages (general, banking, payroll).<br>3. Change the basis for tax (reason required) and open the history. | Automated: `backend/tests/test_tax_settings_api.py` | Every tax setting is on that one page (other pages only link to it); the change asks for a reason and appears in the single tax history. | gap-03, gap-44, gap-49 |

## G-07 · GIFI and T2 export

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-07-AC1 | export balances to the tax-book trial balance | 1. Open `/o/<org>/tax/gifi`, check the mapping (0 unmapped).<br>2. Export the GIFI file (Schedule 100 / 125 / 141) for 2025.<br>3. Compare its totals with `/o/<org>/reports/trial-balance` in the tax book. | Automated: `backend/tests/test_gifi_aggregation.py` | The export's assets = liabilities + equity and its net income equal the tax-book trial balance; Schedule 141 data is filled. | gap-30 |

## G-08 · Corporate tax computation (tax book)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-08-AC1 | fixture corporation with known T2 result computes to the dollar | 1. Open the CI run of `tests/test_corptax_t2_fixture.py` (fixture `ccpc_on_basic.yaml`).<br>2. On staging, enter the fixture's figures in a test corporation and open `/o/<org>/tax/corporate/<year>`; compute. | Fixture corporation (CCPC, Ontario).<br>Automated: `backend/tests/test_corptax_t2_fixture.py` | Net income for tax, federal tax after the small-business deduction, Ontario tax and the instalments equal the known T2 result to the dollar; confirming posts the tax provision journal to the accounting book. | — |
| G-08-AC2 | rates are data, never code | 1. As Platform owner open `/console/tax-rates`, add a federal small-business rate effective next year.<br>2. Recompute this year and open next year's computation. | Automated: `backend/tests/test_corptax_rates_admin.py` | This year is unchanged; next year uses the new row; the rates list at `/o/<org>/tax/corporate/rates` shows effective-dated rows. | — |

## G-09 · Tax payments

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| G-09-AC1 | a GST period net tax of 1,234.56 paid through the test provider posts exactly that to GST/HST payable and the chosen bank account, marks the period paid and stores the confirmation | 1. With a filed GST/HST period owing 1,234.56 and the provider route on the test provider (`/o/<org>/settings/tax-payment-route`), open `/o/<org>/tax/payments`.<br>2. Choose **Pay $1,234.56**, read **Before you pay**, pick RBC Business Chequing, pay today.<br>3. When confirmed, open the payment, its journal, the period and **Documents**. | Test provider (stub, ADR-0017).<br>Automated: `backend/tests/test_taxpayments_acceptance.py` | Dr 2100 GST/HST payable 1,234.56 / Cr chequing 1,234.56; the period is *paid*; the confirmation number is stored and the receipt PDF is filed in Documents tagged with the period. | — |
| G-09-AC2 | a second click on "pay" for the same period is refused | 1. On another owing period, choose **Pay** and immediately choose it again (or open it in two tabs). | Automated: `backend/tests/test_taxpayments_idempotency.py` | One payment only: the second attempt returns the payment already in progress (nothing charged twice). | — |
| G-09-AC3 | the assisted route records the same posting | 1. Switch the route to assisted; pay a QST period: download the pre-filled voucher, follow the deep link to Revenu Québec, then **record the payment** with its confirmation number. | Automated: `backend/tests/test_taxpayments_acceptance.py` | The recorded payment posts Dr QST payable / Cr bank for the amount and marks the period paid, exactly like the provider route. | — |
| G-09-AC4 | the payroll remittance calendar shows "paid" after confirmation | 1. Pay a payroll source-deduction remittance from `/o/<org>/tax/payments` (Payroll product on).<br>2. Open `/o/<org>/payroll/remittances`. | Automated: `backend/tests/test_taxpayments_downstream.py` | After confirmation the remittance shows *paid* on the remittance calendar and on the PD7A-style summary, and its payment is posted. | — |
