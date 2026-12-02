# Client depreciation templates — file schema (I-04-T01)

Status: **draft for sign-off by the project lead — the client's own template files have not been
supplied (Agreement 9.1(b)); `confirmed: false`.** Until they arrive the importer, its tests and the
compliance fixture are built on the **representative "client furniture" template** described in
§5, which follows the plan's rules (I-04: template rows = asset category, book method, rate/life,
convention, residual %, CCA class, half-year flag; a worked example re-computed on import). When
the real files arrive, a different layout is handled by the **Map columns** step (headers are
matched in English and French, any header can be mapped by hand); only a new *kind* of value
would need a change here.

## 1. What a template is

A depreciation template is the method set a practice or an organisation wants new assets to start
with: one row per **asset category**, plus one **worked example** that proves the rows produce the
figures the client expects. It is imported as a **version for a tax year** at one of two levels:

| Level | Who publishes | Applies to |
|---|---|---|
| Organisation | Owner, Admin, Practice admin (`assets.templates`) | that organisation |
| Practice | Practice admin of the acting practice (`assets.templates` + `practice.settings.manage`) | every organisation the practice serves that has no organisation version for the year |

Resolution for an asset (I-04-T06): **organisation version → practice version → seed defaults**
(the asset type's own defaults, I-01-T05). Within a level, the published version with the
greatest tax year that is not after the asset's tax year applies. The **tax year** of an asset is
the year in which the organisation's fiscal year containing its in-service date (else purchase
date, else today) ends — a 31 March year end makes an asset put in service on 1 May 2026 a 2027
asset. A practice serving the organisation through several assignments: the oldest active
assignment whose practice has a version wins.

A **published version is immutable** (I-04-T02): changing a rate means importing a new version.
Publishing a second version for the same level and tax year supersedes the first (it stays
readable, marked *Superseded*). Publishing never changes existing assets; "Apply to existing
assets" (I-04-T07) is an explicit bulk action with a preview.

## 2. File formats

- **XLSX**: the first visible worksheet holds the **classes**; a worksheet named
  `Worked example` (also `Example`, `Exemple`, `Exemple de calcul`, case ignored) holds the worked
  example.
- **CSV**: the classes file; the worked example is a second CSV uploaded with it (same columns as
  the worksheet).

Both are read by the shared B-03 parser (`numo9.imports.parser`): encoding and delimiter detected,
header = first non-empty row, cells trimmed, empty rows skipped, row numbers as in the file.

## 3. Classes sheet

| Column (EN header) | French header | Field | Type | Allowed values | Required |
|---|---|---|---|---|---|
| Category | Type d'immobilisation | `category` | text ≤ 120 | a default asset-type key (`furniture`, `computer`, `vehicles`, `leasehold`, `building`, `machinery`), a default type name (`Furniture and fixtures`…) — stored as its key — or the name of an organisation asset type | yes |
| Description | Description | `label` | text ≤ 200 | free text shown in the versions screen | no |
| Book method | Méthode | `book_method` | choice | `declining balance` / `DB` / `dégressif`; `straight-line` / `SL` / `linéaire` | yes |
| Rate (%) | Taux (%) | `rate` | decimal, 2 places | above 0 and up to 100 (`20`, `20 %`, `20.00`); **declining balance only** | DB |
| Useful life (months) | Durée de vie (mois) | `life_months` | integer | 1 … 1,200; **straight-line only** | SL |
| Convention | Convention | `convention` | choice | `full month` / `half month` (`mois complet` / `demi-mois`); blank = full month | no |
| Residual (%) | Valeur résiduelle (%) | `residual_pct` | decimal, 2 places | 0 ≤ x < 100; blank = 0 | no |
| CCA class | Catégorie DPA | `cca_class_no` | text | a Schedule II class number in force during the tax year (`8`, `10.1`) | yes |
| Half-year rule | Règle de la demi-année | `half_year_rule` | yes / no | `yes`/`no`, `oui`/`non`, `true`/`false`, `1`/`0`; blank = the class's default | no |

Row-level validation (I-04-T04) — each problem is reported with the file's row number and the
column header:

