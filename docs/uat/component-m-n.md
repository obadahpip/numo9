# UAT scripts — Components M and N · Staff and HR, Payroll (Canada)

Worker master, departments and org chart, leave, onboarding / offboarding, HR letters,
employee self-service (M); CRA default tables upload, constants, pay schedules and runs, pay
items, worker classification, vacation and statutory holiday pay, the statutory calculations
against the CRA calculator (CPP / CPP2 / EI, multi-province), stubs and register, the EFT file,
remittances, year-end slips (T4 / T4A / T5 XML, RL-1), ROE and payroll by the practice (N). The
Plan's M and N cards say "as v1.0": the one Plan criterion is N-01-AC1 (keyed by the first ID of
the grouped card); every other row quotes the Phase 3 plan cards. User guides:
`docs/user-guide/employees.md`, `leave-policies.md`, `onboarding-and-offboarding.md`,
`hr-letters.md`, `employee-self-service.md`, `payroll-constants.md`, `pay-runs.md`,
`pay-items.md`, `worker-classification.md`, `statutory-holidays-and-vacation-pay.md`,
`pay-stubs-and-register.md`, `direct-deposit-file.md`, `remittances.md`, `year-end-slips.md`,
`roe.md`, `practice-payroll.md`; `docs/payroll/calculation-reference.md`. Data set and
conventions: [UAT test scripts](index.md).

## M-01 · Employee and contractor master

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-01-AC1 | SIN encrypted at rest and masked on screen, Luhn-valid, a temporary SIN (9…) needs an expiry date; unmasked view needs payroll.sin.view and re-authentication and is audited (phase plan M-01) | 1. At `/o/<org>/people/employees/new` add employee Priya Shah (ON) with SIN 046 454 286; try 046 454 287; try 912 345 678 without an expiry date.<br>2. Open the employee: the SIN shows masked; choose **Reveal** (password asked).<br>3. As the HR role without `payroll.sin.view`, open the employee; open the audit log. | Valid test SIN 046 454 286.<br>Automated: `backend/tests/test_people_sin.py` | The wrong check digit and the temporary SIN without expiry are refused with a message; the SIN shows as *** *** 286 and reveals for a limited time after re-authentication; the HR user can't reveal it; the audit log says "SIN changed" / "SIN revealed" without the number. | gap-31, gap-37 |

## M-02 · Departments, positions and org chart

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-02-AC1 | hierarchical departments, positions and effective-dated assignments; the org chart renders from the data; departments usable as payroll cost centres (phase plan M-02) | 1. At `/o/<org>/people/departments` create Operations › Warehouse and Sales; try to move Operations under Warehouse.<br>2. Assign Priya as Warehouse lead reporting to the Owner from 1 Jan 2026.<br>3. Open `/o/<org>/people/org-chart`. | Automated: `backend/tests/test_people_department_tree.py` | The cycle is refused; the org chart shows the Owner → Priya; Warehouse can be the cost centre of payroll lines. | — |

## M-03 · Leave management

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-03-AC1 | leave policies with provincial accrual rules (vacation by years of service), carry-over and approval by the manager with HR fallback (phase plan M-03) | 1. At `/o/<org>/people/policies` check the Ontario vacation policy (2 weeks / 4 % under 5 years).<br>2. Post a pay run; open Priya's leave balance.<br>3. As Priya request a vacation day at `/o/<org>/me/leave`; approve it as her manager at `/o/<org>/people/leave/approvals`. | Automated: `backend/tests/test_leave_compliance.py` | The accrual follows the provincial rule and the fixtures (ON, BC, AB, QC, NS, federal); the request routes to the manager and the balance drops when approved; a manual adjustment is audited. | gap-31 |

