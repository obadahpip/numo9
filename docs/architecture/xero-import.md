# Xero importer — "Move to Numo9" (T-01)

| | |
|---|---|
| **Deliverable** | T-01 · Xero importer, Phase 5 (Migration, UAT and go-live) |
| **Branch** | `feature/T-01-xero-import` |
| **Code** | `backend/numo9/xero_import/` (batches, files, rows, external references, mapping decisions, detectors, mappers, dry run); `frontend/src/xeroimport/` (wizard) |
| **Wireframes** | [T-01 wireframes](../design/wireframes.md#t-01-move-to-numo9-xero-importer-t-01-t03) |
| **Depends on** | A-01, A-03, A-04, A-05, A-06, A-08, B-01, B-03, C-01, C-02, C-05, C-06, D-03a, D-05, D-06, E-02, E-03, F-01, F-02, G-01, G-02, H-01, I-01, I-03, K-02, K-03, K-09, N (YTD), R-01 |
| **Gaps** | 15, 21, 29, 30, 45, 47, 33/36/59 (on import), 37, 44, 54, 57 |

## Objective (restated, T-01-T01)

**What exists.** An organisation can start fresh, import contacts (B-03), items (H-01), fixed
assets (I-01), a chart of accounts (C-01-T13), bank statements (F-02) and enter or import
conversion balances with open invoices and bills (C-05). Each of these is a separate screen with
its own file format; nothing reads Xero's exports as a set, nothing keeps Xero's IDs, and nothing
proves that the migrated books equal Xero's.

**What changes.** One self-service wizard, *Move to Numo9*, takes the standard Xero exports (CSV
or XLSX, any column order, any common encoding and date format), detects what each file is,
proposes every mapping as a decision with its reason (account type and number, the 820 Sales Tax
split, GIFI, tax codes by document date, contacts and duplicates, items, CCA classes), shows a
dry run that writes nothing, then imports through the existing services, ties the trial balance
out to 0.00 per month and only then finalises and locks.

**Why.** Migration is the acquisition funnel (phase plan §1.2): Profitex and the pilot client
move first, then any practice moves any client unaided. Xero's own conversion silently posts
unbalanced openings to *Historical Adjustment* (teardown §6.11) and matches contacts by name
(§3.3) — Numo9 must block the first and key everything on stable IDs.

**Done (deliverable acceptance).** TB difference 0.00 for Profitex and the pilot client;
exceptions report produced on import; self-service for any organisation (an accountant other
than GMA completes Flow A on a fixture organisation unaided); re-import creates 0 duplicates and
0 changes; finalisation impossible while the difference ≠ 0.00; the dry run writes nothing.

**This branch (T-01-T01 … T30)** builds the foundations, the detectors and mappers, the review
API and screens and the dry-run engine and report. Loaders (T31 … T44), tie-out, finalise,
undo, reports and the operator commands (T45 … T60) plug into the seams named below.

### Business rules carried by every task

- Organisation-scoped (A-01); permission **`data.import`** (A-03); the feature is part of every
  package and of the trial — never gated (the plan's `platform.migration`; the endpoints declare
  it as part of every organisation).
- One active (not finalised, not undone) batch per organisation; a finalised organisation can
  only run a *history import* into unlocked periods.
- Nothing reaches the ledger except through the posting engine (C-02) and the conversion-balance
  service (C-05); an unbalanced opening **blocks** — no balancing line, ever.
- Idempotent: every imported record is matched on Xero's stable ID through `ExternalRef`
  (`ContactID`, `InvoiceID`, `AccountID`, `JournalID`…), never by name; blank cells never clear a
  field.
  The keys per record type and the matching and conversion rules are recorded in the
  [data dictionary](../reference/data-dictionary.md#xero-import-rules) (T-01-T60).
- Tax rates map to effective-dated Numo9 codes **by document date**: an expired Xero rate (MB RST
  before 1 Jul 2019, NS HST 15 % before 1 Apr 2025) never maps to a current code.
- Every automatic choice is a `MappingDecision` with a reason; retypes and the 820 split need a
  person's decision before the dry run.

## Reuse, don't duplicate (inventory)

| Need | Existing service (reuse) | How T-01 uses it |
|---|---|---|
| Read CSV / XLSX into text cells, encoding, delimiter, zip-bomb guard | `numo9.imports.parser.parse_file` (B-03-T02) | T09 wraps it: header-row search below report titles, XLSX sheet pick, 20-row preview; no second parser |
| Column → field suggestion (EN / FR, fuzzy), mapping validation, header fingerprint | `numo9.imports.mapping.suggest / check_mapping / header_key`, `numo9.imports.fields.register_entity` (B-03-T03) | each Xero export type is registered as an import entity `xero.<type>`; T12 adds practice-level profiles on top |
| Saved mappings for an organisation | `numo9.imports.models.ImportMapping` | used when the organisation has no practice; practice profiles are `ImportMappingProfile` |
| File storage under the organisation prefix, MIME by content, ClamAV | `numo9.files.storage` (A-06), `numo9.files.filetypes.detect`, `numo9.files.clamav.scan` through the L-04 pattern of `numo9.sheets.uploads.SCAN_HOOKS` | T08 upload: same checks, 100 MB import limit, dedupe by SHA-256 within the batch |
| Background jobs, idempotency, progress in the job tray | `numo9.jobs.runtime.org_job / start_job / report_progress` (A-08) | T14 parser job (chunk key = file SHA + chunk); T29 dry run |
| Notifications | `numo9.notifications.services.notify` with a registered event | "Files checked" when the parser job finishes |
| Audit | `numo9.audit.mixins.AuditedModel`, `numo9.audit.service.record`, `audit_batch` (A-04) | batches, files, decisions are audited models; bulk decision changes recorded per decision |
| Posting engine | `numo9.ledger.services.post_journal` (C-02) | loaders only (T36 … T41); the dry run runs them in a rolled-back transaction |
| Conversion balances, open AR/AP, difference, finalise, lock | `numo9.conversion.services / documents / difference / finalise / tb_import.parse_amount` (C-05) | T33 … T35 openings; T49 finalise; T13 reuses `parse_amount` |
| Contacts import, matching, duplicates, merge | `numo9.contacts.import_engine.import_contacts`, `import_match.match_contact`, `duplicates.name_key / tax_id_key`, `merge` (B-01 / B-03) | T21 duplicate detection with the same keys; T32 loader |
| Bank statement import, line fingerprints | `numo9.banking.statements.parsers / fingerprint` (F-02) | T41 dedupe key (account, date, amount, reference) |
| Chart of accounts: types, sub-types, system roles, template, renumber | `numo9.ledger.models.AccountSubtype / SystemRole / SUBTYPE_TYPE`, `numo9.ledger.template.get_template` (coa_ca_v1), `numo9.ledger.renumber` (C-01) | T15 type table, T16 renumber proposals into the template's 4-digit codes |
| GIFI | `numo9.ledger.gifi` master list, `numo9.tax.gifi_suggest.suggest` (G-07-T03) | T18 template code + rapidfuzz name match, falling back to G-07's keyword/type rules |
| Tax codes, effective dating | `numo9.tax.seed.load_tax_seed` (`tax_ca.json`), `numo9.tax.resolver.code_for / check_code` (G-01 / G-02) | T19 maps Xero rates to code keys valid on the document date |
| Items | `numo9.items.importing.import_items` (H-01) | T22 mapping, T42 loader |
| Fixed assets, CCA classes | `numo9.assets.importing.import_assets`, `numo9.assets.cca.load_cca_seed` (I-01 / I-03) | T23 CCA suggestions, T42 loader |
| Tenant sweep | `numo9.tenancy.sweep.SWEEP_FACTORIES` | every new model registered (T04 …) |

Never re-implemented here: a CSV/XLSX reader, a fuzzy header matcher, a virus scanner client, a
job runner, a journal writer, a conversion-balance calculator, a contact matcher.

## Module layout (`numo9.xero_import`)

| Module | Task | Purpose |
|---|---|---|
| `models.py` | T04 – T07, T12 | `ImportBatch`, `ImportFile`, `ImportRow`, `ExternalRef`, `MappingDecision`, `ImportMappingProfile` |
| `uploads.py` | T08 | upload checks, storage, SHA-256 dedupe |
| `dialect.py` | T09 | encoding / delimiter / sheet / header row, preview |
| `signatures.py` | T10 | header signatures of the Xero exports, `detect_type` |
| `dates.py` | T11 | date-format detection and parsing |
| `columns.py` | T12 | column mapping and profiles |
| `schemas.py` | T13 | Pydantic row schemas |
| `parsing.py`, `tasks.py` | T14 | chunked, resumable parser job |
| `mappers/` | T15 – T23 | CoA, retype, sales-tax split, GIFI, tax codes, exempt defaults, contacts, items, assets |
| `decisions.py`, `api.py` | T24 | decision review API |
| `dryrun.py` | T29 | dry-run engine and loader registry |