| Code | Rule |
|---|---|
| `assets.templates.category_required` | a category is given |
| `assets.templates.duplicate_category` | a category appears once (case ignored, names folded to keys) |
| `assets.templates.book_method` | the method is one of the two |
| `assets.templates.rate` | the rate is a number above 0 % and up to 100 % (a rate above 100 % is refused) |
| `assets.templates.rate_required` / `rate_not_used` | declining balance needs a rate; straight-line takes none |
| `assets.templates.life` | the life is a whole number of months, 1 … 1,200 |
| `assets.templates.life_required` / `life_not_used` | straight-line needs a life; declining balance takes none |
| `assets.templates.convention` | full month or half month |
| `assets.templates.residual` | a percentage from 0 up to (not including) 100 |
| `assets.templates.cca_class` | the CCA class exists and is in force during the tax year (an unknown class is refused) |
| `assets.templates.half_year` | yes or no |
| `assets.templates.no_rows` | the sheet has at least one class |

## 4. Worked example sheet

One asset and the expected amortization per fiscal year, in a table:

| Column | French | Field | Type |
|---|---|---|---|
| Category | Type d'immobilisation | `category` | the category of a row of the classes sheet (first data row) |
| Cost | Coût | `cost` | amount (`10,000.00`, `$10000`) |
| In-service date | Date de mise en service | `in_service_date` | ISO date (first data row) |
| Fiscal year end | Fin d'exercice | `fiscal_year_end` | `MM-DD` or a date (first data row; blank = 12-31) |
| Fiscal year | Exercice | `year` | the calendar year the fiscal year ends in |
| Amortization | Amortissement | `charge` | amount of the year |
| Closing NBV | Valeur comptable nette | `closing_nbv` | amount at the year end |

The asset columns are read from the first data row; the next rows repeat or leave them blank.

**Self-test** (I-04-T05): the example asset is amortized with the example category's row through
the I-02 book calculators (`numo9.assets.book.schedule` with the fiscal years, declining balance on
each year's opening value), and each year's charge and closing NBV are compared **to the cent**.
Any difference — or a missing example — blocks publishing; the review step shows the diff table
(year · expected · computed · difference). A matching example shows "Worked example reproduced
to the cent".

## 5. The representative "client furniture" template (assumption, `confirmed: false`)

Files: `backend/tests/fixtures/compliance/depreciation_templates/client_furniture_classes.csv` and
`client_furniture_example.csv` (and the same two sheets as an XLSX built from them by the tests).
The rates follow the CCA rates of the classes (a common practice-level policy for small
corporations that keep book = tax where it is acceptable), leasehold straight-line over five years:

| Category | Book method | Rate / life | Convention | Residual | CCA class | Half-year |
|---|---|---|---|---|---|---|
| Furniture and fixtures (`furniture`) | declining balance | 20 % | full month | 0 % | 8 | yes |
| Computer equipment (`computer`) | declining balance | 55 % | full month | 0 % | 50 | yes |
| Vehicles (`vehicles`) | declining balance | 30 % | full month | 0 % | 10 | yes |
| Machinery and equipment (`machinery`) | declining balance | 20 % | full month | 0 % | 8 | yes |
| Leasehold improvements (`leasehold`) | straight-line | 60 months | full month | 0 % | 13 | no |
| Buildings (`building`) | declining balance | 4 % | full month | 0 % | 1 | yes |

Worked example (tax year 2026, year end 31 December): furniture costing **10,000.00**, in service
**1 July 2026** — 2026: 6 months of 20 % = **1,000.00** (NBV 9,000.00); 2027: **1,800.00**
(7,200.00); 2028: **1,440.00** (5,760.00).

Acceptance (I-04): after publishing it, a new *Furniture and fixtures* asset defaults to
**Class 8, declining balance 20 %**, and its schedule equals the worked example.

## 6. To confirm with the client

1. The real column layout (mapped in the importer; saved in the version as `mapping`).
2. Whether the book side really follows the CCA rates or the firm's own book policy.
3. Whether residual values are a percentage of cost (assumed) or an amount.
4. The tax-year rule (fiscal year end's calendar year, assumed).
