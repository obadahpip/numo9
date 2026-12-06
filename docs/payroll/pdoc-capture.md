# PDOC capture — the 40-scenario CRA payroll fixture set (N-04-T21)

The statutory engine (N-04, [ADR-0016](../adr/0016-statutory-calculation-architecture.md)) must
match the CRA **Payroll Deductions Online Calculator (PDOC)** to the cent on 40 scenarios. This
page is the QA checklist for capturing PDOC's results into the fixture files and keeping the
evidence (screenshots).

## Status

**0 of 40 scenarios captured.** Every file has complete inputs and `"source": "pending_pdoc_capture"`
with an empty `expected` object. The expected values have not been filled because PDOC is an
interactive CRA web application that has to be driven by a person; they were **not** filled with
Numo9 engine output or with hand arithmetic — that would make the fixture test the engine
against itself.

Official CRA worked examples were checked as a possible source: CRA T4127 (122nd edition,
January 2026) contains a bonus example (federal tax only, no province, and figures that are not
the 2026 rates — e.g. a 5.75 % CPP rate) and the Appendix 1 CPP2 scenarios (contributions only,
illustrative figures). Neither is a PDOC result for a complete pay, so no scenario carries
CRA-sourced values yet. N-04-T21 stays ❌ until QA has captured the 40 scenarios.

## Rules