## M-04 · Onboarding and offboarding

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-04-AC1 | onboarding / offboarding checklists per worker; TD1 federal and provincial (TP-1015.3 in Quebec) captured as data with the signed form; direct deposit captured encrypted (phase plan M-04) | 1. Hire a Quebec employee "Luc Tremblay": the onboarding checklist is created; enter his TD1 and TP-1015.3 claim amounts and upload the signed forms; capture direct deposit with a void cheque.<br>2. Terminate Priya (`/o/<org>/people/employees/<id>/offboarding`). | Automated: `backend/tests/test_people_checklist_instantiation.py` | The onboarding and offboarding checklists list their tasks with owners and due dates; the claim amounts are stored and used by payroll; bank details are masked; offboarding prompts the final pay and the ROE. | — |

## M-05 · HR documents and letters

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-05-AC1 | letters from EN / FR templates with merge fields, PDF on Letter, stored on the worker's documents; policies with versions and acknowledgements (phase plan M-05) | 1. At `/o/<org>/people/hr-documents` generate a confirmation-of-employment letter for Priya; then one for an employee with no salary.<br>2. Generate the French variant for Luc.<br>3. Publish a policy and acknowledge it as Priya at `/o/<org>/me`. | Automated: `backend/tests/test_hrdocs_acceptance.py` | The PDF carries Priya's data; the missing salary is listed before generation; Luc's letter is in French; the policy shows the acknowledgement % and Priya's acknowledgement with its time. | gap-42 |

## M-06 · Employee self-service (web)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| M-06-AC1 | an employee sees only their own stubs, slips, leave, claims, timesheets and profile; bank / TD1 changes go to HR approval (phase plan M-06) | 1. Sign in as Priya (invited to self-service) at `/o/<org>/me`: open pay, slips, leave, claims, timesheets, profile.<br>2. Change the bank account in the profile.<br>3. Copy the address of one of Priya's stubs and open it signed in as Luc. | Automated: `backend/tests/test_people_me_sweep.py` | Priya sees only her records; the bank change waits for HR approval (address changes apply at once); Luc gets 404 for Priya's stub. | — |

## N-12 · CRA default tables upload

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-12-AC1 | a payroll edition (e.g. "T4127 July 2026") uploaded, validated, diffed against the edition in force and activated with an effective date; draft runs recomputed, posted runs untouched (phase plan N-12) | 1. As Platform owner open `/console/payroll-editions`, upload the edition file, read the validation and the diff.<br>2. Activate it effective 1 July 2026.<br>3. Open a draft run dated after 1 July and a posted run before it. | Edition file (XLSX / CSV / JSON).<br>Automated: `backend/tests/test_payroll_edition_switch_acceptance.py` | Errors are reported per row; the diff lists the changed figures; after activation the draft run is recomputed with the new edition (named on the run) and the posted run is unchanged. | — |

## N-01 · Constants by tax year (grouped card N-01 … N-10)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-01-AC1 | a remittance paid via G-09 is marked paid on the PD7A-style summary and posted | 1. After posting the month's pay runs, open `/o/<org>/payroll/remittances` and the month's remittance (CPP employee + employer, CPP2, EI employee + employer, income tax).<br>2. Pay it from `/o/<org>/tax/payments` (G-09).<br>3. Reopen the remittance and its PD7A-style summary. | Automated: `backend/tests/test_remittances_payment_hook.py` | The remittance is *paid* with the confirmation and the payment date; its journal Dr source-deduction payables / Cr bank posted once; the summary shows it paid. | — |

## N-02 · Pay schedules and runs

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-02-AC1 | pay runs draft → calculated → submitted → approved → posted with pre-flight checks, preparer ≠ approver, one balanced payroll journal, reversal by a linked run (phase plan N-02) | 1. At `/o/<org>/payroll/runs/new` run the bi-weekly schedule for Priya and Luc; read the pre-flight checks (e.g. TD1 missing) and fix them.<br>2. Calculate, submit, try to approve as the preparer, approve as the Owner, post.<br>3. Open the journal; reverse the run. | Bi-weekly schedule.<br>Automated: `backend/tests/test_payroll_posting.py` | Each pre-flight problem has a fix link; self-approval is refused; posting creates one balanced payroll journal; the reversal run negates it and is linked. | — |

