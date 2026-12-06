# Payroll edition template (N-12)

A **payroll edition** is one publication of the statutory payroll figures — for example
"T4127 January 2026" — loaded into Numo9 as data (ADR-0015). Every payroll calculation reads the
edition in force on the pay date; no rate, bracket or maximum is written in code.

The Platform Owner uploads an edition as **XLSX**, **CSV** or **JSON**. All three carry the same
sheets and columns, defined once in `backend/numo9/payroll/edition_template.py`.

- Blank XLSX template: `python manage.py payroll_edition_template --xlsx edition-template.xlsx`
- JSON schema (draft 2020-12): `backend/numo9/payroll/data/edition-template.schema.json`
  (regenerate with `--schema`; CI runs `--check` through the test suite)
- In the platform console: `GET /api/v1/platform/payroll-editions/template?kind=xlsx` (or
  `kind=schema`) — the same files, behind `platform.console.view` (N-12-T13).

The console API (N-12-T13, `backend/numo9/payroll/editions_api.py`): upload
(`POST /api/v1/platform/payroll-editions`, multipart `file`), the row-level validation report,
validate / reopen / delete a draft, the diff against the edition in force before it, and
activation with an effective date — upload, validate and activate need
`platform.payroll_editions.manage`, and the person who uploaded an edition can't activate it.
Organisations read the tables in use with `GET /api/v1/o/<org>/payroll/editions?date=`
(`payroll.constants.view`, feature `payroll.core.read`).

## Conventions

- **Rates are fractions**: `0.0595` for 5.95 %, up to 6 decimals.
- **Amounts are dollars**, up to 2 decimals, never negative.
- Brackets start at `0`, each `upper` equals the next `lower`, and the last bracket has an empty
  `upper`.
- Every data sheet has an optional `note` column: where the figure comes from and whether the client
  has confirmed it. **Every figure must be confirmed against the CRA / Revenu Québec publication**
  ("as confirmed by client/CRA T4127") before an edition is activated.

## Sheets

| Sheet | Columns | What it holds |
|---|---|---|
| `metadata` | `key`, `value` | `tax_year`, `edition_name`, `effective_from` (YYYY-MM-DD), `source`, `confirmation` (required); `confirmed` (`yes`/`no`), `notes` |
| `federal` | `lower`, `upper`, `rate`, `constant`, `note` | Federal brackets: rate R and constant K |
| `provinces` | `jurisdiction`, `lower`, `upper`, `rate`, `constant`, `note` | Brackets of the 13 provinces and territories: V and KP (Quebec from TP-1015.F) |
| `provincial_constants` | `jurisdiction`, `code`, `value`, `note` | Named provincial figures (below) |
| `statutory` | `plan`, `code`, `value`, `note` | CPP, CPP2, EI, EI_QC, QPP, QPP2, QPIP (below) |
| `misc` | `code`, `value`, `note` | Named federal figures (below) |
| `claim_codes` | `jurisdiction`, `code`, `claim_from`, `claim_to`, `tc`, `note` | TD1 claim codes 0–10 per jurisdiction (optional sheet) |

Jurisdiction codes: `FED` (claim codes only) and `AB BC MB NB NL NS NT NU ON PE QC SK YT`.

### Statutory codes

| Plan | Required codes | Optional |
|---|---|---|
| `CPP` | `rate`, `ympe`, `basic_exemption`, `max_contribution` | `base_rate` |
| `CPP2` | `rate`, `yampe`, `max_contribution` | — |
| `EI` | `rate`, `mie`, `max_premium`, `employer_multiplier` | — |
| `EI_QC` | `rate`, `max_premium` | — |
| `QPP` | `rate`, `ympe`, `basic_exemption`, `max_contribution` | `base_rate` |
| `QPP2` | `rate`, `yampe`, `max_contribution` | — |
| `QPIP` | `employee_rate`, `employer_rate`, `max_insurable`, `max_employee`, `max_employer` | — |

