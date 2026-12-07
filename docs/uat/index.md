# UAT test scripts

The scripts testers follow during the client-observed User Acceptance Test (T-02). Every
acceptance criterion of the Project Plan (§3) and every Xero gap row (§4) has one row here; the
UAT sign-off sheet in the platform console (**Console › UAT**, `/console/uat`) shows the same
rows with their result, evidence and defect link.

## How the scripts reach the sheet

`python manage.py uat_seed --name "Phase 5 UAT" --phase 5` creates the run: one sheet row per
Plan criterion (`D-03b-AC1`…), per gap row (`gap-01` … `gap-61`) and per row a script defines
itself, then copies each script row's **steps, test data, expected result, gap rows and the
first `/path` of the steps (deep link)** onto the sheet row. Re-running it after a script
changes refreshes those fields and never touches results. `uat_seed --check` fails while a row
has no script (CI guard).

- **Plan rows** — the criterion is quoted verbatim from the Plan; the script's *Criterion* cell
  repeats it (the Plan's wording wins).
- **Script rows** — a Plan card that says "as v1.0" (M, N, O, P, Q, R, S, T …) has no
  acceptance text of its own; its rows quote the acceptance of the phase-plan deliverable card
  (`docs/phase_plans/`) and are marked *criterion from the phase plan* on the sheet.

## Columns

| Column | What it holds |
|---|---|
| **Ref** | The sheet row: `<deliverable>-AC<n>` or `gap-NN` |
| **Criterion** | What must be observed (Plan or phase-plan wording) |
| **Steps** | Numbered, as a tester does them; screen paths as `/o/<org>/…` |
| **Test data** | Records and values to use; `Automated:` names the CI test that also proves the row (its result is attached to the row by the evidence pull, T-02-T28) |
| **Expected result** | What the tester must see for **Pass** |
| **Gap** | Gap rows the same check also evidences |

## UAT data set and accounts

Prepared on staging by T-02-T06 (staging refresh from Profitex, pilot dry-run imports, one
account per tester role). The scripts use:

- **Maple & Pine Supply Co.** — the UAT organisation, a copy of the demo seed v2 (Ontario
  corporation, BN 680342474, fiscal year end 31 December, customers in ON, QC, BC, AB, NS, MB,
  suppliers, RBC Business Chequing, Petty Cash, RBC Visa Business, opening balances at
  1 January 2026). `<org>` in a path is its id (open it from the organisation switcher).
- **Birch Test Org** — a second, empty organisation for isolation checks (created by the tester
  where a step says so).
- **UAT Practice** — the accountants' practice assigned to Maple & Pine, with staff in each
  practice role (Practice admin, Accountant, Reviewer, Payroll specialist).
- **Tester accounts** — one per role: organisation Owner, Admin, Sales, Purchasing, Payroll,
  HR, Employee; practice roles above; Platform owner; UAT tester; UAT decision-maker. Platform
  and practice-admin accounts have two-factor authentication on.

Never use real client personal data in evidence: screenshots of migrated Profitex data are cut
to the figures the row needs.

## Results and evidence

- **Pass** only with evidence: a screenshot (paste it into the row), an export, a PDF or a link
  to a CI run.
- **Fail**: create the defect from the row (**Create defect**), paste the issue address into the
  row and mark it failed. Severity: *critical* (process blocked, no workaround), *major* (wrong
  result or blocked step with a workaround), *minor* (cosmetic, wording, layout).
- **Blocked**: choose why — *waiting for client input* does not count against GMA (Agreement
  7.4); a row that depends on a failed row is blocked with *depends on a failed row* until the
  retest (Rule 5.3).
- A tester who disagrees with the expected result escalates to the decision-maker before
  marking the row.

## Scripts

- [Component A — Platform core](component-a.md)
- [Component U — SaaS, packages and billing](component-u.md)
- [Component V — Accountant workspace](component-v.md)
- [Component B — Contacts](component-b.md)
- [Component C — General ledger and journals](component-c.md)
- [Component D — Sales](component-d.md)
- [Component E — Purchases](component-e.md)
- [Component F — Banking](component-f.md)
- [Component G — Tax engine and tax payments](component-g.md)
- [Component H — Inventory (incl. analytics, EOQ, pricing)](component-h.md)
- [Finance — FN-01 … FN-05 (loans, credit terms)](component-fn.md)
- [Component I — Fixed assets and CCA](component-i.md)
- [Components J and L — Projects and time, Sheets](component-j-l.md)
- [Component K — Reporting (two books)](component-k.md)
- [Components M and N — HR and payroll](component-m-n.md)
- [Components O and P — Practice and portal, online payments](component-o-p.md)
- [Components Q, R and W — Website, multi-currency, public API](component-q-r-w.md)
- [Components T and S — Importer, infrastructure and security](component-t-s.md)
- [Gap-closure checks gap-01 … gap-20](gaps-01-20.md)
- [Gap-closure checks gap-21 … gap-40](gaps-21-40.md)
- [Gap-closure checks gap-41 … gap-61](gaps-41-61.md)