## N-03 · Earnings, deductions and benefits

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-03-AC1 | pay items with their tax / CPP / EI / QPIP / vacationable flags; taxable benefits (automobile standby charge, group term life) flow to the right T4 boxes (phase plan N-03) | 1. At `/o/<org>/payroll/settings/items` add a group term life benefit and an automobile benefit for Priya.<br>2. Run payroll and open the line's explain view. | Automated: `backend/tests/test_payroll_benefit_t4_fixtures.py` | The benefits are taxable (and pensionable where the rules say) in the calculation and map to the expected T4 boxes (e.g. 14 and 34, code 40) on the fixture set. | — |

## N-04 · Statutory calculations

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-04-AC1 | matches the CRA Payroll Deductions Online Calculator (PDOC) to the cent on 40 scenarios, multi-province (phase plan N-04) | 1. Open the CI run of `manage.py payroll_fixture_runner` / `tests/test_payroll_fixture_runner.py` (40 PDOC scenarios, `docs/payroll/pdoc-capture.md`).<br>2. On staging run payroll for an ON, a BC and a QC employee and compare each with a PDOC calculation for the same inputs. | 40-scenario PDOC fixture set.<br>Automated: `backend/tests/test_payroll_fixture_runner.py` | All 40 scenarios match PDOC to the cent (federal and provincial tax, CPP / QPP, EI); the three staging lines match PDOC; "Explain this deduction" shows the formula trace. | — |
| N-04-AC2 | CPP 5.95 % to YMPE 74,600 (max 4,230.45), CPP2 4 % between YMPE and YAMPE 85,000 (max 416.00), EI 1.63 % to MIE 68,900 (max 1,123.07, employer 1.4×); Quebec QPP / QPP2 / QPIP and EI 1.30 % — 2026 values as data (phase plan N-04) | 1. Run payroll through the year for an ON employee earning 95,000.00 (bi-weekly) and a QC employee earning 95,000.00 (GMA runs the year on staging).<br>2. Open each employee's YTD on the register at year end. | Automated: `backend/tests/test_payroll_calc_cpp2.py` | Contributions stop at the 2026 maximums (CPP 4,230.45, CPP2 416.00, EI 1,123.07 for ON; QPP / QPP2 / QPIP and EI 1.30 % for QC); the employer amounts follow (EI 1.4×). | — |