### Federal (`misc`) codes

Required: `bpaf_max`, `bpaf_min`, `cea`, `quebec_abatement`. Optional: `bpaf_phaseout_start`,
`bpaf_phaseout_end`, `lcf_rate`, `lcf_max`, and the automobile benefit figures (N-03-T09, CRA
T4130 method — the calculator names a missing one): `auto_standby_rate` (0.02),
`auto_standby_rate_sales` (0.015), `auto_lease_numerator` / `auto_lease_denominator` (2 ÷ 3),
`auto_period_days` (30), `auto_reduced_km_per_period` (1,667), `auto_business_use_threshold`
(0.5), `auto_operating_rate` (0.34 per km in 2026), `auto_operating_rate_sales` (0.31),
`auto_operating_election` (0.5), and the CPP / QPP age limits the statutory engine reads
(N-04-T05 — it names a missing one when a worker's date of birth is known): `cpp_min_age` (18),
`cpp_max_age` (70), `qpp_min_age` (18), `qpp_max_age` (73, client to confirm) and the federal
labour-sponsored funds credit `lcf_rate` (0.15) / `lcf_max` (750, N-04-T11). The seeded 2026
editions carry them (unconfirmed, like every seeded figure).

### Provincial constant codes

Required for every province and territory: `bpa`. Optional: `bpa_min`, `bpa_phaseout_start`,
`bpa_phaseout_end`, `surtax_threshold_1`, `surtax_rate_1`, `surtax_threshold_2`, `surtax_rate_2`,
`tax_reduction_basic`, `tax_reduction_dependant`, `tax_reduction_threshold`,
`tax_reduction_rate`, `low_income_reduction`, `low_income_threshold`, `low_income_rate`,
`employment_amount`, `supplemental_credit_threshold` / `supplemental_credit_rate` (Alberta
*K5P*, N-04-T15), `lcp_rate` / `lcp_max` (provincial labour-sponsored funds credit *LCP*), and
`worker_deduction_rate` / `worker_deduction_max` (Quebec deduction for workers, TP-1015.F factor
*H*, N-04-T16), and the health premium tiers (Ontario, N-04-T13) `health_premium_threshold_N`,
`health_premium_rate_N`, `health_premium_max_N` for N = 1 … 5 — tier N applies above its threshold:
premium = min(max_N, max_(N−1) + rate_N × (A − threshold_N)). An unknown code is an error (it is
usually a typo).

## File formats

**XLSX** — one worksheet per sheet, named as above, header in the first row. A `readme` worksheet
(and any other worksheet) is ignored.

**CSV** — one file. Every row has a `sheet` column naming its sheet, plus the union of the
columns: `sheet, key, value, lower, upper, rate, constant, note, jurisdiction, code, plan,
claim_from, claim_to, tc`. Each row fills only the columns of its sheet.

**JSON** — an object with `template_version` (`"1"`), `metadata` (an object of the metadata keys)
and one array of row objects per sheet:

```json
{
  "template_version": "1",
  "metadata": {"tax_year": 2026, "edition_name": "T4127 January 2026",
               "effective_from": "2026-01-01", "source": "CRA T4127 January 2026",
               "confirmation": "as confirmed by client/CRA T4127", "confirmed": "no"},
  "federal": [{"lower": "0", "upper": "58523", "rate": "0.14", "constant": "0"}],
  "statutory": [{"plan": "CPP", "code": "rate", "value": "0.0595"}]
}
```

## What the upload checks

1. **Parsing** (N-12-T04): every cell has the right type (row-level report: sheet, row, field,
   message).
2. **Semantic checks** (N-12-T05): brackets ascending and contiguous from 0; rates between 0 and 1;
   bracket constants consistent with the rates (within 1.00); YMPE < YAMPE; CPP / QPP maximum =
   rate × (YMPE − basic exemption), CPP2 / QPP2 maximum = rate × (YAMPE − YMPE), EI maximum =
   rate × MIE, QPIP maxima = rate × maximum insurable — each within 0.01; all 13 provinces and
   territories present with their brackets and `bpa`; required codes present; claim codes
   contiguous.
3. **Duplicate guard** (N-12-T06): the same file (SHA-256) can't be uploaded twice.

A valid upload becomes a **draft** edition, then **validated**; the Platform Owner reviews the
diff against the edition in force and **activates** it with an effective date (ADR-0015).

## Seeded 2026 editions (N-12-T12)

`backend/numo9/payroll/data/editions/t4127-2026-01.json` (effective 1 January 2026) and
`t4127-2026-07.json` (effective 1 July 2026) are loaded with
`python manage.py load_payroll_edition --seed --activate` (idempotent; CI and demo use it).

!!! warning "Unconfirmed seed — not for production pay runs"
    Every figure's note and the edition metadata say **"as confirmed by client/CRA T4127"** and
    `confirmed: no`. The client confirms or replaces them before production use
    (Agreement 9.1(c)):

    - **CPP, CPP2, EI, Quebec EI, QPP, QPP2, QPIP** — the Project Plan §1.7 (2026) figures; Quebec
      EI and QPIP maxima and the QPP2 maximum are derived from them (rate × maximum).
    - **Federal** — rates 14 / 20.5 / 26 / 29 / 33 %, thresholds 58,523 / 117,045 / 181,440 /
      258,482, BPAF 16,452 (min 14,829), CEA 1,501: T4127 January 2026 as far as GMA knows; K
      constants computed from the brackets.
    - **AB, ON, YT** — 2026 figures to the best of GMA's knowledge (medium confidence);
      **MB** — 2025 figures (indexation paused by Manitoba Budget 2025).
    - **BC, NB, NL, NS, NT, NU, PE, SK** — **2025 figures carried forward**: the 2026 indexed
      figures are *not* entered and must be replaced from T4127 2026.
    - **QC** (Revenu Québec, entered by N-04-T16, client to confirm) — 2026 brackets 14 % to
      54,345, 19 % to 108,680, 24 % to 132,245, 25.75 % above (indexed 2.05 %; K 0 / 2,717 /
      8,151 / 10,465 as printed in TP-1015.F), basic personal amount 18,952, deduction for
      workers 6 % up to 1,450.
    - Not loaded: claim codes 2–10 (codes 0–1 only, none for Quebec), federal LCF.
    - The July edition copies the January figures: GMA has no confirmed list of the July 2026
      T4127 changes.
    - **Provincial engine figures (N-04, client to confirm)** — YT `employment_amount` 1,501
      (*K4P*, T4127 January 2026 table 8.23); ON tax reduction `tax_reduction_basic` 300 and
      `tax_reduction_dependant` 554 (2025's 544 indexed 1.9 %; a reading of T4032ON gave 575 —
      to check) and the Ontario Health Premium tiers (20,000 / 36,000 / 48,000 / 72,000 /
      200,000 at 6 / 6 / 25 / 25 / 25 %, maxima 300 / 450 / 600 / 750 / 900); BC tax reduction
      `tax_reduction_basic` 575, `tax_reduction_threshold` 25,570, `tax_reduction_rate` 0.0356
      (2026 figures, while the seeded BC brackets are still 2025's); MB basic amount phase-out
      (`bpa_min` 0, `bpa_phaseout_start` 200,000, `bpa_phaseout_end` 400,000 — *BPAMB*); YT
      phase-out like the federal BPAF (14,829 / 181,440 / 258,482 — *BPAYT*); AB supplemental
      credit threshold 4,896 (8 % × 61,200) and rate 0.25 (*K5P*); LCP rate / maximum MB 0.15 /
      1,800, NB 0.20 / 2,000, NS 0.20 / 2,000, SK 0.175 / 875. T4127 January 2026 has no
      low-income reduction or surtax other than Ontario's (none for NS, NL, PE).