1. Expected values come **only** from PDOC (and, for a Quebec line PDOC's result does not show,
   from Revenu Québec's online calculator WebRAS). Never copy a value from the Numo9 engine, a
   spreadsheet or your own arithmetic.
2. Enter **exactly** the values in the file's `pdoc_entry`; change nothing else in PDOC. If PDOC
   refuses or asks for something the file doesn't give, stop and report it — don't improvise:
   the scenario's `input` and `pdoc_entry` must stay the same scenario.
3. Every captured scenario keeps two screenshots (and optionally PDOC's PDF) in
   `backend/tests/fixtures/compliance/payroll/screenshots/`.
4. The files hold no personal data: the employee name is `PDOC-2026-NN`; leave the employer name
   blank.

## Where the files are

`backend/tests/fixtures/compliance/payroll/pdoc_2026_NN_<slug>.json` — one file per scenario:

| Key | What it is |
|---|---|
| `id`, `title`, `jurisdiction`, `frequency`, `covers` | what the scenario tests |
| `edition` | the T4127 edition in force on the pay date (`T4127 January 2026` / `T4127 July 2026`) |
| `source` | `pending_pdoc_capture` → `pdoc` once captured |
| `pdoc_entry` | what to type into PDOC, step by step (labels follow PDOC's screens) |
| `input` | the same scenario as the engine's `CalcInput` (ADR-0016) — do not edit while capturing |
| `expected` | `{line: "amount"}` — empty until captured |
| `expected_lines` | the lines to capture for this scenario |
| `expected_sources` | per line, only where the line didn't come from PDOC (`"quebec_tax": "rq_webras"`) |
| `capture` | `captured_by`, `captured_on`, `pdoc_version`, `tools`, `screenshots`, `notes` |

TD1 claims in `input.td1` are given as claim codes (`"1"` = basic personal amount, `"0"` = no
claim amount); the claim amount itself is read from the payroll edition when the fixture is run,
so the files carry no edition figure.

The year-to-date amounts of the max-crossing scenarios (`input.ytd`, also in `pdoc_entry`) stand
for the earlier pays of the year at the same salary. They are inputs to type into PDOC — not
results.

## How to capture one scenario

1. Open PDOC on canada.ca (*Payroll Deductions Online Calculator*), accept the terms, choose
   **Salary** on the welcome page.
2. **Step 1 — Employee information** (`pdoc_entry.step_1_employee_information`): employee name,
   province or territory of employment, pay period frequency, date the employee is paid.
3. **Step 2 — Gross income** (`step_2_gross_income`): salary or wages per pay period, vacation
   pay (0.00), the additional option (*No bonus or retroactive payment*, or *Bonus payment* with
   the amounts under `bonus`), then each entry of `other_items` in the field named.
4. **Step 3 — Additional information** (`step_3_additional_information`): federal TD1 (claim code
   1 = basic personal amount, or claim code 0) and the additional deductions per pay; provincial
   TD1 (for Quebec: the TP-1015.3 basic amount); CPP/QPP **Year-to-date amount** with the
   pensionable earnings, contributions and second contributions given; EI **Year-to-date amount**
   with the insurable earnings and premiums given (and, for Quebec, the QPIP year-to-date figures
   where PDOC asks for them); employer EI rate 1.4. Click **Calculate**.
5. Check that the result page shows the pay date of the file and the tables of the file's
   `edition` (January 2026 tables for pay dates before 1 July 2026, July 2026 tables after). If
   PDOC used other tables (for example, only the July 2026 tables are offered any more), write
   which in `capture.pdoc_version` and `capture.notes` and tell the integrator before going on.
6. Take the screenshots: the *Employee payroll deductions result* page as
   `screenshots/<id>_employee.png`, the *Employer remittance summary* as
   `screenshots/<id>_employer.png` (full page, amounts readable). Optionally save *View results in
   PDF* as `screenshots/<id>.pdf`.
7. Fill `expected` with every line of `expected_lines`, as text with two decimals, from the
   result pages (table below). A line PDOC shows as nil is `"0.00"`.
8. Quebec scenarios: for any Quebec line PDOC's result does not show (normally the Quebec income
   tax; QPP / QPIP if absent), enter the same scenario in Revenu Québec's WebRAS, take its
   screenshot as `screenshots/<id>_webras.png`, fill the line and set
   `expected_sources["<line>"] = "rq_webras"`.
9. Fill `capture`: `captured_by` (initials), `captured_on` (date), `pdoc_version` (the version /
   tables PDOC shows), the screenshot paths, and `notes` (anything unusual, e.g. the PDOC bonus
   split). Set `source` to `pdoc`.
10. Run the fixture runner (below) and record any difference in the pull request — never "fix"
    a difference by editing `expected`.

### PDOC result line → `expected` key

| PDOC result | key (outside Quebec) | key (Quebec) |
|---|---|---|
| CPP / QPP deductions (employee) | `cpp` | `qpp` |
| CPP2 / QPP2 deductions (employee) | `cpp2` | `qpp2` |
| EI deductions (employee) | `ei` | `ei` |
| QPIP (employee) | — | `qpip` |
| Federal tax deduction | `federal_tax` | `federal_tax` |
| Provincial / territorial tax deduction | `provincial_tax` | `quebec_tax` (WebRAS if PDOC doesn't show it) |
| Employer CPP / QPP | `cpp_employer` | `qpp_employer` |
| Employer CPP2 / QPP2 | `cpp2_employer` | `qpp2_employer` |
| Employer EI | `ei_employer` | `ei_employer` |
| Employer QPIP | — | `qpip_employer` |

Bonus scenarios: record the total federal and provincial tax of the pay (salary plus bonus) and
write PDOC's split between the two in `capture.notes`.

## The 40 scenarios

| id | Jurisdiction | Frequency | Pay date | Edition | Covers |
|---|---|---|---|---|---|
| `pdoc_2026_01_on_biweekly_mid` | ON | bi-weekly | 2026-03-20 | January 2026 | mid income |
| `pdoc_2026_02_on_weekly_low` | ON | weekly | 2026-03-06 | January 2026 | low income |
| `pdoc_2026_03_on_semimonthly_high` | ON | semi-monthly | 2026-04-30 | January 2026 | high income |
| `pdoc_2026_04_on_monthly_cpp_ei_max` | ON | monthly | 2026-10-31 | July 2026 | CPP max crossing, EI max crossing, CPP2 |
| `pdoc_2026_05_on_biweekly_td1_code0` | ON | bi-weekly | 2026-05-01 | January 2026 | TD1 non-default |
| `pdoc_2026_06_on_biweekly_bonus` | ON | bi-weekly | 2026-09-04 | July 2026 | bonus |
| `pdoc_2026_07_bc_biweekly_mid` | BC | bi-weekly | 2026-04-03 | January 2026 | mid income |
| `pdoc_2026_08_bc_monthly_low` | BC | monthly | 2026-03-31 | January 2026 | low income |
| `pdoc_2026_09_bc_semimonthly_cpp2` | BC | semi-monthly | 2026-09-30 | July 2026 | CPP max crossing, CPP2 |
| `pdoc_2026_10_bc_weekly_benefit_rrsp` | BC | weekly | 2026-07-24 | July 2026 | benefits |
| `pdoc_2026_11_ab_biweekly_mid` | AB | bi-weekly | 2026-03-06 | January 2026 | mid income |
| `pdoc_2026_12_ab_monthly_high` | AB | monthly | 2026-02-28 | January 2026 | high income |
| `pdoc_2026_13_ab_weekly_ei_max` | AB | weekly | 2026-10-30 | July 2026 | EI max crossing |
| `pdoc_2026_14_qc_biweekly_mid` | QC | bi-weekly | 2026-03-20 | January 2026 | mid income |
| `pdoc_2026_15_qc_weekly_low` | QC | weekly | 2026-03-20 | January 2026 | low income |
| `pdoc_2026_16_qc_monthly_qpp2` | QC | monthly | 2026-10-31 | July 2026 | CPP max crossing, CPP2, EI max crossing |
| `pdoc_2026_17_qc_semimonthly_qpip_max` | QC | semi-monthly | 2026-11-15 | July 2026 | high income, QPIP max crossing |
| `pdoc_2026_18_qc_biweekly_bonus` | QC | bi-weekly | 2026-06-12 | January 2026 | bonus |
| `pdoc_2026_19_qc_biweekly_benefit_rrsp_union` | QC | bi-weekly | 2026-08-07 | July 2026 | benefits |
| `pdoc_2026_20_ns_biweekly_mid` | NS | bi-weekly | 2026-02-20 | January 2026 | mid income |
| `pdoc_2026_21_ns_monthly_low` | NS | monthly | 2026-08-31 | July 2026 | low income |
| `pdoc_2026_22_ns_semimonthly_high` | NS | semi-monthly | 2026-03-15 | January 2026 | high income |
| `pdoc_2026_23_mb_biweekly_mid` | MB | bi-weekly | 2026-04-17 | January 2026 | mid income |
| `pdoc_2026_24_mb_weekly_low` | MB | weekly | 2026-08-14 | July 2026 | low income |
| `pdoc_2026_25_mb_monthly_high` | MB | monthly | 2026-04-30 | January 2026 | high income |
| `pdoc_2026_26_sk_biweekly_mid` | SK | bi-weekly | 2026-05-15 | January 2026 | mid income |
| `pdoc_2026_27_sk_semimonthly_cash_benefit` | SK | semi-monthly | 2026-09-15 | July 2026 | benefits |
| `pdoc_2026_28_sk_monthly_cpp2_max` | SK | monthly | 2026-12-31 | July 2026 | CPP2, CPP2 max crossing |
| `pdoc_2026_29_nb_biweekly_mid` | NB | bi-weekly | 2026-02-06 | January 2026 | mid income |
| `pdoc_2026_30_nb_weekly_td1_code0` | NB | weekly | 2026-10-02 | July 2026 | TD1 non-default |
| `pdoc_2026_31_nl_semimonthly_mid` | NL | semi-monthly | 2026-03-31 | January 2026 | mid income |
| `pdoc_2026_32_nl_biweekly_bonus` | NL | bi-weekly | 2026-11-27 | July 2026 | bonus |
| `pdoc_2026_33_pe_biweekly_mid` | PE | bi-weekly | 2026-03-06 | January 2026 | mid income |
| `pdoc_2026_34_pe_monthly_low` | PE | monthly | 2026-09-30 | July 2026 | low income |
| `pdoc_2026_35_nt_biweekly_mid` | NT | bi-weekly | 2026-05-29 | January 2026 | mid income |
| `pdoc_2026_36_nt_semimonthly_high` | NT | semi-monthly | 2026-08-15 | July 2026 | high income |
| `pdoc_2026_37_nu_biweekly_mid` | NU | bi-weekly | 2026-01-23 | January 2026 | mid income |
| `pdoc_2026_38_nu_monthly_zone_union` | NU | monthly | 2026-07-31 | July 2026 | TD1 non-default |
| `pdoc_2026_39_yt_biweekly_mid` | YT | bi-weekly | 2026-05-01 | January 2026 | mid income |
| `pdoc_2026_40_yt_weekly_high_cpp2` | YT | weekly | 2026-07-03 | July 2026 | high income, CPP2, CPP2 max crossing |

## Running the fixtures — `payroll_fixture_runner`

From `backend/`, with the payroll editions of the pay dates loaded
(`python manage.py load_payroll_edition --seed --activate`):

```
python manage.py payroll_fixture_runner                  # all scenarios of the fixture directory
python manage.py payroll_fixture_runner --only qc_       # scenarios whose id contains "qc_"
python manage.py payroll_fixture_runner --verbose        # every line, also of passing scenarios
python manage.py payroll_fixture_runner --strict         # pending scenarios fail too
python manage.py payroll_fixture_runner path/to/file.json other/dir
```

Each scenario's `input` runs through the statutory engine (`calculate_line`, ADR-0016) with the
edition in force on its pay date; every line of `expected` is compared to the cent (a line the
engine doesn't write counts as 0.00). The output lists one line per scenario — `[ok]`, `[FAIL]`,
`[ERROR]` or `[not compared]` (pending capture) — and, for a failing scenario, the diff table:

```
[FAIL] pdoc_2026_01_on_biweekly_mid — Ontario, bi-weekly, mid income (68,000/yr), January edition (pdoc)
  line                  expected        actual        diff
  cpp                     147.61        147.61        0.00  ok
  provincial_tax          120.34        120.35        0.01  DIFF
40 scenario(s): 39 passed, 1 failed, 0 error(s), 0 not compared (pending PDOC capture).
```

(The amounts above only illustrate the layout.) The command exits non-zero on any cent
difference, an invalid file (e.g. expected values on a pending scenario, a missing screenshot of
a captured one), a scenario captured under another edition than the one in force, or an engine
error; with `--strict` also when a scenario is not compared. CI runs it without `--strict` on
every pull request; switch CI to `--strict` once the 40 scenarios are captured.