## N-05 · Stubs and register

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-05-AC1 | stub PDF per employee (EN / FR by the employee's language) with current and YTD; the register ties to the payroll journal per GL account (phase plan N-05) | 1. Open `/o/<org>/payroll/runs/<id>/stubs` after posting; download Priya's and Luc's stubs.<br>2. Open `/o/<org>/payroll/register` and the run's tie-out. | Automated: `backend/tests/test_payroll_tieout.py` | Stubs (Letter) show earnings, benefits, deductions, YTD and vacation balance — Luc's in French; the register totals tie to the journal per account (difference 0.00). | — |

## N-06 · Direct-deposit EFT file (CPA 005)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-06-AC1 | CPA 005 file with header A, detail C (up to 6 payments of 240 per 1464-byte record, transaction type 200) and trailer Z; accented names transliterated; file creation number per originator never repeated (phase plan N-06) | 1. Download the run's direct-deposit file.<br>2. Open it in `/o/<org>/payroll/eft/decoder`. | Automated: `backend/tests/test_eft_payroll.py` | The decoder shows the header, one C record with both payments (amounts in cents, Luc's name without accents), the trailer totals = the run's net pay; a second file gets the next creation number. | — |

## N-07 · Remittances

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-07-AC1 | remittances aggregated from posted runs by pay date with the remitter type's due dates (business-day adjusted), Revenu Québec split, reminders 7 / 3 / 1 days (phase plan N-07) | 1. At `/o/<org>/payroll/settings` set the remitter type (regular) on the RP account.<br>2. Open `/o/<org>/payroll/remittances` after posting runs in two months; open Luc's Quebec remittance. | Automated: `backend/tests/test_remittances_aggregation.py` | One remittance per remitting period with amounts = Σ the posted runs; the due date is the 15th of the next month moved to the next business day; the RQ remittance splits QPP / QPP2, QPIP, Quebec tax and the Health Services Fund. | — |

## N-08 · Year-end slips (T4, T4A, T5, RL-1 and Summaries)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-08-AC1 | T4 / T4A / T5 slips and Summaries from the year's postings, XML valid against the CRA schema, RL-1 for Quebec; amended slips with the amendment code (phase plan N-08) | 1. At `/o/<org>/payroll/year-end` open 2026: review the PIER-style check, generate T4s, T4A (a contractor paid by bill), T5 (`/o/<org>/payroll/year-end/t5`) and RL-1.<br>2. Download the XML files and the employee copies; issue to self-service.<br>3. Correct one T4 after generation. | Automated: `backend/tests/test_yearend_xml.py` | Slip boxes equal the YTD (Summary = Σ slips); the XML files validate against the CRA schema; employees see their slips in self-service; the correction produces an amended slip and XML with the amendment code, the original kept. | — |

## N-09 · ROE data

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-09-AC1 | ROE with reason code, first / last day, final pay period, insurable hours (block 15A) and earnings by pay period (15B / 15C), validated before export (phase plan N-09) | 1. After Priya's termination and final pay, open `/o/<org>/payroll/roe/new` for her (reason code E, quit).<br>2. Read the autofilled blocks and the validation; export. | Automated: `backend/tests/test_roe_fixtures.py` | Hours and earnings per pay period are filled from payroll per the pay-period-type rules; validation errors name the block; the export follows the Service Canada format. | — |

## N-10 · Payroll by the practice inside client organisations

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-10-AC1 | the practice Payroll specialist runs payroll inside assigned organisations only; "payroll due" across them; actions attributed "on behalf of practice X" (phase plan N-10) | 1. As the UAT Practice payroll specialist open `/p/<practice>/payroll` (payroll due / remittances due), open Maple & Pine's runs and prepare a run.<br>2. Remove the assignment and reload a run address. | Automated: `backend/tests/test_payroll_practice_attribution.py` | Only assigned organisations are listed; the run's history and the audit log say "on behalf of UAT Practice"; the owner remains approver unless delegated; after removal every payroll address answers 404. | — |

## N-11 · Worker-classification tool

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-11-AC1 | an assessment on the CRA factors suggests employee / contractor with its rationale; the determination is confirmed by a person with an effective date; a contractor is excluded from statutory deductions (phase plan N-11) | 1. Open `/o/<org>/people/employees/<id>/classification` for a new worker; answer the factors, attach evidence.<br>2. Confirm *contractor* from 1 Aug 2026; run payroll; pay him by bill. | Automated: `backend/tests/test_payroll_classification_treatment.py` | The suggestion shows its leaning and rationale with the disclaimer; the determination is stored with who and when; the contractor gets no CPP / EI / tax deductions and appears on the T4A, not the T4. | — |

## N-13 · Vacation and statutory holiday pay

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| N-13-AC1 | statutory holiday eligibility and pay by provincial rule (e.g. ON: wages + vacation pay of the 4 weeks before ÷ 20); vacation pay accrued as a % of vacationable earnings and paid out per the chosen mode (phase plan N-13) | 1. Open `/o/<org>/payroll/settings/holidays` for 2026 (ON, QC).<br>2. Run the pay period containing Labour Day for Priya (worked the days before and after) and for a new hire who didn't qualify.<br>3. Terminate an employee with accrued vacation pay. | Automated: `backend/tests/test_holidays_provincial_fixtures.py` | Priya's stat pay follows the ON formula; the new hire gets none, with the reason; vacation pay accrues each period and the balance is paid out on termination. | — |
