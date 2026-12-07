# UAT scripts — Component I · Fixed assets and CCA

The asset register with book and tax settings, book depreciation runs (straight-line and
declining-balance), the CCA claim with a discretionary amount and full-CCA-as-loss, the client
depreciation templates importer and disposals. User guides: `docs/user-guide/fixed-assets.md`,
`depreciation-runs.md`, `cca-claim.md`, `depreciation-templates.md`. Data set and conventions:
[UAT test scripts](index.md).

## I-01 · Asset register with book and tax settings

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| I-01-AC1 | asset from a bill links back | 1. Enter a bill from Pacific Tool Imports Ltd.: 1 × "Display shelving" 10,000.00 on 1620 Furniture and fixtures, HST; approve.<br>2. In the bill's **Fixed assets on this bill** panel choose **Create asset** on the line; review the prefilled draft (asset type Furniture, Class 8) and **Register** it.<br>3. Open the asset at `/o/<org>/accounting/fixed-assets/<id>`. | Bill dated 1 July 2026.<br>Automated: `backend/tests/test_assets_from_bill.py` | The asset shows cost 10,000.00, in-service date, Class 8 (20 % DB) and a link to the bill line (and the bill links to the asset); registering posts nothing new (the bill already posted the cost). | gap-34 |
| I-01-AC2 | a Class 8 asset of 10,000 bought mid-year shows CCA 1,000 (half-year) in year 1 and 1,800 in year 2 on fixtures | 1. Open the asset's schedule preview (book amortization and CCA by year).<br>2. Open `/o/<org>/tax/cca/2026` and `/o/<org>/tax/cca/2027` (with only this addition in Class 8). | Automated: `backend/tests/test_cca_half_year.py` | Year 1 maximum CCA 1,000.00 (20 % × ½ × 10,000.00), UCC 9,000.00; year 2 maximum 1,800.00. | gap-34 |
| I-01-AC3 | module opens on a fresh organisation without setup | 1. In a new organisation open `/o/<org>/accounting/fixed-assets` and `/o/<org>/accounting/fixed-assets/new`. | Automated: `backend/tests/test_assets_gap34.py` | The register opens at once (no "set a start date" wall — the conversion date is used); six default asset types exist, mapped to the chart's asset accounts; an asset can be added and registered straight away and the register reconciles to the GL. | gap-34 |

## I-02 · Book depreciation runs (SL and DB)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| I-02-AC1 | JE totals match schedule | 1. At `/o/<org>/accounting/fixed-assets/depreciation-runs` preview the run to 31 July 2026, then post it.<br>2. Open the run's journal and the continuity report (`/o/<org>/accounting/fixed-assets/continuity`). | Assets of I-01 plus a straight-line computer (3 years, full-month).<br>Automated: `backend/tests/test_assets_depreciation_post.py` | One balanced depreciation journal in the accounting book whose total equals the preview's per-asset charges; the continuity report's additions and accumulated amortization tie to the GL; posting the same period again is refused. | — |
| I-02-AC2 | SL and DB fixtures match the client-supplied templates to the cent | 1. Open the CI run of `tests/test_assets_depreciation_template_fixtures.py` (`tests/fixtures/compliance/depreciation/*.yaml`).<br>2. Enter the client's SL and DB worked examples as assets on staging and compare their schedule previews. | Client templates (Agreement: client-supplied).<br>Automated: `backend/tests/test_assets_depreciation_template_fixtures.py` | Every fixture equals the client template to the cent; the staging schedules equal the worked examples. | — |

## I-03 · CCA claim with discretionary amount and full-CCA-as-loss

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| I-03-AC1 | on a fixture with net income 500 and max CCA 1,800, choosing full claim yields net income for tax −1,300 and a carry-forward of 1,300 | 1. On a test corporation with tax-book net income before CCA 500.00 and Class 8 maximum 1,800.00, open **Tax → CCA schedule** (`/o/<org>/tax/cca/<year>`).<br>2. Choose **Max** on Class 8 and confirm the "claim maximum even if it creates a loss" option; post the claim. | Automated: `backend/tests/test_cca_loss_carry_forward.py` | The impact shows net income for tax −1,300.00 and a non-capital loss carry-forward of 1,300.00 (loss table updated); 1,801 is refused (above the maximum). | gap-34 |
| I-03-AC2 | choosing 500 yields 0 and a UCC carry-forward higher by 1,300 | 1. Reopen the claim; type 500 (or choose **Optimal**); post. | Automated: `backend/tests/test_cca_carry_forward.py` | Net income for tax 0.00, no loss; closing UCC 1,300.00 higher than with the full claim (carried forward). | gap-34 |
| I-03-AC3 | the accounting book is unchanged by either choice | 1. Compare `/o/<org>/reports/profit-and-loss` in the accounting book before and after each posted claim; open the claim's journal. | Automated: `backend/tests/test_cca_carry_forward.py` | The accounting book's net income is identical; the claim posts a tax-adjustment journal to the tax book only (CCA replaces amortization there). | gap-34 |

## I-04 · Client depreciation templates importer

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| I-04-AC1 | importing the client's furniture template sets Class 8 DB 20 % as default for new furniture assets | 1. At `/o/<org>/accounting/fixed-assets/templates/import` upload the client's furniture template (XLSX with its "Worked example" sheet); validate, save the draft, publish.<br>2. Create a new furniture asset. | Client furniture template.<br>Automated: `backend/tests/test_assets_template_publish.py` | Validation reports any error with row and column; once published, the new furniture asset defaults to Class 8, declining balance 20 %, the template's convention. | — |
| I-04-AC2 | schedule output equals the template's worked example | 1. Before publishing, read the self-test result; after publishing open a furniture asset matching the example and its schedule. | Automated: `backend/tests/test_assets_template_selftest.py` | The self-test recomputes the worked example and matches it (publishing is refused otherwise); the asset's schedule equals the example line by line. | — |

## I-05 · Disposals

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| I-05-AC1 | fixtures correct in both books | 1. Open the CI run of `tests/test_assets_disposal_compliance.py`.<br>2. On staging, dispose of the shelving (sale for 7,000.00 through an invoice) on 31 Dec 2027: preview, post.<br>3. Open the disposal journal, the disposal schedule (accounting, tax, side by side) and the 2027 CCA schedule. | Automated: `backend/tests/test_assets_disposal_compliance.py` | Catch-up amortization to the disposal date; the book gain or loss = proceeds − NBV in the accounting book; the tax side takes the lesser of proceeds and capital cost out of Class 8 (recapture or terminal loss when it applies); the clearing account nets to 0. | gap-34 |
