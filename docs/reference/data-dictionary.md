# Data dictionary

One entry per table: what a row is, each column, its rules and who writes it. Entries are added
with the deliverable that creates the table (T-04 assembles the complete dictionary for go-live).

## General ledger (`ledger`)

### `ledger_account` — Account {#ledger-account}

An account of an organisation's chart (C-01). Business record: `OrgOwnedModel` (scoped to the
active organisation, soft delete, public UUID) and `AuditedModel` (every change in the audit log).
Design: [Chart of accounts](../architecture/chart-of-accounts.md).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id` | bigint | no | Primary key (never shown; references use it) |
| `public_id` | uuid | no | Id in URLs and APIs; unique |
| `organisation_id` | bigint → `tenancy_organisation` | no | Owning organisation; `PROTECT` |
| `code` | varchar(10) | no | 1–10 letters, digits, `.`, `-`; **unique per organisation without case** (`ledger_account_code_unique_per_org`); renumbered by `renumber_account` only |
| `name_i18n` | jsonb | no | Name per language `{"en-ca": …, "fr-ca": …}`; English required, ≤ 150 characters each; read in the active language with English fallback |
| `description` | text | no | Optional longer description (empty string when none) |
| `type` | varchar(16) | no | `asset`, `liability`, `equity`, `revenue`, `expense`; follows the sub-type |
| `subtype` | varchar(32) | no | One of 24 sub-types; must belong to `type` (`ledger_account_subtype_in_type`) |
| `parent_id` | bigint → `ledger_account` | yes | Parent for sub-accounts: same organisation and type, depth ≤ 4, parent not a system, archived or posted-to account; `PROTECT`; never itself (`ledger_account_not_own_parent`) |
| `system_role` | varchar(32) | no | Empty, or the role the engine posts to (`ar`, `ap`, `gst_hst_payable`, `itc_receivable`, `pst_payable`, `qst_payable`, `qst_itr`, `retained_earnings`, `current_year_earnings`, `rounding`, `suspense_conversion`, `unpaid_expense_claims`, `wages_payable`, `cpp_payable`, `qpp_payable`, `ei_payable`, `qpip_payable`, `income_tax_withheld`, `vacation_payable`, `workers_comp_payable`, `eht_payable`, `inventory`, `fx_gain_loss`); one account per role per organisation (`ledger_account_one_per_system_role`); immutable once set |
| `is_bank` | boolean | no | True for every `bank` sub-type (`ledger_account_bank_subtype_is_bank`); allowed only on `bank`, `current_liability`, `non_current_liability` (`ledger_account_is_bank_subtype`) |
| `gifi_code` | varchar(4) → `ledger_gificode.code` | yes | CRA GIFI code; must exist, not be a total line, and fit the type's sections; `PROTECT` |
| `require_contact` | boolean | no | Journal lines on the account must name a contact (enforced by C-03) |
| `require_tracking` | boolean | no | Journal lines must carry a tracking category (C-03) |
| `require_attachment` | boolean | no | Journals hitting the account need an attachment (C-03) |
| `default_tax_key` | varchar(60) | no | Default tax code key: `purchase.<PROV>.standard`, `purchase.<PROV>.standard.itc50`, `sales.<PROV>.standard`, `purchase.exempt`, `sales.exempt`, or empty; resolved to a G-01 tax code in Phase 1 |
| `status` | varchar(16) | no | `active` or `archived` (system accounts: never archived) |
| `archived_at` | timestamptz | yes | Set when archived, cleared when reactivated (not in the audit diff: `status` is) |
| `template_ref` | varchar(40) | no | Template row the account came from (`ca_v1:1100`); survives renumbering; empty for user-created accounts |
| `created_by_id` | bigint → `accounts_user` | yes | Who created it (empty for system processes) |
| `created_at`, `updated_at` | timestamptz | no | Set automatically |
| `deleted_at` | timestamptz | yes | Soft delete; refused for system accounts and accounts with transactions |

Indexes: `(organisation, parent)`, `(organisation, type, code)`, the unique indexes above.
Audit actions: `ledger.account.created`, `.updated`, `.deleted`, `.restored`, `.renumbered`; a
template load is one batch (`audit.batch`, meta: template, version, province).

### `ledger_gificode` — GIFI code {#ledger-gificode}

One line of the CRA General Index of Financial Information (C-01-T04). Platform data (the same for
every organisation; allow-listed in `tenancy.checks.PLATFORM_MODELS`), seeded by migration.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id` | bigint | no | Primary key |
| `code` | varchar(4) | no | Unique; exactly 4 digits (`ledger_gifi_code_4_digits`) |
| `description` | varchar(200) | no | CRA description (English; French with Phase 6) |
| `section` | varchar(40) | no | `current_assets`, `tangible_capital_assets`, `intangible_capital_assets`, `long_term_assets`, `current_liabilities`, `long_term_liabilities`, `shareholder_equity`, `partners_capital`, `retained_earnings`, `other_comprehensive_income`, `revenue`, `cost_of_sales`, `operating_expenses`, `farm_revenue`, `farm_expenses`, `extraordinary_items_and_taxes` |
| `is_summary` | boolean | no | Total or computed line (e.g. 1599, 3620, 9367); never mapped to an account |
| `schedule` | smallint | no | T2 schedule (G-07-T01): `100` balance sheet (1000–3849), `125` income statement incl. other comprehensive income (7000–9999) |
| `sign` | smallint | no | `1` = a debit balance is reported positive (assets, cost of sales, expenses, taxes, dividends 3700–3702, 3741), `-1` = a credit balance is reported positive (liabilities, equity, revenue, OCI, profit lines 8519/9369/9899/9970/9998/9999); `ledger_gifi_sign_valid` |
| `list_version` | varchar(40) | no | CRA list the row comes from: `RC4088(E) Rev. 23` |
| `published_on` | date | no | Publication date of that list: 2023-08-23 |
| `retired_in` | varchar(40) | no | Empty, or the list version that dropped the code (kept for history) |

### `ledger_journalentry` — Journal entry {#ledger-journalentry}

The header of one double-entry journal (C-02-T02, [ADR-0003](../adr/0003-posting-engine-and-book-dimension.md)).
Business record: `OrgOwnedModel` and `AuditedModel`; row-level security (`org_isolation`).
Design: [Posting engine](../architecture/posting-engine.md).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `number` | bigint ≥ 0 | yes | Journal number, given when posted from the organisation's `JournalSequence`; unique per organisation (`ledger_journal_number_unique_per_org`) |
| `date` | date | no | Accounting date of every line |
| `type` | varchar(32) | no | `manual`, `sales`, `purchase`, `payment`, `payroll`, `opening`, `adjustment`, `reversal`, `bank`, `transfer`, `loan_disbursement`, `loan_payment`, `loan_accrual` (modules add types); not empty (`ledger_journal_type_required`) |
| `status` | varchar(20) | no | `draft`, `awaiting_approval`, `posted`, `reversed` (`ledger_journal_status_valid`); posted/reversed have `number` and `posted_at`, the others no number (`ledger_journal_number_when_posted`) |
| `source_type`, `source_id` | varchar(60), varchar(64) | no | The document that posted it (`sales.Invoice` + public id); empty for manual journals; index `(organisation, source_type, source_id)` |
| `narration` | text | no | What the entry is for |
| `book_scope` | varchar(16) | no | `both`, `accounting`, `tax` — the books its lines touch (`ledger_journal_book_scope_valid`) |
| `reversal_of_id` | bigint → `ledger_journalentry` | yes | The entry this one reverses; one-to-one (an entry is reversed once); never itself (`ledger_journal_not_own_reversal`); `PROTECT` |
| `posted_by_id` | bigint → `accounts_user` | yes | Who posted it |
| `posted_at` | timestamptz | yes | When it was posted |

Index `(organisation, date)`. Audit actions: `ledger.journalentry.created`, `.updated`.

### `ledger_journalline` — Journal line {#ledger-journalline}

One debit or credit of an entry (C-02-T02). `OrgOwnedModel` without public id, creator or soft
delete; not audited line by line (the entry's posting event lists its lines); row-level security.
Partition-ready: primary key `(organisation_id, id)` (C-02-T03 hash-partitions by organisation).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `organisation_id` | bigint → `tenancy_organisation` | no | The entry's organisation (set from the entry); partition and RLS key |
| `id` | bigint | no | From `ledger_journalline_id_seq` (owned by the column) |
| `entry_id` | bigint → `ledger_journalentry` | no | `PROTECT` |
| `line_no` | smallint ≥ 0 | no | Order in the entry; unique per entry (`ledger_line_no_unique`) |
| `account_id` | bigint → `ledger_account` | no | Leaf, active account of the organisation (checked by the engine); `PROTECT` |
| `debit`, `credit` | numeric(18,2) | no | Non-negative (`ledger_line_debit_not_negative`, `ledger_line_credit_not_negative`); exactly one > 0 (`ledger_line_one_side`) |
| `book` | varchar(16) | no | `both`, `accounting`, `tax` (`ledger_line_book_valid`) |
| `date` | date | yes | The entry's date, copied by the database on insert (trigger `ledger_journalline_a_fill_date`) and kept equal when a draft's date changes (K-01-T04); filled on every line |
| `contact_id` | bigint → `contacts_contact` | yes | Contact on the line (C-03-T02); `PROTECT` |
| `tracking` | jsonb | no | Tracking categories (C-03) |
| `description` | varchar(500) | no | Line description |
| `tax_code` | varchar(60) | no | Tax code key (G-01) |
| `currency` | varchar(3) | yes | R-02-T01: the document's currency when it isn't the base one; empty on a base-currency line. Set together with `foreign_amount` (`ledger_line_foreign_currency_pair`) |
| `foreign_amount` | numeric(18,2) | yes | R-02-T01: the line's amount in `currency`, signed like the line (debit +, credit −; 0 for a CAD-only adjustment such as a revaluation). `debit` / `credit` stay the base-currency amount |
| `exchange_rate` | numeric(20,10) | yes | R-02-T01: the rate the conversion used (1 `currency` in the base); > 0 (`ledger_line_exchange_rate_positive`) |
| `created_at`, `updated_at` | timestamptz | no | Set automatically |

Indexes `(organisation, account, book)` (trial balance), `(organisation, account, date, book)`
(report aggregation, K-01-T04) and `(organisation, entry)`.

### `ledger_journalsequence` — Journal number sequence {#ledger-journalsequence}

The organisation's gap-free journal numbering (C-02-T05). `OrgOwnedModel`; not audited (one
update per posting); written only by `numo9.ledger.sequence.allocate_journal_number`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; one row per organisation (`ledger_journalseq_one_per_org`) |
| `next_number` | bigint | no | The number the next posting takes; ≥ 1 (`ledger_journalseq_next_positive`) |
| `prefix` | varchar(10) | no | Display prefix, `JE-` by default |
| `padding` | smallint | no | Display digits, 6 by default, ≤ 12 (`ledger_journalseq_padding_max`) |

### `ledger_recurringjournaltemplate` — Recurring journal {#ledger-recurringjournaltemplate}

A journal that repeats on a schedule (C-04-T04). `OrgOwnedModel` and `AuditedModel`; validated by
`numo9.ledger.recurring.validate_template` (codes `ledger.recurring.*`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `name` | varchar(200) | no | Shown in lists and on every generated journal's source |
| `narration` | varchar(1000) | no | Narration of each generated journal |
| `journal_type` | varchar(20) | no | A selectable type only (General, Adjusting, Reclass, Tax adjustment) |
| `lines` | jsonb | no | `[{account, debit, credit, book, contact, description}]` — public ids, one side per line, two decimals, ≥ 2 lines, balanced |
| `rrule` | varchar(500) | no | RFC 5545 rule (`FREQ=MONTHLY;INTERVAL=1`); daily, weekly, monthly or yearly; no `DTSTART` |
| `start_date` / `end_date` | date | no / yes | First possible occurrence; last (inclusive); end ≥ start (`ledger_recur_end_after_start`) |
| `mode` | varchar(10) | no | `draft` or `post` (`ledger_recur_mode_valid`) |
| `next_run` | date | yes | Next occurrence still to generate; empty when the schedule is over |
| `paused` | boolean | no | Paused templates generate nothing |
| `version` | integer | no | +1 on every edit; stored on each run |

### `ledger_recurringjournalrun` — Recurring journal run {#ledger-recurringjournalrun}

One occurrence of a recurring journal (C-04-T06). `OrgOwnedModel`; written only by the generator.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `template_id` | bigint → `ledger_recurringjournaltemplate` | no | `CASCADE` |
| `occurrence_date` | date | no | **Unique per template** (`ledger_recur_run_once`): the idempotency row of the tick |
| `template_version` | integer | no | The template's version when generated |
| `status` | varchar(10) | no | `created` or `skipped` (`ledger_recur_run_status_valid`) |
| `entry_id` | bigint → `ledger_journalentry` | yes | The journal generated (one-to-one) |
| `code` / `message` | varchar / text | no | Why an occurrence was skipped (e.g. `lock.violation`) |

## Sales tax settings (`tax`) {#tax-settings}

### `tax_taxsettings` — Tax settings {#tax-taxsettings}

The organisation's sales-tax settings (G-06-T02), one row per organisation
(`tax_settings_one_per_org`), read and created by `numo9.tax.settings.tax_settings`.
`OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `basis` | varchar(10) | no | `accrual` (default) or `cash` — the default basis of tax reports (`tax_settings_basis_valid`) |
| `rounding_mode` | varchar(10) | no | `line` (default) or `document` (`tax_settings_rounding_valid`) |
| `quick_method` / `quick_method_from` | boolean / date | no / yes | GST/HST quick-method election; dated when elected (`tax_settings_quick_method_dated`) |
| `default_codes` | jsonb | no | `{"sales": {"revenue": code}, "purchase": {"expense": code, …}}` — code keys of this organisation on that side |

## GIFI & T2 export (`tax`) {#tax-gifi}

### `tax_gifimapping` — GIFI mapping {#tax-gifimapping}

A dated change of an account's GIFI code (G-07-T02): from `effective_from` on the account reports
on `gifi_code`. The account's own `ledger_account.gifi_code` is the base mapping, in force when no
dated mapping applies; a sub-account without either inherits its parent's mapping
(`numo9.tax.gifi_mapping.resolve`). `OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `account_id` | bigint → `ledger_account` | no | The account (by id: renumbering keeps the mapping); `PROTECT` |
| `gifi_code` | varchar(4) → `ledger_gificode.code` | no | Must exist, not be a total line and fit the account (G-07-T04); `PROTECT` |
| `effective_from` | date | no | First day the mapping is in force; one live row per account and date (`tax_gifimapping_one_per_account_date`) |
| `note` | varchar(200) | no | Why the mapping changed (optional) |

### `tax_schedule141` — Schedule 141 answers {#tax-schedule141}

The notes-checklist answers of one tax year (G-07-T06), one live row per organisation and year end
(`tax_schedule141_one_per_year`); until saved, `numo9.tax.schedule141.block` offers defaults from
the organisation's practice. `OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `year_end` | date | no | The tax year end |
| `engagement_type` | varchar(16) | no | `audit`, `review`, `compilation` (formerly Notice to Reader) or `none` (`tax_schedule141_engagement_valid`) |
| `prepared_by_practice` | boolean | no | The organisation's practice prepared the statements (false with `none`) |
| `accountant_name` | varchar(200) | no | Accountant or firm (default: the practice's name) |
| `professional_designation`, `connected`, `reservation` | boolean | no | Parts 1 and 3: designation, connected with the corporation, reservation expressed (false with `none`) |
| `notes_prepared`, `subsequent_events`, `asset_revaluation`, `contingent_liabilities`, `commitments`, `joint_ventures` | boolean | no | Part 4 other information |
| `accounting_standard` | varchar(8) | no | `aspe`, `ifrs` or `other` (`tax_schedule141_standard_valid`) |

## Conversion balances (`conversion`) {#conversion}

### `conversion_conversionsession` — Conversion {#conversion-conversionsession}

The organisation's conversion to Numo9 (C-05-T01). `OrgOwnedModel` and `AuditedModel`; started
by `numo9.conversion.services.start_conversion`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; **one per organisation** among undeleted rows (`conversion_one_per_org`) |
| `conversion_date` | date | no | The first day the books are kept in Numo9 |
| `status` | varchar(10) | no | `draft` or `finalised` (`conversion_status_valid`) |
| `finalised_by_id`, `finalised_at` | bigint → `accounts_user`, timestamptz | yes | Who finalised and when; a finalised session is dated (`conversion_finalised_dated`) |
| `opening_entry_id` | bigint → `ledger_journalentry` | yes | The opening journal finalising posted (C-05-T05); a finalised session has one (`conversion_finalised_posted`) |
| `lock_balances` | boolean | no | Lock the GL, AR and AP for everyone except advisers at the conversion date − 1 on finalise (C-05-T06) |
| `step` / `completed_steps` | varchar(10) / jsonb | no | The wizard's saved progress (C-05-T10): `date`, `bank`, `invoices`, `bills`, `other`, `review` |

### `conversion_conversionline` — Conversion line {#conversion-conversionline}

One account's opening balance in the conversion (C-05-T02). `OrgOwnedModel` and `AuditedModel`;
written by `numo9.conversion.services.set_line` and the TB import (C-05-T08).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `session_id` | bigint → `conversion_conversionsession` | no | `CASCADE`; a finalised session takes no new line |
| `account_id` | bigint → `ledger_account` | no | `PROTECT`; one line per account per session (`conversion_line_one_per_account`) |
| `debit` / `credit` | numeric(18,2) | no | One side only, positive (`conversion_line_one_side`) |
| `description` | varchar(500) | no | Optional note |
| `contact_id` | bigint → `contacts_contact` | yes | For an account that requires a contact (C-05-T09); posted on the opening journal's line |

### `conversion_openingdocument` — Opening document {#conversion-openingdocument}

Links the conversion to an invoice or a bill open at the conversion date (C-05-T03). The document
itself is a `sales_invoice` / `purchases_bill` with `is_opening = true`. `OrgOwnedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `session_id` | bigint → `conversion_conversionsession` | no | `CASCADE` |
| `kind` | varchar(8) | no | `invoice` or `bill`; exactly the matching target is set (`conversion_document_one_target`) |
| `invoice_id` / `bill_id` | bigint → `sales_invoice` / `purchases_bill` | yes | One-to-one, `CASCADE` |
| `outstanding` | numeric(18,2) | no | What was owed at the conversion date, > 0 (`conversion_document_outstanding`): what the AR/AP control line must add up to |

### `conversion_conversioncorrection` — Conversion correction {#conversion-conversioncorrection}

A correcting opening journal posted by an adviser after finalising (C-05-T07). `OrgOwnedModel`
and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; `created_by` is the adviser |
| `session_id` | bigint → `conversion_conversionsession` | no | `PROTECT` |
| `entry_id` | bigint → `ledger_journalentry` | no | One-to-one, `PROTECT`: the correcting journal (type `opening`) |
| `reason` | text | no | Why the opening balances were corrected |

## Assurance (`assurance`) {#assurance}

The exceptions engine (K-09; rules in [Assurance rules](../specs/assurance-rules.md)). All three
tables are `OrgOwnedModel` with row-level security.

### `assurance_exceptionruleconfig` — Assurance rule setting {#assurance-exceptionruleconfig}

An organisation's settings of one rule (K-09-T03); no row = the rule's defaults. `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; one row per organisation and rule (`assurance_rule_config_unique`) |
| `rule_code` | varchar(60) | no | A registered rule code (`NEG_CASH`, `BACKDATED`…) |
| `enabled` | boolean | no | The rule runs |
| `severity` | varchar(10) | no | Empty (the rule's default) or `info` / `warning` / `critical` (`assurance_rule_config_severity_valid`) |
| `params` | jsonb | no | Parameter values, validated against the rule's schema; missing keys take the defaults |

### `assurance_exceptionrun` — Assurance run {#assurance-exceptionrun}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `trigger` | varchar(10) | no | `manual`, `nightly` or `posting` (incremental) |
| `status` | varchar(10) | no | `running`, `succeeded`, `failed` |
| `started_at` / `finished_at` | timestamptz | no / yes | |
| `scope` | jsonb | no | Incremental runs: `{"entries": [...], "accounts": [...]}` public ids; `{}` = full |
| `rules` / `counts` | jsonb | no | Rules evaluated; `{created, reopened, updated, resolved, seen}` |
| `job_run_id` | bigint → `jobs_jobrun` | yes | The background job that ran it |

### `assurance_exceptionfinding` — Assurance finding {#assurance-exceptionfinding}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `rule_code` / `severity` | varchar | no | The rule and its severity when last seen |
| `subject_type` / `subject_id` / `subject_label` | varchar | no | What the finding is about (`ledger.JournalEntry` + public id, `ledger.Account`, `purchases.Bill`, `accounts.User`, `tenancy.Organisation`…) |
| `fingerprint` | varchar(64) | no | sha256(rule, subject type, subject id); **one open or acknowledged finding per fingerprint** (`assurance_finding_one_active`) |
| `amount` / `details` | numeric(18,2) / jsonb | yes / no | The figures the explanation uses |
| `status` | varchar(16) | no | `open`, `acknowledged`, `resolved`, `false_positive` (a false positive has a reason: `assurance_finding_false_positive_reason`) |
| `first_seen` / `last_seen` / `resolved_at` | timestamptz | no / no / yes | |
| `ack_by_id` / `ack_at` / `reason` | bigint → `accounts_user` / timestamptz / text | yes | Who acknowledged or marked it a false positive, when and why |
| `last_run_id` | bigint → `assurance_exceptionrun` | yes | |
| `fix_entry_id` | bigint → `ledger_journalentry` | yes | The draft journal proposed as the fix (K-09-T16) |

## Sales (`sales`) {#sales}

### `sales_invoice` — Invoice {#sales-invoice}

A sales invoice (D-03a-T01) on `DocumentBase` (D-01: contact, dates, terms, currency, tax mode,
ship-to, discount, totals, version). `OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| *(document base columns)* | — | — | As `DocumentBase` (D-01) with its checks prefixed `sales_invoice_` |
| `number` | varchar(40) | no | Empty on a draft; allocated at approval (D-03a-T02); unique per organisation when set (`sales_invoice_number_unique`) |
| `status` | varchar(20) | no | `draft`, `awaiting_approval`, `approved`, `sent`, `partially_paid`, `paid`, `void` (`sales_invoice_status_valid`); a posted status needs a number and a journal (`sales_invoice_posted_numbered`) |
| `notes` | text | no | Notes and terms printed on the invoice |
| `amount_paid` | numeric(18,2) | no | ≥ 0; `amount_due` = total − paid |
| `is_opening` | boolean | no | An invoice open at the conversion date (C-05-T03): numbered, open, **no journal of its own** (`sales_invoice_opening_unposted`; `sales_invoice_posted_numbered` accepts it without a journal) |
| `journal_entry_id` / `void_entry_id` | bigint → `ledger_journalentry` | yes | The approval's posting and the void's reversal |
| `approved_by_id`, `approved_at`, `sent_at`, `viewed_at`, `voided_at` | — | yes | Lifecycle facts |
| `current_revision_id` | bigint → `sales_invoicerevision` | yes | Filled by D-03b |

### `sales_invoiceline` — Invoice line {#sales-invoiceline}

`DocumentLineBase` (D-01) with `document_id` → `sales_invoice` (`CASCADE`), plus `billable_key`
(uuid, nullable, J-03-T02): set on a line carrying billed time or expenses — the
`timesheets_billablelink.line_key` of its links. Lines are replaced on every save; the key travels
with the line (API, revision snapshots) so its links follow it (J-03-T06).

### `sales_invoicerevision` — Invoice revision {#sales-invoicerevision}

A posted invoice's revision (D-03b): `invoice_id`, `revision` (unique per invoice), `snapshot`.

### `sales_invoiceemail` — Invoice email {#sales-invoiceemail}

One send of an invoice by email (D-03a-T12): `invoice_id` (`CASCADE`), `recipients` (list of
addresses), `subject`, `message`, `language`, `file_key` / `file_name` (the attached PDF in object
storage), `email_messages` (public ids of the `notifications_emailmessage` rows, one per
recipient), `sent_by_id`, `viewed_at` (first open of the email's "View invoice" link).

## Purchases (`purchases`) {#purchases}

Design: `numo9.purchases.models` (E-01). Purchase orders are **non-posting**: commitments only.

### `purchases_purchaseorder` — Purchase order {#purchases-purchaseorder}

`DocumentBase` (D-01) on the purchase side, plus:

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `number` | varchar(40) | no | `PO-0001`, taken at approval; unique per organisation when set (`purchases_po_number_unique`); required for approved, partially received, received, billed and closed POs (`purchases_po_approved_numbered`) |
| `status` | varchar(20) | no | `draft`, `awaiting_approval`, `approved`, `partially_received`, `received`, `billed`, `closed`, `cancelled` (`purchases_po_status_valid`) |
| `notes` | text | no | Printed on the PO |
| `delivery_attention`, `delivery_address`, `delivery_date`, `delivery_instructions` | — | yes (date) | Delivery block |
| `submitted_by_id`, `submitted_at`, `approved_by_id`, `approved_at` | — | yes | Approval trail (E-01-T02) |
| `approved_total` | numeric(18,2) | yes | The total when last approved: above it → back to Awaiting approval (E-01-T03) |
| `sent_at`, `closed_at`, `cancelled_at` | timestamptz | yes | When emailed, closed, cancelled |

### `purchases_purchaseorderline` — Purchase order line {#purchases-purchaseorderline}

`DocumentLineBase` (D-01) with `document_id` → `purchases_purchaseorder` (`CASCADE`), plus
`quantity_received` and `quantity_billed` (numeric(18,4), ≥ 0, `purchases_poline_quantities_positive`).
Outstanding = ordered − received (never below zero).

### `purchases_goodsreceipt` — Goods receipt {#purchases-goodsreceipt}

A delivery received against a PO (E-01-T04). Business record: `OrgOwnedModel` and `AuditedModel`.
`purchase_order_id` (`PROTECT`), `date`, `received_by_id`, `notes`; `reversed_at`,
`reversed_by_id`, `reversal_reason` when reversed (E-01-T06) — a reversed receipt's quantities no
longer count.

### `purchases_goodsreceiptline` — Goods receipt line {#purchases-goodsreceiptline}

`receipt_id` (`CASCADE`), `po_line_id` → `purchases_purchaseorderline` (`PROTECT`), `quantity`
(numeric(18,4), > 0, `purchases_grnline_quantity_positive`).

## Reports (`reports`) {#reports}

Design: [Report engine](../architecture/reports.md).

### `reports_reportlayout` — Report layout {#reports-reportlayout}

A saved arrangement of one report for one organisation (K-01-T08). Business record:
`OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `report_id` | varchar(60) | no | The report's id in the registry (`trial_balance`) |
| `name` | varchar(120) | no | The layout's name; `(organisation, report_id, name, version)` unique among live rows |
| `practice_id` | bigint → `tenancy_practice` | yes | The practice whose staff made it for this client; empty for the organisation's own |
| `status` | varchar(10) | no | `draft`, `published`, `custom` (`reports_layout_status_valid`) |
| `version` | integer | no | 1, 2…: a change to a published layout is a new draft version |
| `params` | jsonb | no | The report parameters the layout runs with |
| `config` | jsonb | no | `rows` (key, label, hidden) in order and `text_blocks` (after, text) |
| `notes` | text | no | Footnotes printed under the report |
| `snapshot` | jsonb | yes | The published result (header, columns, rows, totals, notes); required when published (`reports_layout_published_snapshot`); never changed afterwards |
| `published_at`, `published_by_id` | — | yes | When and who published |

### `reports_reportnote` — Report cell note {#reports-reportnote}

A note on one cell of a report (K-01-T09). Business record: `OrgOwnedModel` and `AuditedModel`.
`report_id`, `layout_id` (→ `reports_reportlayout`, `CASCADE`; empty = the report's own note),
`row_key` (`account:5400`), `column_key` (empty = the whole row), `text`. One live note per cell
(`reports_note_cell_unique`, `reports_note_layout_cell_unique`).

## Currencies (`currencies`) {#currencies}

Design: [Currencies and exchange rates](../architecture/currencies.md) (R-01).

### `currencies_currency` — Currency {#currencies-currency}

The ISO 4217 list (R-01-T01). Platform data (the same for every organisation), seeded from
`numo9/currencies/data/iso4217.json`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code` | varchar(3) | no | Unique; three capital letters (`currencies_currency_code_iso`) |
| `name`, `name_fr` | varchar(80) | no | English and French names |
| `minor_units` | smallint | no | Decimals (2 for CAD, 0 for JPY, 3 for KWD); at most 4 |
| `is_active` | boolean | no | A retired code is made inactive, never deleted |

### `currencies_feedrate` — Published exchange rate {#currencies-feedrate}

A published daily rate (R-01-T02). Platform data: stored once for every organisation.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `provider` | varchar(16) | no | `boc` (Bank of Canada Valet) |
| `date` | date | no | The publication day |
| `currency` | varchar(3) | no | ISO code; `(provider, date, currency)` unique (`currencies_feedrate_one_per_day`) |
| `rate` | numeric(20, 10) | no | One unit of `currency` in CAD; above zero |
| `fetched_at` | timestamptz | no | Last time the row was written |

### `currencies_orgcurrency` — Organisation currency {#currencies-orgcurrency}

A foreign currency the organisation turned on (R-01-T01). Business record: `OrgOwnedModel`,
`AuditedModel`, row-level security. `currency` (ISO code; never the base currency), `is_enabled`
(turned off keeps the row and its rates). One live row per organisation and currency
(`currencies_orgcurrency_one_per_org`).

### `currencies_exchangerate` — Exchange rate {#currencies-exchangerate}

The organisation's own rate for a day (R-01-T01, T05). Business record: `OrgOwnedModel`,
`AuditedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `date` | date | no | The day documents use it for |
| `from_currency`, `to_currency` | varchar(3) | no | 1 `from` = `rate` `to`; different (`currencies_exchangerate_two_currencies`) |
| `rate` | numeric(20, 10) | no | Above zero (`currencies_exchangerate_rate_positive`) |
| `source` | varchar(8) | no | `manual` (an override) or `import` |
| `reason` | varchar(500) | no | Why; required for `manual` (`currencies_exchangerate_manual_has_reason`) |

`(organisation, date, from_currency, to_currency, source)` is unique among live rows
(`currencies_exchangerate_one_per_day`).

### `currencies_fxrevaluation` — Exchange revaluation {#currencies-fxrevaluation}

An unrealised exchange revaluation (R-02-T07). `OrgOwnedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `date` | date | no | The period end revalued |
| `reverse_on` | date | no | Day 1 of the next month: the journal's automatic reversal; after `date` (`currencies_fxrevaluation_reverses_after`) |
| `rows` | jsonb | no | What the preview showed and the journal posted: per account, contact and currency the foreign balance, CAD carried, rate, CAD revalued, adjustment |
| `total` | numeric(18,2) | no | Net unrealised gain (+) or loss (−) |
| `journal_entry_id` | bigint → `ledger_journalentry` | no | The Adjusting journal; one-to-one, `PROTECT` |

### Foreign-currency columns elsewhere (R-02)

- Every document on `DocumentBase` (invoices, credit notes, quotes, bills, supplier credits,
  purchase orders): `exchange_rate` numeric(20,10), default 1, > 0 (`<prefix>_exchange_rate_positive`)
  — 1 document currency unit in the base currency, stored at approval.
- `sales_customerpayment`: `exchange_rate`; `bank_amount` (a cross-currency payment: what the
  base-currency bank account received). `sales_customercredit`: `exchange_rate` (the rate its CAD
  sits on AR at). `sales_paymentallocation` and `sales_creditapplication`: `base_amount` (CAD
  relieved on the invoice), `realised_fx` (gain + / loss −), `fx_entry_id` (the journal that
  posted it).
- `purchases_billpayment`: `exchange_rate`, `base_amount`, `realised_fx`, `bank_amount`.
- `orgsettings_organisationsettings.documents_show_currency_code` — print every amount with its
  currency code (R-02-T09).

## Projects (`projects`) {#projects}

User guide: [Projects and project profitability](../user-guide/projects.md) (J-01). Both tables
are organisation-owned with row-level security; rows are soft-deleted (a project used on a line is
archived instead).

### `projects_project` — Project {#projects-project}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code` | varchar(20) | no | A letter or digit, then letters, digits, `.`, `_`, `-` (`projects_project_code_format`); unique in the organisation with case ignored among live rows (`projects_project_code_unique`) |
| `name` | varchar(200) | no | |
| `description` | text | no | |
| `contact_id` | bigint → `contacts_contact` | yes | The customer (Customer role); empty for an internal project |
| `status` | varchar(10) | no | `active`, `on_hold`, `completed`, `archived` (`projects_project_status_valid`) |
| `start_date`, `end_date` | date | yes | End not before start (`projects_project_dates_ordered`) |
| `budget_revenue`, `budget_cost` | numeric(18, 2) | no | Never negative (`projects_project_budget_not_negative`) |
| `target_margin_pct` | numeric(5, 2) | yes | −100 to 100 (`projects_project_target_margin_range`) |
| `hourly_rate` | numeric(18, 4) | yes | The project's billing rate for time (J-02-T03); not negative (`projects_project_rate_not_negative`) |

### `projects_projecttask` — Project task {#projects-projecttask}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `project_id` | bigint → `projects_project` | no | |
| `name` | varchar(200) | no | Unique in its project with case ignored among live rows (`projects_task_name_unique`) |
| `estimate_hours` | numeric(9, 2) | yes | Not negative |
| `rate` | numeric(18, 4) | yes | Hourly rate; not negative |
| `position` | integer | no | Order in the project |

The project dimension (J-01-T03): `project_id` (nullable, → `projects_project`) on
`ledger_journalline` (partial index `ledger_line_project_idx` on `(organisation, project, date)`
where a project is set), on every sales and purchase document line table and on
`purchases_expenseclaimline`. `ledger_account.require_project` (boolean, default false) refuses
a posted line without a project on the account (J-01-T04).

Billable expenses (J-03-T03): `purchases_billline` and `purchases_expenseclaimline` have
`billable` (boolean, default false) and `billable_customer_id` (nullable, → `contacts_contact`) —
the customer the expense is billed on to; a billable line has its customer and its project
(`purchases_billline_billable_customer_project`, `purchases_expenseline_billable_customer_project`).

Interest included (FN-04-T09): `purchases_billline.interest_included` (boolean, default false) — the
line is late interest the supplier billed; FN-04 never accrues that supplier's interest again up to
the bill's date, and the line earns no interest itself.

## Budgets (`budgets`) {#budgets}

User guide: [Budgets and budget vs actual](../user-guide/budgets.md) (K-04). Both tables are
organisation-owned with row-level security; budgets are soft-deleted, budget lines are replaced
when the grid is saved (a zero month is no line).

### `budgets_budget` — Budget {#budgets-budget}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(200) | no | Unique in the organisation with case ignored among live rows (`budgets_budget_name_unique`) |
| `fiscal_year` | smallint | no | The calendar year the fiscal year ends in; 1900–2999 (`budgets_budget_fiscal_year_range`) |
| `version` | varchar(10) | no | `original`, `revised` (`budgets_budget_version_valid`) |
| `book` | varchar(10) | no | `accounting` (default), `tax` — the book actuals are read from (`budgets_budget_book_valid`) |
| `status` | varchar(10) | no | `draft`, `approved`, `archived` (`budgets_budget_status_valid`); one approved budget per organisation, fiscal year, book and version among live rows (`budgets_budget_one_approved`) |
| `start_date`, `end_date` | date | no | The fiscal year's dates when the budget was made; end after start (`budgets_budget_dates_order`) |
| `notes` | text | no | |

### `budgets_budgetline` — Budget line {#budgets-budgetline}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `budget_id` | bigint → `budgets_budget` | no | |
| `account_id` | bigint → `ledger_account` | no | A revenue or expense account |
| `project_id` | bigint → `projects_project` | yes | The tracking dimension; empty = the whole account |
| `period` | date | no | First day of a month of the budget's year (`budgets_line_period_month_start`) |
| `amount` | numeric(18, 2) | no | Natural sign (revenue and expenses positive) |

Unique (budget, account, project, period) with an empty project counting as one value
(`budgets_line_unique_cell`, `NULLS NOT DISTINCT`); index `budgets_line_acct_idx` on
`(organisation, account, period)`.

## Proposed adjustments (`adjustments`) {#adjustments}

User guide: [The adjusted trial balance](../user-guide/adjusted-trial-balance.md) (K-10). Both
tables are organisation-owned with row-level security; adjustment changes are audited. Lines are
replaced when a draft is saved.

### `adjustments_proposedadjustment` — Proposed adjustment {#adjustments-proposedadjustment}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `number` | integer | no | AJE-n; unique per organisation (`adjustments_number_unique_per_org`), never reused |
| `date` | date | no | The date of its journal |
| `description` | varchar(500) | no | Its journal's narration ("AJE-n · description") |
| `book` | varchar(16) | no | `both` (default), `accounting`, `tax` (`adjustments_book_valid`) |
| `journal_type` | varchar(20) | no | `adjusting` (default), `reclass`, `tax_adjustment` (`adjustments_journal_type_valid`) |
| `status` | varchar(10) | no | `draft`, `posted`, `discarded` (`adjustments_status_valid`) |
| `journal_id` | bigint → `ledger_journalentry` | yes | The manual journal it became (sent for approval or posted); required when posted (`adjustments_posted_has_journal`) |
| `posted_at`, `discarded_at` | timestamptz | yes | |

### `adjustments_proposedadjustmentline` — Proposed adjustment line {#adjustments-proposedadjustmentline}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `adjustment_id` | bigint → `adjustments_proposedadjustment` | no | |
| `line_no` | smallint | no | Unique per adjustment (`adjustments_line_no_unique`) |
| `account_id` | bigint → `ledger_account` | no | |
| `debit`, `credit` | numeric(18, 2) | no | ≥ 0 (`adjustments_line_amounts_not_negative`); balance is checked when posting, not when saving |
| `description` | varchar(500) | no | Line note |
| `tax_category_id` | bigint → `ledger_taxadjustmentcategory` | yes | Schedule 1 category of a tax adjustment's P&L line |

## Management packs (`packs`) {#packs}

User guide: [Management packs and engagement reports](../user-guide/management-packs.md) (K-06).
Pack definitions and runs are organisation-owned with row-level security; engagement templates are
platform rows (Numo9's wording and practice versions — no organisation data).

### `packs_packdefinition` — Pack definition {#packs-packdefinition}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(120) | no | Unique in the organisation with case ignored among live rows (`packs_definition_name_unique`) |
| `description` | varchar(500) | no | |
| `sections` | jsonb | no | Ordered `[{id, key, title, options}]`; `key` = a section type of the registry (`numo9.packs.sections`) |
| `options` | jsonb | no | `cover`, `contents`, `title`, `subtitle`, `branding` (`practice` / `none`) |
| `default_params` | jsonb | no | `period` (K-01 range preset), `book` |

### `packs_packrun` — Pack run {#packs-packrun}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `definition_id` | bigint → `packs_packdefinition` | no | |
| `status` | varchar(10) | no | `queued`, `running`, `succeeded`, `failed` (`packs_run_status_valid`) |
| `state` | varchar(10) | no | `draft`, `published` (`packs_run_state_valid`); published ⇒ succeeded with file and snapshot (`packs_run_published_complete`); a published row never changes |
| `params` | jsonb | no | `date_from`, `date_to`, `book` |
| `sections`, `options` | jsonb | no | The definition's, copied at run time |
| `content` | jsonb | yes | Every section's rendered content — the ledger snapshot the PDF is printed from |
| `snapshot_at`, `ledger_version` | timestamptz, varchar(200) | yes, no | When and at which ledger version the figures were read |
| `file_key`, `file_name`, `file_size`, `sha256`, `page_count` | | | The PDF in object storage |
| `error_code`, `error`, `duration_ms`, `job_run_id` | | | |
| `published_at`, `published_by_id` | | yes | |

### `packs_engagementtemplate` — Engagement template version {#packs-engagementtemplate}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `type` | varchar(12) | no | `ntr`, `compilation`, `review` |
| `scope`, `practice_id` | varchar(10), bigint → `tenancy_practice` | no, yes | `numo9` without practice or `practice` with one (`packs_template_one_owner`) |
| `language` | varchar(5) | no | `en-ca`, `fr-ca` |
| `version` | integer | no | Unique per owner, type, language (`packs_template_version_unique`, nulls not distinct) |
| `name`, `body` | varchar(200), text | no | Body with `{{ placeholder }}` names |
| `status` | varchar(10) | no | `draft`, `published`, `superseded`; one published per owner, type, language (`packs_template_one_published`); published versions immutable |
| `review_status` | varchar(24) | no | `pending_client_review`, `approved` or empty |
| `based_on_id` | bigint → self | yes | |

## Corporate tax (`corptax`) {#corptax}

G-08 ([architecture](../architecture/corporate-tax.md), [accountant guide](../user-guide/corporate-tax.md)).
`corptax_corporatetaxrate` is platform data; every other table is organisation-owned with
row-level security and audited (scope `corptax`).

### `corptax_corporatetaxrate` — Corporate tax rate {#corptax-corporatetaxrate}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `jurisdiction` | varchar(2) | no | `CA` (federal) or a province / territory code (`corptax_rate_jurisdiction_valid`) |
| `rate_type` | varchar(16) | no | `small_business`, `general`, `abatement` (`corptax_rate_type_valid`) |
| `rate` | numeric(7, 4) | no | Percent, 0–100 (`corptax_rate_range`); federal rows are net rates |
| `business_limit` | numeric(18, 2) | yes | Small-business rows only (`corptax_rate_limit_on_small_business`) |
| `effective_from`, `effective_to` | date | no / yes | In force from … to (open when empty); ordered (`corptax_rate_dates_ordered`); unique (jurisdiction, type, first day) (`corptax_rate_unique_start`); no overlap (service) |
| `source`, `note` | varchar | no | Where the figure comes from; what is uncertain |
| `client_confirmed` | boolean | no | False until the client confirms the seeded value |

### `corptax_taxprofile` — Corporate tax profile {#corptax-taxprofile}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `ccpc` | boolean | no | Canadian-controlled private corporation (SBD eligibility) |
| `business_limit_share`, `business_limit_reduction` | numeric(5, 2) | no | Percent 0–100 (`corptax_profile_share_range`, `corptax_profile_reduction_range`) |
| `associated_group_note` | varchar(500) | no | |
| `first_tax_year_start` | date | yes | First day of a short first tax year |
| `expense_account_id`, `payable_account_id` | bigint → `ledger_account` | yes | Provision accounts (empty = chart 7000 / 2150) |

One live profile per organisation (`corptax_profile_one_per_org`).

### `corptax_provinceallocation` — Province allocation {#corptax-provinceallocation}

`profile_id` → `corptax_taxprofile`, `province` (never `CA`, `corptax_allocation_province_valid`),
`percent` numeric(5, 2) > 0 and ≤ 100 (`corptax_allocation_percent_range`); one per province per
profile (`corptax_allocation_one_per_province`); a profile's allocations total 100 % (service).

### `corptax_taxcomputation` — Corporate tax computation {#corptax-taxcomputation}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `tax_year` | smallint | no | 1900–2999; one live row per organisation and year (`corptax_computation_one_per_year`) |
| `year_start`, `year_end` | date | no | Ordered (`corptax_computation_dates_ordered`) |
| `loss_to_apply` | numeric(18, 2) | yes | Empty = maximum; ≥ 0 (`corptax_computation_loss_not_negative`) |
| `last_number` | integer | no | Last version number |
| `confirmed_version_id` | bigint → `corptax_taxcomputationversion` | yes | |
| `stale_reason`, `marked_stale_at` | varchar / timestamptz | no / yes | Set when an input changed |
| `checked_ledger_version`, `checked_cca_version`, `checked_at` | varchar / integer / timestamptz | no / no / yes | Versions the latest figures were computed at |

### `corptax_taxcomputationversion` — Computation version {#corptax-taxcomputationversion}

`computation_id`, `number` (unique per computation), `status` `draft` / `confirmed`, `inputs`
(jsonb snapshot), `steps` (jsonb results of steps 1–8), totals (`net_income_for_tax`,
`taxable_income`, `federal_tax`, `provincial_tax`, `total_tax`, `paid`, `balance`,
`loss_created`), `ledger_version`, `cca_feed_version`, `computed_by_id`, `confirmed_at` /
`confirmed_by_id` (a confirmed row has `confirmed_at`, `corptax_version_confirmed_has_time`),
`provision_journal_id` → `ledger_journalentry`, `provision_amount`. A confirmed row can't be
updated or deleted (trigger `corptax_version_immutable`).

### `corptax_instalmentpayment` — Instalment paid {#corptax-instalmentpayment}

`tax_year`, `paid_on`, `amount` > 0 (`corptax_payment_positive`), `reference`, `source`
`manual` / `tax_payments` (`corptax_payment_source_valid`); soft-deleted.

### `corptax_rateproposal` — Rate proposal {#corptax-rateproposal}

`practice_id` (optional), the proposed `jurisdiction`, `rate_type`, `rate`, `business_limit`,
`effective_from` / `effective_to`, `note` (why), `status` `pending` / `accepted` / `rejected`,
`decided_at` / `decided_by_id`, `decision_note`, `rate_row_id` → `corptax_corporatetaxrate` (the
row an acceptance added).

## Sheets — working papers (`sheets`) {#sheets}

L-01 ([ADR-0013](../adr/0013-sheets-grid-and-formula-engine.md), [formula
language](../architecture/sheets-formula-language.md)). The tables are organisation-owned with
row-level security; workbooks and tabs are soft-deleted. Workbook changes are audited (scope
`sheets`).

### `sheets_workbook` — Workbook {#sheets-workbook}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(200) | no | Unique in the organisation with case ignored among live rows (`sheets_workbook_name_unique`) |
| `period_start`, `period_end` | date | yes | The period the working paper documents; end not before start (`sheets_workbook_period_order`); index `sheets_wb_period_idx` on `(organisation, period_end)` |
| `tags` | varchar(40)[] | no | Up to 10 labels, de-duplicated with case ignored |
| `template_origin`, `template_ref` | varchar(200), uuid | no, yes | The template (name, version id) it was made from; empty = a blank sheet (filled by L-03) |
| `version` | integer | no | Structure version: +1 when a tab is added, renamed, moved or deleted |
| `updated_by_id` | bigint → user | yes | Who saved last |
| `prepared_by_id`, `prepared_at`, `reviewed_by_id`, `reviewed_at` | bigint → user, timestamptz | yes | Sign-off (L-03-T05): reviewed only after prepared (`sheets_workbook_reviewed_after_prepared`), reviewer ≠ preparer (`sheets_workbook_reviewer_not_preparer`); cleared by any later change |

### `sheets_worksheet` — Worksheet (tab) {#sheets-worksheet}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `workbook_id` | bigint → `sheets_workbook` | no | |
| `name` | varchar(31) | no | Excel's rules (no `: \ / ? * [ ]`, no leading / trailing `'`); unique in the workbook with case ignored among live tabs (`sheets_worksheet_name_unique`) |
| `position` | smallint | no | Tab order |
| `frozen_rows`, `frozen_cols` | smallint | no | Freeze panes, inside 10,000 × 200 (`sheets_worksheet_frozen_range`) |
| `col_widths` | jsonb | no | `{"A": 180}` — pixels, 24 to 1,000 |
| `merges` | jsonb | no | Merged ranges `["A1:C1"]` kept from an XLSX import and written back on export (L-04) |

### `sheets_celldata` — Cells of a worksheet {#sheets-celldata}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worksheet_id` | bigint → `sheets_worksheet` | no | One-to-one |
| `cells` | jsonb | no | Sparse object keyed by address (`"B3"`): literal scalars or `{f, v, z, c}` (formula, value, format, comment) — [spec §1](../architecture/sheets-formula-language.md#1-cells-and-their-stored-form); at most 50,000 filled cells; a 200 × 50 sheet is stored in about 100 KB |
| `version` | integer | no | +1 on every saved patch (optimistic concurrency) |
| `updated_by_id` | bigint → user | yes | Who saved last |

### `sheets_cellchange` — Cell change (patch log) {#sheets-cellchange}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worksheet_id` | bigint → `sheets_worksheet` | no | |
| `version` | integer | no | The cell data version the patch produced; unique per worksheet (`sheets_cellchange_version_unique`) |
| `cells` | varchar(10)[] | no | Addresses the patch changed — a patch based on version *n* conflicts only on cells changed after *n* |
| `created_by_id` | bigint → user | yes | Who saved the patch |

### `sheets_sheetversion` — Sheet version (snapshot) {#sheets-sheetversion}

L-03-T04. Organisation-owned with row-level security; a row never changes.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `workbook_id` | bigint → `sheets_workbook` | no | |
| `number` | integer | no | 1, 2, 3… per workbook (`sheets_sheetversion_number_unique`) |
| `reason` | varchar(12) | no | `save_point`, `prepared`, `reviewed`, `created` |
| `note` | varchar(200) | no | The save point's reason (required for a save point) |
| `snapshot` | jsonb | no | `{"tabs": [{"name", "position", "frozen_rows", "frozen_cols", "col_widths", "cells"}]}` as stored at that moment; restoring makes a new workbook |
| `created_by_id`, `created_at` | bigint → user, timestamptz | yes, no | Author and time shown in the timeline |

### `sheets_sheettemplate` — Sheet template {#sheets-sheettemplate}

L-03. A **platform** table (no row-level security: built-in and practice templates belong to no
organisation); read and written only through `numo9.sheets.templates`, limited to the request's
organisation and the practices serving it.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `scope` | varchar(12) | no | `builtin` (key set, no owner), `practice` (`practice_id` set) or `organisation` (`organisation_id` set) — exactly one owner (`sheets_template_one_owner`) |
| `organisation_id`, `practice_id` | bigint | yes | The owner |
| `key` | slug(60) | no | Built-in templates' stable key, unique among them (`sheets_template_builtin_key_unique`) |
| `name`, `description` | varchar(200), varchar(500) | no | Shown in the gallery |
| `category` | varchar(24) | no | lead_schedule, bank_rec, ar_rec, ap_rec, cca_continuity, loan_continuity, book_reconciliation, other |
| `archived_at` | timestamptz | yes | Archived templates leave the gallery |

### `sheets_templateversion` — Sheet template version {#sheets-templateversion}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `template_id` | bigint → `sheets_sheettemplate` | no | |
| `number` | integer | no | 1, 2, 3… per template (`sheets_templateversion_number_unique`) |
| `status` | varchar(12) | no | `draft` or `published`; a published row is **immutable** — model guard and the trigger `sheets_templateversion_published_immutable` (UPDATE / DELETE refused) |
| `content` | jsonb | no | `{"tabs": [{"name", "cells", "frozen_rows", "frozen_cols", "col_widths"}]}` with `{{parameter}}` placeholders (1–20 tabs, cells in the stored form) |
| `notes` | varchar(500) | no | What changed |
| `published_at`, `published_by_id` | timestamptz, bigint → user | yes | Set when published (`sheets_templateversion_published_dated`) |

## People — HR (`people`) {#people}

M-01 (Phase 3). Organisation-owned tables with **forced row-level security**; workers are
soft-deleted only (CRA six-year retention). Worker changes are audited (scope `people`) with the
encrypted columns as `{"masked": true}` and SIN / bank shapes scrubbed from text values. Privacy
rules: [Employee data and privacy](../security/employee-data-privacy.md).

### `people_worker` — Worker (employee or contractor) {#people-worker}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `type` | varchar(12) | no | `employee` (default) or `contractor` (`people_worker_type_valid`) |
| `external_id` | varchar(100) | no | Stable id from the previous payroll system; unique per organisation with case ignored among live, non-empty rows (`people_worker_external_id_unique`); first import match key |
| `employee_number` | varchar(20) | no | Next `E-0001`-style number when empty; unique per organisation with case ignored among live rows (`people_worker_number_unique`); second import match key; exact search key |
| `legal_first_name`, `legal_last_name` | varchar(100) | no | As on the SIN record (slips, ROE); required, trimmed |
| `preferred_name` | varchar(100) | no | Shown instead of the legal first name when set |
| `date_of_birth` | date | yes | |
| `language` | varchar(5) | no | `en-ca` / `fr-ca`: stubs, slips and letters in this language |
| `email`, `phone` | varchar | no | Phone stored as E.164 (`+14165550142`) |
| `address_line1`, `address_line2`, `city`, `province`, `postal_code` | varchar | no | Home address; Canada Post postal code (`M5H 3T4`), first letter matching the province |
| `province_of_employment` | varchar(2) | no | Province in force **today** (kept in step by `numo9.people.provinces`); history in `people_workerprovincehistory`; `QC` → QPP / QPIP |
| `hire_date` | date | no | Start of the current employment period |
| `termination_date` | date | yes | Not before `hire_date` (`people_worker_termination_after_hire`); set by the Terminate action |
| `status` | varchar(12) | no | `draft`, `active`, `on_leave`, `terminated` (`people_worker_status_valid`); changed only through `numo9.people.lifecycle`; index `people_worker_org_status` |
| `pay_method` | varchar(16) | no | `direct_deposit` or `cheque` (default) |
| `contact_id` | bigint → `contacts_contact` | yes | Linked contact for T4A slips and reimbursements; `PROTECT` |
| `sin` | text (encrypted) | no | **SIN, AES-256-GCM envelope-encrypted** (`n9e1:<key id>:…`, S-03 `EncryptedField`, column name as associated data); 9 digits, CRA check digit, unique among the organisation's active workers (checked in code: an encrypted column has no index); read only through `numo9.people.pii` |
| `sin_last3` | varchar(3) | no | Last three digits in clear for the mask `*** *** 286` (no decryption in lists); not in the audit history |
| `sin_expiry` | date | yes | Required for a temporary SIN (first digit 9), refused otherwise |
| `bank_institution`, `bank_transit`, `bank_account` | text (encrypted) | no | Direct-deposit details, encrypted like `sin`; all three or none (3, 5, 7–12 digits); masked `•••• 4521` |

### `people_workerprovincehistory` — Province of employment over time {#people-workerprovincehistory}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `province` | varchar(2) | no | Province or territory code |
| `effective_from`, `effective_to` | date | no, yes | Both days included; empty end = in force (`people_province_window`); **no two rows of a worker overlap** — GiST exclusion `people_province_no_overlap` (btree_gist); the first row starts on the hire date; a move closes the open row the day before |

### `people_employmentperiod` — Employment period {#people-employmentperiod}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `start_date`, `end_date` | date | no, yes | Hire to termination; empty end = current (`people_period_window`); at most one open period per worker (`people_period_one_open`); no overlaps (GiST exclusion `people_period_no_overlap`); a rehire opens a new period and keeps the old ones |
| `termination_reason` | varchar(200) | no | Free text, stored scrubbed of SIN / bank shapes |

### `people_department` — Department {#people-department}

M-02. A tree per organisation; archived = soft-deleted. Design:
[People structure](../architecture/people-structure.md).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code` | varchar(20) | no | Letters, digits, `_ . -`; unique per organisation with case ignored among live rows (`people_department_code_unique`) |
| `name` | varchar(120) | no | Required |
| `parent_id` | bigint → `people_department` | yes | Parent department (empty = top level); never itself (`people_department_not_own_parent`) nor one of its sub-departments (checked in `numo9.people.structure`); `PROTECT` |
| `tracking_option` | varchar(64) | no | The cost centre: payroll journal lines carry tracking `{"department": <this>}`; the code when empty; can't change once journal lines carry it |

### `people_position` — Position {#people-position}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `title` | varchar(120) | no | Unique in its department with case ignored among live rows (`people_position_title_unique`) |
| `department_id` | bigint → `people_department` | no | A live department; `PROTECT` |
| `fte` | decimal(6,2) | no | Budgeted full-time equivalents; above 0 (`people_position_fte_positive`); default 1.00 |
| `pay_grade_min`, `pay_grade_max` | decimal(12,2) | yes | Annual pay grade range; not negative (`people_position_grade_not_negative`), maximum not below minimum (`people_position_grade_order`) |

### `people_workerassignment` — Assignment (position and manager over time) {#people-workerassignment}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `position_id` | bigint → `people_position` | no | A live position; `PROTECT` |
| `manager_id` | bigint → `people_worker` | yes | The worker they report to; never themselves (`people_assignment_not_own_manager`); no loops in the primary reporting chain on any day (checked in `numo9.people.assignments.check_manager`); index `people_assignment_manager` |
| `is_primary` | boolean | no | The primary line drives the org chart, the payroll department and approvals; **at most one live primary per worker on any day** — GiST exclusion `people_assignment_one_primary`; secondary (matrix) lines may overlap |
| `effective_from`, `effective_to` | date | no, yes | Both days included; empty end = current (`people_assignment_window`); a new primary line closes the current one the day before |

### Onboarding, offboarding and direct deposit (M-04) {#people-onboarding}

User guide: [Onboarding and offboarding](../user-guide/onboarding-and-offboarding.md). All tables
are organisation-owned with forced row-level security and soft delete, audited (notes and reasons
scrubbed of SIN / bank shapes; bank numbers recorded as `{"masked": true}`).

#### `people_checklisttemplate` — Checklist template {#people-checklisttemplate}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `kind` | varchar(12) | no | `onboarding` (anchored on the hire date), `offboarding` (the last day) |
| `code` | varchar(40) | no | `standard_onboarding` / `standard_offboarding` on the seeded copies (never recreated once present) |
| `name`, `description` | varchar(120), varchar(500) | no | Name unique per organisation among live templates, case ignored (`people_checklist_template_name`) |
| `is_default` | boolean | no | Used on hire / termination; at most one live default per kind (`people_checklist_template_one_default`) |
| `active` | boolean | no | |

#### `people_checklisttask` — Checklist task {#people-checklisttask}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `template_id` | bigint → `people_checklisttemplate` | no | `PROTECT` |
| `code` | varchar(40) | no | Unique per template among live tasks (`people_checklist_task_code`) |
| `position`, `title`, `description` | smallint, varchar(200), text | no | |
| `owner_role` | varchar(10) | no | `hr`, `payroll`, `manager`, `employee`, `it` (`people_checklist_task_owner_valid`) |
| `due_offset_days` | smallint | no | Calendar days from the anchor date, −90 … 365 (`people_checklist_task_offset`) |
| `required` | boolean | no | Required tasks gate completion |

#### `people_workerchecklist` — Worker checklist {#people-workerchecklist}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id`, `template_id` | bigint → `people_worker`, `people_checklisttemplate` | no, yes | `PROTECT` |
| `kind`, `name` | varchar(12), varchar(120) | no | Copied from the template |
| `anchor_date` | date | no | Hire date or last day; one live checklist per worker, kind and anchor date (`people_worker_checklist_once`) |
| `status`, `completed_at` | varchar(10), timestamptz | no, yes | `open` / `complete` (every required item done) |

#### `people_workerchecklistitem` — Checklist item {#people-workerchecklistitem}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `checklist_id` | bigint → `people_workerchecklist` | no | `PROTECT` |
| `task_id` | bigint → `people_checklisttask` | yes | `SET_NULL`; the item keeps its own copy of the task |
| `code`, `position`, `title`, `description`, `owner_role`, `required` | — | no | Copied from the task |
| `due_date` | date | no | Anchor date + offset; index `people_checklist_item_todo` (owner, status, due) |
| `status` | varchar(10) | no | `open`, `done`, `skipped`; a required item is never skipped (`people_checklist_item_required_not_skipped`) |
| `note`, `completed_by_id`, `completed_at` | varchar(1000), bigint → user, timestamptz | no, yes, yes | Skip needs a note |

#### `people_directdepositsubmission` — Direct-deposit submission {#people-directdepositsubmission}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT`; one pending submission per worker (`people_direct_deposit_one_pending`) |
| `bank_institution`, `bank_transit`, `bank_account` | text (`EncryptedField`) | no | Ciphertext only; read / written through `numo9.people.pii` |
| `account_last4` | varchar(4) | no | Mask `•••• 4521`; excluded from the history |
| `source` | varchar(14) | no | `self_service`, `hr` |
| `status` | varchar(10) | no | `pending`, `verified`, `rejected` (reason required — `people_direct_deposit_rejection_reason`), `superseded` |
| `submitted_by_id`, `reviewed_by_id`, `reviewed_at`, `rejection_reason` | — | yes / no | The reviewer is never the submitter |

The void cheque or bank letter is an A-06 attachment (`files_attachment`) with record type
`people.DirectDepositSubmission`.

#### `people_td1claim` — TD1 claim {#people-td1claim}

One TD1 form of a worker for one jurisdiction and tax year (M-04-T04): the federal TD1, or the
provincial / territorial one (TD1ON …, TP-1015.3 in Quebec).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `jurisdiction` | varchar(3) | no | `FED` or a province / territory (`people_td1_jurisdiction_valid`); a provincial form only for a province of employment that year |
| `tax_year`, `effective_from` | smallint, date | no | 2000–2100 (`people_td1_tax_year_range`); first pay date it applies to, in the tax year (default 1 January). One live form per worker, jurisdiction, year and start date (`people_td1_unique`) |
| `total_claim_amount` | numeric(12,2) | no | ≥ 0 (`people_td1_total_positive`); 0 with more than one employer or as a non-resident |
| `lines` | jsonb | no | The form's lines `{code: amount}`; when given they add up to the total |
| `claim_code`, `claim_code_edition_id` | varchar(2), bigint → `payroll_payrolledition` | no, yes | `0` … `10`, `E` (exempt), `X` (the amount itself) or blank — worked out from the edition's claim-code table for `effective_from` (`people_td1_claim_code_valid`) |
| `additional_tax` | numeric(12,2) | no | Extra tax per pay, ≥ 0 |
| `multiple_employers`, `non_resident`, `exempt`, `prescribed_zone` | boolean | no | TD1 flags (claim 0; income below the total claim; TD1-IN) |
| `source`, `signed_on` | varchar(14), date | no, yes | `self_service`, `hr` |

The signed form is an A-06 attachment with record type `people.TD1Claim`.

### Employee self-service (M-06) {#people-self-service}

User guide: [Employee self-service](../user-guide/employee-self-service.md). Organisation-owned,
forced row-level security, soft delete, audited. Every `/api/v1/o/<org>/me/` endpoint reads rows
through the link below (`numo9.people.self_service.SelfServiceScope`).

#### `people_workeruser` — Self-service link {#people-workeruser}

The one link between a worker and the Numo9 user who signs in as them (M-06-T02); leave routing,
the timesheet import, policy notifications and the direct-deposit self-submission read it
(`numo9.people.worker_users.user_of`) — nothing matches by email.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT`; one live row per worker (`people_workeruser_one_per_worker`) |
| `user_id` | bigint → `accounts_user` | yes | Empty while only invited; one live link per user in an organisation (`people_workeruser_one_per_user`) |
| `email` | varchar(254) | no | The invited address; a row has a user or an email (`people_workeruser_user_or_email`) |
| `invitation_id` | bigint → `tenancy_invitation` | yes | The A-02 invitation (Employee role) whose acceptance sets `user_id` |
| `linked_at` | timestamptz | yes | When the user was linked |
| `tour_completed_at` | timestamptz | yes | First-login tour finished or skipped (M-06-T11); excluded from the history |

Backfill (migration `people 0018`): a live worker whose email is the sign-in email of exactly one
active member — and the only live worker with that email — was linked to that member.

#### `people_selfservicesettings` — Self-service settings {#people-selfservicesettings}

One live row per organisation (`people_selfservicesettings_one_per_org`), created with the
defaults on first read.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `terminated_access_days` | smallint | no | Days after the last day a terminated employee still reads pay stubs and slips (default 90) |
| `approve_bank_changes`, `approve_td1_changes` | boolean | no | Self-service direct-deposit / TD1 changes wait for HR (default true) or apply at once (M-06-T05) |

#### `people_profilechangerequest` — Profile change request {#people-profilechangerequest}

A direct-deposit or TD1 change an employee asked for in self-service (M-06-T05). Address,
telephone and emergency contact never wait: they are saved on `people_worker` at once (columns
`emergency_contact_name`, `emergency_contact_relationship`, `emergency_contact_phone`, E.164) and
audited old → new.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT`; one pending request per worker and kind (`people_profilechange_one_pending`) |
| `kind` | varchar(8) | no | `bank`, `td1` (`people_profilechange_kind_valid`) |
| `status` | varchar(10) | no | `pending`, `applied`, `rejected` — a rejection needs a reason (`people_profilechange_rejection_reason`) |
| `payload` | jsonb | no | TD1: jurisdiction, tax year, total claim amount, additional tax, flags; bank: the masked account only |
| `direct_deposit_id` | bigint → `people_directdepositsubmission` | yes | The encrypted numbers and the void cheque (bank) |
| `td1_claim_id` | bigint → `people_td1claim` | yes | The form created when applied (TD1) |
| `effective_from` | date | no | First pay date not yet processed for the worker (day after the latest pay date of runs past draft, voided excluded) |
| `requested_by_id`, `reviewed_by_id`, `reviewed_at`, `rejection_reason` | — | no / yes | The decider is never the requester or the employee |

### Worker classification (N-11) {#people-classification}

User guide: [Worker classification](../user-guide/worker-classification.md). The factor-set tables
are **platform data** (the same for every organisation, tenancy allow-list); assessments and
answers are organisation-owned with forced row-level security and soft delete, audited (the
reason and notes are scrubbed of SIN / bank shapes).

#### `people_classificationfactorset` — Classification factor set {#people-classificationfactorset}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code`, `version` | varchar(40), smallint | no | `cra` v1 seeded (migration `people 0011`); unique together (`people_factor_set_version`); version ≥ 1 |
| `name` | varchar(200) | no | "CRA factors — employee or self-employed" |
| `status` | varchar(10) | no | `draft`, `published`, `retired`; a published set is frozen (its factors and questions can't change — `people.classification.set_frozen`) |
| `effective_from` | date | no | `current_set(code, day)` = highest published version in force |
| `lean_threshold` | numeric(4,3) | no | Share of the points one side needs for a leaning suggestion; 0.5 < t ≤ 1 (`people_factor_set_threshold`); 0.650 in v1 |
| `quebec_note`, `source`, `note` | text, varchar(300), varchar(500) | no | Civil Code note; RC4110; confidence note |
| `client_confirmed` | boolean | no | False until the client confirms the set (phase plan §1.5) |
| `published_at` | timestamptz | yes | Set by `publish()` |

#### `people_factor` — Classification factor {#people-factor}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `factor_set_id` | bigint → `people_classificationfactorset` | no | `CASCADE` (drafts only — published sets are frozen) |
| `code`, `position` | varchar(40), smallint | no | Unique per set (`people_factor_code`, `people_factor_position`); v1: intention, control, tools, financial_risk, profit, integration |
| `title`, `guidance`, `quebec_note` | varchar(120), text, text | no | Shown in the user's language (`classification_copy.localise`) |

#### `people_factorquestion` — Classification question {#people-factorquestion}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `factor_id` | bigint → `people_factor` | no | `CASCADE` |
| `code`, `position` | varchar(60), smallint | no | Unique per factor |
| `text`, `help` | varchar(300), text | no | The Yes / No / Not sure question and its help |
| `weight` | smallint | no | 1–5, multiplies the answer's weight (`people_question_weight`) |
| `yes_indicates`, `no_indicates` | varchar(10) | no | `employee`, `contractor`, `neither` (`people_question_indicates_valid`) |
| `yes_weight`, `no_weight` | smallint | no | 0–5 (`people_question_answer_weight`); above 0 when the answer points to a side |
| `yes_rationale`, `no_rationale` | varchar(300) | no | The "why" sentence of the suggestion; required when the answer points to a side |

#### `people_classificationassessment` — Classification assessment {#people-classificationassessment}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT`; at most one live draft per worker (`people_assessment_one_draft`) |
| `factor_set_id` | bigint → `people_classificationfactorset` | no | `PROTECT` — the version answered against |
| `status` | varchar(12) | no | `draft`, `determined`; a determined assessment is read-only (answers and evidence too) |
| `suggestion` | varchar(20) | no | `employee_leaning`, `contractor_leaning`, `inconclusive` or empty (engine, N-11-T04) |
| `employee_points`, `contractor_points` | integer | no | Points of the counted answers |
| `rationale` | jsonb | no | The "why" list: `kind` (answer / not_sure / missing), factor, question, answer, indicates, points, reason |
| `suggested_at` | timestamptz | yes | |
| `determination` | varchar(12) | no | `employee`, `contractor` or empty — always a user's decision (N-11-T05) |
| `treatment` | varchar(16) | no | `statutory` (CPP/QPP, EI, income tax; T4) or `no_withholding` (T4A box 048) |
| `effective_from` | date | yes | Not before the first day of employment, after the latest determination; one per worker and day (`people_assessment_one_per_day`) |
| `previous_type` | varchar(12) | no | The type in force the day before (`db_default ''`) |
| `reason` | text | no | Required for a determination; scrubbed |
| `determined_by_id`, `determined_at` | bigint → user, timestamptz | yes | A determined row has outcome, treatment, date, reason and time (`people_assessment_determination_complete`) |

#### `people_factoranswer` — Classification answer {#people-factoranswer}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `assessment_id` | bigint → `people_classificationassessment` | no | `PROTECT` |
| `question_id` | bigint → `people_factorquestion` | no | `PROTECT`; of the assessment's set; once per assessment among live answers (`people_answer_once`) |
| `answer` | varchar(10) | no | `yes`, `no`, `not_sure` (`people_answer_valid`) |
| `note` | varchar(1000) | no | Scrubbed of SIN / bank shapes |

Evidence files are A-06 attachments (`files_attachment`) with record type `people.FactorAnswer`.

## Receipt and bill capture (`capture`) {#capture}

User guide: [Receipt and bill capture](../user-guide/receipt-and-bill-capture.md) (E-05,
ADR-0012). The tables are organisation-owned with row-level security; rows are soft-deleted.
Confirming and dismissing are audited on the document (`capture.item.confirmed`,
`capture.item.dismissed`).

### `capture_extractionjob` — Capture item {#capture-extractionjob}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `document_id` | bigint → `files_document` | no | One live item per document (`capture_job_one_per_document`) |
| `provider` | varchar(40) | no | `onserver`, `azure_di`, `fixture` (tests) — the reader that read it |
| `status` | varchar(8) | no | `queued`, `running`, `done`, `failed` ("Read failed — enter manually") (`capture_job_status_valid`) |
| `review_status` | varchar(10) | no | `pending`, `confirmed`, `dismissed` (`capture_job_review_valid`) |
| `raw_result` | jsonb | no | Pages, words with boxes, provider fields, totals check, supplier match, tax mapping |
| `duration_ms`, `attempts`, `error_code` | int, smallint, varchar(80) | yes / no / no | The last reading |
| `started_at`, `finished_at` | timestamptz | yes | |
| `notes` | jsonb | no | Codes: `rotated`, `deskewed`, `totals_mismatch`, `tax_rate_mismatch`, `credit_note`, `several_invoices`, `provider_*` |
| `document_date`, `currency` | date, varchar(3) | yes / no | As read (the period / tax-year tags of the file come from the date) |
| `min_confidence` | numeric(4, 3) | yes | Lowest field confidence, 0–1 (`capture_job_min_confidence_range`) |
| `supplier_id`, `supplier_match` | bigint → `contacts_contact`, varchar(8) | yes / no | Matched supplier and how: `bn`, `name` |
| `lines` | jsonb | no | Proposed item lines `[{description, amount}]` |
| `created_kind`, `created_object_id` | varchar(8), uuid | no / yes | `bill`, `expense`, `asset` and the draft's public id; required once confirmed (`capture_job_confirmed_has_record`) |
| `confirmed_by_id`, `confirmed_at` | bigint → `accounts_user`, timestamptz | yes | |

### `capture_extractedfield` — Extracted field {#capture-extractedfield}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `job_id` | bigint → `capture_extractionjob` | no | A name once per item (`capture_field_once_per_job`) |
| `name` | varchar(40) | no | `supplier`, `supplier_name`, `supplier_bn`, `invoice_number`, `date`, `currency`, `subtotal`, `gst`, `hst`, `qst`, `pst`, `tax_total`, `total`, `account`, `tax_code` |
| `value`, `raw_text` | text, varchar(300) | no | Normalised value; the text it was read from |
| `confidence` | numeric(4, 3) | no | 0–1 (`capture_field_confidence_range`): High ≥ 0.90, Medium ≥ 0.60 |
| `bbox` | jsonb | yes | `{page, x0, y0, x1, y1}` normalised to the page, top-left origin |
| `source` | varchar(12) | no | `text_layer`, `ocr`, `provider`, `derived`, `hint`, `match` (`capture_field_source_valid`) |
| `corrected_value`, `corrected` | text, boolean | no | What the person kept on confirmation and whether it differs (accuracy log) |

### `capture_supplierhint` — Supplier hint {#capture-supplierhint}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `contact_id` | bigint → `contacts_contact` | no | One per supplier among live rows (`capture_hint_one_per_supplier`) |
| `account_id` | bigint → `ledger_account` | yes | The account kept on the last confirmation |
| `tax_code_key` | varchar(60) | no | The tax code key kept (`purchase.ON.standard`…) |
| `streak`, `confirmations` | integer | no | Same values in a row (two or more: High); all confirmations |
| `last_confirmed_at` | timestamptz | yes | |

## Timesheets (`timesheets`) {#timesheets}

User guide: [Timesheets and time approval](../user-guide/timesheets.md) (J-02). The tables are
organisation-owned with row-level security; rows are soft-deleted. Every change is audited
(`?scope=timesheets`).

### `timesheets_timeentry` — Time entry {#timesheets-timeentry}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `user_id` | bigint → `accounts_user` | no | Whose time it is |
| `project_id` | bigint → `projects_project` | no | A completed or archived project takes no new time |
| `task_id` | bigint → `projects_projecttask` | yes | A task of the entry's project |
| `date` | date | no | The person's day (a timer's start in its time zone); refused on or before the GL lock date |
| `minutes` | integer | yes | Above zero (`timesheets_entry_minutes_positive`), at most 1,440 (`timesheets_entry_minutes_at_most_a_day`); empty only for a running timer (`timesheets_entry_minutes_or_running_timer`); a person's day totals at most 24 h |
| `billable` | boolean | no | |
| `notes` | text | no | |
| `rate`, `cost_rate` | numeric(18, 4) | yes | Per hour; resolved task → project → person (`rate_source`: `task`, `project`, `person`, `none`); not negative (`timesheets_entry_rates_not_negative`) |
| `status` | varchar(10) | no | `draft`, `submitted`, `approved`, `rejected`, `billed` (`timesheets_entry_status_valid`); approved and billed content can't change |
| `timer_started_at` | timestamptz | yes | Set while the entry is a running timer; one per person and organisation (`timesheets_entry_one_running_timer`) |
| `timer_time_zone` | varchar(64) | no | The person's time zone when the timer started (empty: the organisation's) |
| `timer_reminded_at` | timestamptz | yes | When the 10-hour reminder was sent (once) |
| `submitted_at`, `submitted_by_id` | timestamptz, bigint → `accounts_user` | yes | |
| `decided_at`, `decided_by_id` | timestamptz, bigint → `accounts_user` | yes | Approved or rejected; never by the entry's person, submitter or creator |
| `rejection_reason` | text | no | Required on reject; cleared when submitted again |

Indexes: `(organisation, user, date)`, `(organisation, project, date)`, `(organisation, status)`.

### `timesheets_personrate` — Person's rate {#timesheets-personrate}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `user_id` | bigint → `accounts_user` | no | One live row per person (`timesheets_personrate_one_per_person`) |
| `rate` | numeric(18, 4) | yes | Default billing rate per hour; not negative |
| `cost_rate` | numeric(18, 4) | yes | What an hour costs (the project's time at cost); not negative |

## Fixed assets (`assets`) {#assets}

User guide: [Fixed assets: the asset register](../user-guide/fixed-assets.md) (I-01). Asset types
and fixed assets are organisation-owned with row-level security, soft-deleted and audited
(`?scope=assets`); CCA classes are platform data (the same rows for every organisation).

### `assets_ccaclass` — CCA class (Schedule II) {#assets-ccaclass}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `class_no` | varchar(5) | no | As the CRA writes it: `8`, `10.1` (`assets_ccaclass_class_no_format`); unique with `effective_from` (`assets_ccaclass_unique_start`) |
| `description` | varchar(300) | no | What the class holds (the picker's example text) |
| `rate` | numeric(5, 2) | yes | Percent, 0 < rate ≤ 100 (`assets_ccaclass_rate_range`); required for declining balance (`assets_ccaclass_db_needs_rate`), empty for a straight-line class over a term (Class 13) |
| `method` | varchar(2) | no | `db` declining balance, `sl` straight-line (`assets_ccaclass_method_valid`) |
| `half_year_rule` | boolean | no | The class's default; the asset may override it |
| `aii_eligible`, `immediate_expensing_eligible` | boolean | no | Whether the class's property can get the Accelerated Investment Incentive / be designated immediate expensing property |
| `cost_cap` | numeric(18, 2) | yes | Prescribed cost limit (Class 10.1, 54); above zero (`assets_ccaclass_cost_cap_positive`) |
| `effective_from`, `effective_to` | date | no / yes | First and last day of acquisition the version applies to (empty = in force); ordered (`assets_ccaclass_dates_ordered`); versions of a class never overlap (model rule) |
| `sort_key` | integer | no | Numeric order (8 < 10 < 10.1 < 14.1), computed |

Seeded from `numo9/assets/data/cca_classes_ca.json` by `manage.py seed_cca_classes` and after
every migrate (idempotent: a re-run adds 0 rows).

### `assets_assettype` — Asset type {#assets-assettype}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(120) | no | Unique in the organisation with case ignored among live types (`assets_assettype_name_unique`) |
| `cost_account_id` | bigint → `ledger_account` | no | A Fixed asset or Intangible asset account of the organisation, not archived (PROTECT) |
| `accum_dep_account_id` | bigint → `ledger_account` | no | An Accumulated amortization account (PROTECT) |
| `dep_expense_account_id` | bigint → `ledger_account` | no | An Expense account (PROTECT) |
| `default_book_method` | varchar(2) | no | `sl` / `db` (`assets_assettype_method_valid`) |
| `default_book_rate` | numeric(5, 2) | yes | Declining balance, 0 < rate ≤ 100 (`assets_assettype_rate_range`) |
| `default_useful_life_months` | integer | yes | Straight-line, 1–1,200 (`assets_assettype_life_range`) |
| `default_cca_class_no` | varchar(5) | no | A class **number**: the asset takes the version in force on its in-service date |
| `template_key` | varchar(40) | no | The chart template's default type (`furniture`, `computer`…), empty for the organisation's own; unique per organisation when set (`assets_assettype_template_key_unique`) |

Six default types are created with the Canadian chart template (C-01), tied to its accounts.

### `assets_fixedasset` — Fixed asset {#assets-fixedasset}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `number` | varchar(20) | no | `FA-0001` given when empty, never reused; format `assets_fixedasset_number_format`; unique in the organisation with case ignored among live assets (`assets_fixedasset_number_unique`) |
| `name` | varchar(200) | no | |
| `asset_type_id` | bigint → `assets_assettype` | no | Its accounts are the asset's accounts (PROTECT) |
| `serial_number`, `location` | varchar | no | |
| `purchase_date`, `in_service_date` | date | yes | In service not before purchase (`assets_fixedasset_dates_ordered`); amortization and CCA start on the in-service date |
| `cost` | numeric(18, 2) | no | In CAD, net of recoverable tax; above zero once registered (`assets_fixedasset_registered_cost_positive`) |
| `residual_value` | numeric(18, 2) | no | Not above the cost |
| `book_method` | varchar(2) | no | `sl` (needs `useful_life_months`) / `db` (needs `book_rate`) (`assets_fixedasset_method_valid`) |
| `book_rate` | numeric(5, 2) | yes | 0 < rate ≤ 100 (`assets_fixedasset_rate_range`) |
| `useful_life_months` | integer | yes | 1–1,200 (`assets_fixedasset_life_range`) |
| `convention` | varchar(10) | no | `full_month` / `half_month` (`assets_fixedasset_convention_valid`) |
| `cca_class_id` | bigint → `assets_ccaclass` | yes | The version in force on the in-service date (PROTECT); required to register |
| `half_year_rule`, `aii_flag`, `immediate_expensing` | boolean | no | AII and immediate expensing only where the class allows them, never both |
| `status` | varchar(10) | no | `draft` → `registered` → `disposed` (`assets_fixedasset_status_valid`) |
| `source_bill_line_id` | bigint → `purchases_billline` | yes | The bill line that posted the cost (SET_NULL; a bill with registered assets can't be voided) |
| `source_entry_id`, `source_line_id` | bigint → `ledger_journalentry`, bigint | yes | The journal line that posted the cost (journal lines have a composite key); both or neither (`assets_fixedasset_source_line_pair`); never with a bill line (`assets_fixedasset_one_source`) |
| `opening_accum_dep` | numeric(18, 2) | no | Amortization taken before the register's start date (the conversion date); not above cost − residual |
| `registered_at`, `registered_by_id` | timestamptz, bigint → `accounts_user` | yes | Set by "Register asset" (which posts nothing) |

Amounts are never negative (`assets_fixedasset_amounts_not_negative`). Indexes:
`(organisation, status)`, `(organisation, asset_type)`.

### `assets_assetdisposal` — Asset disposal {#assets-assetdisposal}

One row per **posted** disposal (sale, scrap, trade-in, loss) of a whole asset or part of it
(I-05); org-owned with row-level security, audited. The journal it posted is in both books.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `asset_id`, `asset_type_id` | bigint → `assets_fixedasset`, `assets_assettype` | no | The asset and its type at the disposal (PROTECT) |
| `disposal_date` | date | no | The journal's date |
| `kind` | varchar(10) | no | `sale` / `scrap` / `trade_in` / `lost` (`assets_disposal_kind_valid`) |
| `status` | varchar(10) | no | `posted` → `reversed` (`assets_disposal_status_valid`); reversed needs `reversal_journal_id` and `reversal_reason` (`assets_disposal_reversed_has_reversal_and_reason`) |
| `proceeds` | numeric(18, 2) | no | CAD; 0.00 for scrap / lost |
| `currency`, `foreign_proceeds`, `exchange_rate` | varchar(3), numeric(18, 2), numeric(20, 10) | yes | Foreign proceeds translated at the rate of the disposal date — all three or none (`assets_disposal_foreign_complete`) |
| `cost_pct` | numeric(5, 2) | no | Share of the remaining cost disposed, 0 < % ≤ 100 (`assets_disposal_cost_pct_range`) |
| `invoice_id`, `bank_transaction_id` | bigint → `sales_invoice`, `banking_banktransaction` | yes | The document the proceeds came in by; at most one (`assets_disposal_one_link`) |
| `trade_in_for_id` | bigint → `assets_fixedasset` | yes | The new asset a trade-in went towards (SET_NULL) |
| `cost_before`, `cost_disposed` | numeric(18, 2) | no | Cost carried before and the share removed (≤ before) |
| `catch_up`, `catch_up_from`, `catch_up_months` | numeric(18, 2), date, integer | no / yes / no | Amortization to the disposal date charged first |
| `accum_before`, `accum_disposed` | numeric(18, 2) | no | Accumulated amortization at the disposal date (catch-up included) and the share removed (≤ before) |
| `nbv_disposed` | numeric(18, 2) | no | = cost removed − accumulated removed (`assets_disposal_nbv_adds_up`) |
| `gain_loss` | numeric(18, 2) | no | = proceeds − NBV, negative for a loss (`assets_disposal_gain_adds_up`) |
| `resume_from`, `year_opening_after` | date, numeric(18, 2) | yes | After a partial disposal: where the rest's amortization continues |
| `tax_year`, `cca_class_no` | smallint, varchar(5) | no | The CCA pool the disposition went to |
| `capital_cost`, `tax_disposition`, `capital_gain` | numeric(18, 2) | no | Capital cost of the part disposed; disposition = lesser of proceeds and capital cost (`assets_disposal_disposition_lesser`); proceeds above capital cost |
| `journal_id`, `reversal_journal_id` | bigint → `ledger_journalentry` | no / yes | PROTECT |
| `posted_at`, `posted_by_id`, `reversed_at`, `reversed_by_id`, `reversal_reason` | | yes | Who and when |

Amounts are checked by `assets_disposal_amounts_valid`. One live posted disposal of the whole
asset (`assets_disposal_one_full_per_asset`). Indexes: `(organisation, disposal_date)`,
`(organisation, asset)`.

### `timesheets_billablelink` — Billable item link {#timesheets-billablelink}

One billable entry on one invoice line (J-03-T02; user guide: [Invoicing time and
expenses](../user-guide/time-and-expense-invoicing.md)). Organisation-owned, audited, row-level
security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `kind` | varchar(12) | no | `time`, `bill_line` or `claim_line` (`timesheets_billable_kind_valid`) |
| `time_entry_id` / `bill_line_id` / `claim_line_id` | bigint → `timesheets_timeentry` / `purchases_billline` / `purchases_expenseclaimline` | yes | Exactly the one of its kind (`timesheets_billable_one_entry`); `PROTECT` |
| `invoice_id` | bigint → `sales_invoice` | no | The invoice it is billed on (`PROTECT`) |
| `invoice_line_id` | bigint → `sales_invoiceline` | yes | The line carrying it now (`SET_NULL`: lines are replaced on save) |
| `line_key` | uuid | no | The line's `billable_key` |
| `revision_id` | bigint → `sales_invoicerevision` | yes | The revision carrying it (empty while the invoice is a draft) |
| `quantity` | numeric(18, 4) | no | Hours (time) or 1 (an expense); above zero |
| `cost` | numeric(18, 2) | no | Time at its rate, or the expense at cost; not negative |
| `markup_pct` | numeric(7, 2) | no | Mark-up on an expense (0 for time); not negative |
| `amount` | numeric(18, 2) | no | What it adds to the invoice; not negative (`timesheets_billable_amounts_valid`) |
| `currency` | varchar(3) | no | The entry's currency |
| `status` | varchar(10) | no | `active` (billed) or `released` (`timesheets_billable_status_valid`) |
| `released_at`, `release_reason` | — | yes / no | When and why released: `line_removed`, `invoice_voided`, `invoice_deleted`, `credited` — set iff released (`timesheets_billable_release_iff_released`) |
| `credit_note_id` | bigint → `sales_creditnote` | yes | The credit note that released it |

Each entry is billed at most once: partial unique indexes `timesheets_billable_time_once`,
`timesheets_billable_bill_line_once` and `timesheets_billable_claim_line_once` on the entry where
`status = 'active'`. Indexes: `(invoice, status)`, `(line_key)`.

## Organisation settings (`orgsettings`)

Design: [Organisation settings and lock dates](../architecture/organisation-settings.md).

### `orgsettings_organisationsettings` — Organisation settings {#orgsettings-organisationsettings}

The one settings row of an organisation (A-05-T01). Business record: `OrgOwnedModel` and
`AuditedModel`. Read with `numo9.orgsettings.service.get_settings()` (creates it on first use).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; `organisation_id` is **unique** (`orgsettings_one_per_org`) |
| `legal_name` | varchar(200) | no | As registered; empty until known; must contain letters (numeric-only refused, gap-55); printed on statements and tax forms |
| `display_name` | varchar(200) | no | Required; mirrored to `tenancy_organisation.name` |
| `industry` | varchar(100) | no | Free text (empty when none) |
| `structure` | varchar(32) | no | `sole_proprietorship`, `partnership`, `corporation` (default), `non_profit`, `charity`, `cooperative`, `trust`, `other` (`orgsettings_structure_valid`) |
| `mailing_attention`, `mailing_line1`, `mailing_line2`, `mailing_city` | varchar | no | Mailing address (empty when none) |
| `mailing_province` | varchar(50) | no | Canada: a province or territory code (`AB` … `YT`); elsewhere free text |
| `mailing_postal_code` | varchar(16) | no | Canada: `A1A 1A1`, first letter in the province; elsewhere free text |
| `mailing_country` | varchar(2) | no | ISO 3166-1 code; `CA` by default |
| `physical_same_as_mailing` | boolean | no | True by default: the physical address follows the mailing one |
| `physical_*` | varchar | no | Physical address, same parts as the mailing address |
| `phone` | varchar(32) | no | Valid telephone number stored as E.164 (`+14165550123`) |
| `email` | varchar(254) | no | Email address |
| `website` | varchar(200) | no | Website URL |
| `fye_month`, `fye_day` | smallint | no | Fiscal year end; 12/31 by default; month 1–12, day 1–31 (`orgsettings_fye_month_valid`, `orgsettings_fye_day_valid`) and a day the month has (model) |
| `base_currency` | varchar(3) | no | ISO 4217 code, `CAD` by default (`orgsettings_base_currency_iso`); not editable in the form — changed only through `numo9.currencies.base.change_base_currency`, and only before the first posting (R-01-T06) |
| `time_zone` | varchar(64) | no | IANA time zone; mirrored to `tenancy_organisation.time_zone` |
| `time_format` | varchar(3) | no | `12h` (default) or `24h` for the organisation's documents and emails |
| `sales_terms_type`, `purchase_terms_type` | varchar(32) | no | `days_after_document` (default), `days_after_month_end`, `day_of_following_month`, `day_of_current_month` |
| `sales_terms_days`, `purchase_terms_days` | smallint | no | Days (0–365, default 30), or the day of the month (1–31) for the `day_of_*` types |
| `po_receipt_tolerance_percent` | numeric(5,2) | no | Over-receipt tolerance on PO lines, % of the ordered quantity (default 0, E-01-T04) |
| `po_over_receipt` | varchar(8) | no | Beyond the tolerance: `warn` (default; received once confirmed) or `block` (refused) |
| `po_match_quantity_tolerance_percent` | numeric(5,2) | yes | 3-way match: billing more than ordered or received within this % is amber, beyond it red (empty = the over-receipt tolerance, E-01-T07) |
| `po_match_price_tolerance_percent` | numeric(5,2) | yes | 3-way match: a bill unit price within this % of the PO price is amber, beyond it red (empty = the over-receipt tolerance, E-01-T07) |
| `inventory_allow_backorder` | boolean | no | Default for items without their own setting: may a tracked item be issued below zero (default false, H-03-T04) |

Audit actions: `orgsettings.organisationsettings.created`, `.updated`.

### `orgsettings_taxregistration` — Tax registration {#orgsettings-taxregistration}

One statutory registration of an organisation and its period (A-05-T03): BN, RT, RP, RC, QST, BC
PST, Saskatchewan PST, Manitoba RST. Business record: `OrgOwnedModel` and `AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `type` | varchar(16) | no | `bn`, `rt`, `rp`, `rc`, `qst`, `pst_bc`, `pst_sk`, `rst_mb` (`orgsettings_registration_type_valid`) |
| `number` | varchar(20) | no | Canonical form per type (`123456782`, `123456782RT0001`, `1234567890TQ0001`, `PST-1234-5678`, digits); BN check digit verified; program accounts carry the organisation's BN |
| `effective_from`, `effective_to` | date | yes | Period; open when empty; end ≥ start (`orgsettings_registration_period_valid`); no overlap for the BN or for the same number |
| `status` | varchar(16) | no | `pending`, `active` (default), `closed` (`orgsettings_registration_status_valid`) |
| `cra_approval_ref` | varchar(100) | no | Reference of the CRA / Revenu Québec approval (empty when none) |

Indexes: `(organisation, type)` (`orgsettings_reg_type_idx`).
Audit actions: `orgsettings.taxregistration.created`, `.updated`, `.deleted`, `.restored`.

### `orgsettings_lockdate` — Lock date {#orgsettings-lockdate}

A lock date of one module at one level (A-05-T04). Business record: `OrgOwnedModel` and
`AuditedModel` (its history is the audit log).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `module` | varchar(16) | no | `gl`, `ar`, `ap`, `bank`, `payroll`, `tax` (`orgsettings_lock_module_valid`); never changes |
| `level` | varchar(16) | no | `advisers_only`, `everyone` (`orgsettings_lock_level_valid`); never changes |
| `date` | date | yes | Changes dated on or before it are refused; empty = not locked; the `everyone` date ≤ the `advisers_only` date of the module |
| `reason` | text | no | Why the lock was set or moved (≤ 500 characters); required when the date moves back or is removed |

Unique: `(organisation, module, level)` among rows not deleted (`orgsettings_lock_one_per_module_level`).
Audit actions: `orgsettings.lockdate.created`, `.updated`, `.deleted`, `.restored`.

### `orgsettings_numberingsequence` — Numbering sequence {#orgsettings-numberingsequence}

The next number of one document type (A-05-T08). Business record: `OrgOwnedModel` and
`AuditedModel` (people's changes; allocations update `next_number` without an event).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `doc_type` | varchar(32) | no | `invoice`, `credit_note`, `quote`, `purchase_order`, `contact` (B-01) (`orgsettings_numbering_doc_type_valid`) |
| `prefix` | varchar(10) | no | Letters, digits, `- / _ . #`; defaults `INV-`, `CN-`, `QU-`, `PO-`, `C-` |
| `next_number` | bigint | no | ≥ 1 (`orgsettings_numbering_next_positive`); moved on by `allocate_number()` under `SELECT … FOR UPDATE` |
| `padding` | smallint | no | Minimum digits, 1–10, default 4 (`orgsettings_numbering_padding_valid`) |

Unique: `(organisation, doc_type)` among rows not deleted (`orgsettings_numbering_one_per_doc_type`).
Audit actions: `orgsettings.numberingsequence.created`, `.updated`.

## Contacts (`contacts`)

### `contacts_contact` — Contact {#contacts-contact}

A customer, supplier, employee, contractor or government agency of an organisation (B-01-T02).
Business record: `OrgOwnedModel` and `AuditedModel`; row-level security (`org_isolation`).
Design: [Contacts](../architecture/contacts.md).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at` | — | — | As every `OrgOwnedModel` |
| `number` | varchar(20) | no | Contact number; **unique per organisation without case** (`contacts_contact_number_unique_per_org`); not empty (`contacts_contact_number_required`); from the `contact` numbering sequence when not typed |
| `display_name` | varchar(200) | no | Name shown everywhere; not empty (`contacts_contact_name_required`) |
| `legal_name` | varchar(200) | no | As registered (empty when none); never digits only |
| `roles` | varchar(32)[] | no | At least one of `customer`, `supplier`, `employee`, `contractor`, `government_agency`, each once (`contacts_contact_roles_valid`, PostgreSQL) |
| `bn` | varchar(9) | no | CRA Business Number (9 digits, check digit) or empty |
| `tax_id` | varchar(40) | no | Other tax number printed on documents, or empty |
| `currency` | varchar(3) | no | ISO 4217, default `CAD` (`contacts_contact_currency_format`) |
| `credit_limit` | numeric(18,2) | yes | Empty = no limit; ≥ 0 (`contacts_contact_credit_limit_positive`) |
| `credit_mode` | varchar(8) | no | `warn` (default) or `block` |
| `t4a_flag` | boolean | no | Payments reported on T4A slips |
| `portal_enabled` | boolean | no | Client portal access |
| `statement_pref` | varchar(8) | no | `none`, `email` (default), `post`, `portal` |
| `language` | varchar(5) | no | `en-ca` (default) or `fr-ca` |
| `status` | varchar(10) | no | `active` or `archived` |
| `archived_at` | timestamptz | yes | Set when archived (not in the audit diff: `status` is) |
| `name_key` | varchar(200) | no | Display name without case, accents, punctuation and company forms; set on save; trigram GIN index `contacts_contact_name_trgm_idx` (duplicate detection, B-01-T10) |
| `custom_fields` | jsonb | no | Values of the organisation's custom fields by key (B-01-T09); canonical forms, checked against `contacts_customfielddefinition` |
| `deleted_at` | timestamptz | yes | Set only on a contact merged into another (B-01-T12) |

Indexes: `(organisation, status, display_name)`, `(organisation, bn)`, `name_key` (GIN, `gin_trgm_ops`), the unique index above.
Audit actions: `contacts.contact.created`, `.updated`.

### `contacts_contactperson` — Contact person {#contacts-contactperson}

A person at a contact (B-01-T03); unlimited per contact. Business record: `OrgOwnedModel` and
`AuditedModel`; row-level security (`org_isolation`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at` | — | — | As every `OrgOwnedModel` |
| `contact_id` | bigint → `contacts_contact` | no | The contact; same organisation; `PROTECT` |
| `first_name`, `last_name` | varchar(100) | no | Name parts (empty when not known) |
| `email` | varchar(254) | no | Lower case; name or email required (`contacts_person_name_or_email`) |
| `phone` | varchar(32) | no | E.164 or empty |
| `job_title` | varchar(100) | no | Optional |
| `is_primary` | boolean | no | One primary per contact among people not removed (`contacts_person_one_primary`) |
| `include_in_emails` | boolean | no | Copied on document emails; default true |
| `deleted_at` | timestamptz | yes | Person removed (soft delete) |

Indexes: `(organisation, contact)`, `(organisation, email)`, the unique index above.
Audit actions: `contacts.contactperson.created`, `.updated`, `.deleted`, `.restored`.

### `contacts_address` — Address {#contacts-address}

A contact's billing or shipping address (B-01-T04). Business record: `OrgOwnedModel` and
`AuditedModel`; row-level security (`org_isolation`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at` | — | — | As every `OrgOwnedModel` |
| `contact_id` | bigint → `contacts_contact` | no | The contact; same organisation; `PROTECT` |
| `kind` | varchar(10) | no | `billing` or `shipping`; one of each per contact among rows not deleted (`contacts_address_one_per_kind`) |
| `attention`, `line1`, `line2`, `city` | varchar | no | Address lines (empty when not given) |
| `province` | varchar(2) | no | Canadian province/territory code, or empty; only with `country = 'CA'` (`contacts_address_province_valid`) |
| `region` | varchar(100) | no | Region outside Canada, or empty |
| `postal_code` | varchar(16) | no | `A1A 1A1` for Canada (first letter matches the province); free text elsewhere |
| `country` | varchar(2) | no | ISO 3166-1 alpha-2, default `CA` (`contacts_address_country_format`) |
| `deleted_at` | timestamptz | yes | Address removed (soft delete) |

Indexes: `(organisation, contact)`, the unique index above.
Audit actions: `contacts.address.created`, `.updated`, `.deleted`, `.restored`.

### `contacts_customfielddefinition` — Custom field {#contacts-customfielddefinition}

A custom field of an organisation (B-01-T09, gap-43). Business record: `OrgOwnedModel` and
`AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at` | — | — | As every `OrgOwnedModel` |
| `record_type` | varchar(16) | no | `contact` (`contacts_custom_field_record_type_valid`) |
| `key` | varchar(40) | no | `^[a-z][a-z0-9_]{0,39}$` (`contacts_custom_field_key_format`); unique per organisation and record type (`contacts_custom_field_key_unique`); immutable |
| `label_i18n` | jsonb | no | Label per language; English required |
| `field_type` | varchar(8) | no | `text`, `number`, `date`, `select` (`contacts_custom_field_type_valid`); locked once used |
| `options` | jsonb | no | Choices of a `select` field (`[{"value", "labels"}]`, 1–100); `[]` otherwise |
| `required` | boolean | no | Required on new records |
| `position` | smallint | no | Order on the form |
| `deleted_at` | timestamptz | yes | Field removed (values kept); at most 30 not removed per record type |

Audit actions: `contacts.customfielddefinition.created`, `.updated`, `.deleted`, `.restored`.

### `contacts_paymentterm` — Payment term {#contacts-paymentterm}

A payment term of the organisation's master list (B-01-T05). Business record: `OrgOwnedModel` and
`AuditedModel`.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `code` | varchar(32) | no | Seed key (`net_30`…) or empty; unique per organisation when set (`contacts_payment_term_code_unique`) |
| `name_i18n` | jsonb | no | Name per language; English required and unique in the organisation |
| `terms_type` | varchar(32) | no | `days_after_document`, `days_after_month_end`, `day_of_following_month`, `day_of_current_month` (`contacts_payment_term_type_valid`) |
| `days` | smallint | no | 0–365, or a day 1–31 for the day-of-month types (`contacts_payment_term_days_valid`) |
| `discount_pct` | numeric(5,2) | no | Early-payment discount, 0 ≤ x < 100 (`contacts_payment_term_discount_valid`) |
| `discount_days` | smallint | no | Discount window in days (0 without a discount) |
| `late_interest_pct` | numeric(6,3) | no | Late interest rate, per `late_interest_period`; 0–100 (`contacts_payment_term_interest_valid`), a monthly rate at most 8.333 (`…_interest_monthly_valid`) |
| `late_interest_period` | varchar(8) | no | `year` (default — terms made before FN-04 keep their meaning) or `month` (FN-04-T02) |
| `late_interest_method` | varchar(10) | no | `simple` (default) or `compound` (FN-04-T02) |
| `late_interest_grace_days` | smallint | no | Days after the due date before interest is charged, 0–365; then interest runs from the due date (FN-04-T02) |
| `late_interest_minimum` | numeric(18,2) | no | Minimum interest charge, ≥ 0; a smaller charge is raised to it (FN-04-T02) |
| `status` | varchar(10) | no | `active` or `archived` |
| `position` | smallint | no | Order in pickers |

Seeded rows: `due_on_receipt`, `net_15`, `net_30`, `net_60`, `2_10_net_30`, `eom` (no audit event).
Audit actions: `contacts.paymentterm.created`, `.updated`.

### `contacts_creditoverride` — Credit limit override {#contacts-creditoverride}

A request to go over a block-mode contact's credit limit for one document, and its decision
(B-01-T13). Business record: `OrgOwnedModel` and `AuditedModel`; `created_by` is the requester.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `contact_id` | bigint | no | → `contacts_contact` (PROTECT) |
| `amount` | numeric(18,2) | no | Document total asked for, contact's currency; > 0 (`contacts_credit_override_amount_positive`) |
| `exposure` | numeric(18,2) | no | What the contact owed when asked |
| `limit` | numeric(18,2) | no | The contact's credit limit when asked |
| `currency` | varchar(3) | no | The contact's currency |
| `document_type` | varchar(40) | no | `invoice`, `sales_order`… |
| `document_ref` | varchar(64) | no | The document's id; empty = the next document of that type |
| `reason` | varchar(500) | no | Required (`contacts_credit_override_reason_required`) |
| `status` | varchar(10) | no | `pending`, `approved`, `rejected`, `used` (`contacts_credit_override_status_valid`) |
| `decided_by_id` | bigint | yes | → `accounts_user`; never the requester |
| `decided_at` | timestamptz | yes | |
| `decision_note` | varchar(500) | no | |
| `expires_at` | timestamptz | no | 7 days after the request, then 7 days after the approval |
| `used_at` | timestamptz | yes | When a document used the approval (once) |

Index `contacts_credit_override_open` (`contact_id`, `status`).
Audit actions: `contacts.creditoverride.created`, `.updated`.


## Spreadsheet imports (`imports`) {#imports}

Saved column mappings of the import framework (B-03); see [Spreadsheet imports](../architecture/imports.md).

### `imports_importmapping` — Saved import mapping {#imports-importmapping}

A named column → field mapping saved by an organisation for one record type (B-03-T03). Business
record: `OrgOwnedModel` and `AuditedModel` (use count and fingerprint not audited); no row-level
security (header names only, no data).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `entity` | varchar(40) | no | Registered import entity: `contacts.contact`, `contacts.person`, `ledger.account`… |
| `name` | varchar(80) | no | Not empty (`imports_mapping_name_required`); unique per organisation and entity, case-insensitive, among mappings not deleted (`imports_mapping_name_unique`) |
| `columns` | jsonb | no | `{header: field_key}`, `""` = not imported; validated against the entity's fields (each field once, required fields present) |
| `header_key` | varchar(64) | no | SHA-256 of the normalised, sorted headers; index `imports_mapping_headers_idx` (organisation, entity, header_key) finds the mapping for a file with the same headers |
| `use_count` | integer ≥ 0 | no | Applied imports that used the mapping |
| `last_used_at` | timestamptz | yes | Last applied import; mappings are listed most recently used first |

## Documents and files (`files`) {#files}

Tables of the documents store (A-06, [architecture](../architecture/files.md)).

### `files_document` — Document {#files-document}

One stored file of the organisation: uploaded, or an attachment of an email received at the
inbox address. Business record: `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` (`created_by` = the uploader) |
| `file_key` | varchar(512) | no | Object key in the files bucket, always under `org/<organisation public id>/` (`files_document_key_required`) |
| `name` | varchar(255) | no | File name as shown |
| `mime` | varchar(127) | no | Type detected by libmagic at finalize |
| `size` | bigint | no | Bytes, 0–25 MB (`files_document_size_limit`) |
| `sha256` | varchar(64) | no | Content hash; duplicates are detected on (organisation, sha256) (`files_document_sha_idx`) |
| `status` | varchar | no | `uploading`, `scanning`, `clean`, `infected` (`files_document_status_valid`) |
| `source` | varchar | no | `upload` or `email` (`files_document_source_valid`) |
| `sender` | varchar(254) | no | Email sender (empty for uploads) |
| `sender_known` | boolean | no | The sender is a member or a contact person of the organisation |
| `inbound_message_id` | bigint | yes | → `files_inboundmessage` (email documents) |
| `period` | varchar(7) | no | `YYYY-MM` or empty (`files_document_period_format`) |
| `tax_year` | smallint | yes | 1990–2100 (`files_document_tax_year_range`) |
| `tags` | text[] | no | Up to 20 tags of ≤ 40 characters, each once (case-insensitive) |
| `folder` | varchar | no | `inbox` or `archived` (`files_document_folder_valid`); list index `files_document_inbox_idx` |
| `scan_result` | varchar(200) | no | `OK` or the virus signature |
| `scanned_at` | timestamptz | yes | When the scan finished |
| `preview_status` | varchar | no | `pending`, `ready`, `unsupported`, `password`, `failed` |
| `preview_key`, `thumbnail_key` | varchar(512) | no | Keys of the JPEG preview and thumbnail (`…/derived/`) |
| `password_protected` | boolean | no | A password-protected PDF (no preview) |

Audit actions: `files.document.created`, `.updated`, `.deleted`, `.duplicate_received`,
`.quarantined`, `.downloaded`.

### `files_attachment` — Attachment {#files-attachment}

A document linked to a record of the organisation. Business record: `OrgOwnedModel` and
`AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; detach = soft delete |
| `document_id` | bigint | no | → `files_document` |
| `content_type_id` | integer | no | The record's model (`record_type`, e.g. `contacts.Contact`) |
| `object_public_id` | uuid | no | The record's public id; one live link per (document, record) (`files_attachment_once_per_record`); index `files_attachment_record_idx` |

Audit actions: `files.attachment.created`, `.deleted`.

### `files_inboundmessage` — Inbound email {#files-inboundmessage}

One email received at the organisation's inbox address. `OrgOwnedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `message_id` | varchar(998) | no | `Message-ID` header; once per organisation (`files_inbound_message_once`) |
| `sender` | varchar(254) | no | `From` address |
| `subject` | varchar(300) | no | Subject |
| `recipient` | varchar(254) | no | The inbox address it was sent to |
| `raw_key` | varchar(512) | no | Key of the raw RFC 822 message in the files bucket |
| `attachment_count` | smallint | no | Documents made from it |
| `rejected` | jsonb | no | Attachments refused: `[{name, code}]` |
| `received_at` | timestamptz | no | When the webhook received it |
| `processed_at` | timestamptz | yes | When its attachments were stored |

Audit action: `files.inbound.processed`.

### `files_inboundaddress` — Inbound address {#files-inboundaddress}

The organisation's inbox address token (`docs+<token>@<domain>`). `OrgOwnedModel` and
`AuditedModel`; **no** row-level security (mail is routed by token before an organisation is
known).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `token` | varchar(32) | no | 12 characters without look-alikes, unique across Numo9, never reused (`files_inbound_token_format`) |
| `status` | varchar(8) | no | `active` or `retired`; one active per organisation (`files_inbound_one_active_per_org`, `files_inbound_status_valid`) |
| `retired_at` | timestamptz | yes | Rotation time; mail is still accepted for 7 days after it |

Audit actions: `files.inboundaddress.created`, `.updated`.

## Items (`items`) {#items}

The items catalog (H-01): categories, items, supplier links and price lists. Price precedence on a line (`numo9.items.pricing`, H-01-T07): the customer's own price → the customer's list → the default list → the item's base price. Import/export: `numo9.items.importing` (H-01-T21); bulk edit: `numo9.items.bulk_edit` (H-01-T22). Global search indexes items (SKU and barcode as exact keys, H-01-T14).

### `items_itemcategory` — Item category {#items-itemcategory}

A category of items in the organisation's tree (H-01-T02); see the module docstring. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `parent_id` | bigint | yes | Parent category → `items_itemcategory` |
| `name` | varchar | no | Name |
| `sort` | integer | no | Sort order |
| `path` | varchar | no | Materialised path of public ids (`<hex>/<hex>/`): a subtree is one `LIKE 'x%'` query |
| `depth` | smallint | no | 1 (top) to 5 |

Constraints: `items_category_max_depth`, `items_category_name`, `items_category_path_set`, `items_category_name_unique`.

Audit actions: `items.itemcategory.created`, `.updated`, `.deleted`.

### `items_item` — Item {#items-item}

A product or service of the organisation's catalog (D-01-T02 stub, H-01-T03 fields). `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `code` | varchar | no | Item code; unique in the organisation, case ignored (`items_item_code_unique`) |
| `name` | varchar | no | Name |
| `description` | text | no | Description |
| `type` | varchar | no | `tracked`, `untracked` or `service`; a tracked item with stock movements keeps its type (H-01-T09) |
| `sku` | varchar | yes | SKU, trimmed; unique in the organisation, case ignored; NULL when absent |
| `barcode` | varchar | yes | Barcode as text (leading zeros kept, spaces removed); unique in the organisation; NULL when absent |
| `category_id` | bigint | yes | Category → `items_itemcategory` |
| `sales_price` | numeric | yes | Base sale price |
| `purchase_price` | numeric | yes | Base cost |
| `sales_account_id` | bigint | yes | Sales account → `ledger_account` |
| `purchase_account_id` | bigint | yes | Purchase account → `ledger_account` |
| `inventory_account_id` | bigint | yes | Inventory account → `ledger_account` |
| `cogs_account_id` | bigint | yes | Cost of goods sold account → `ledger_account` |
| `sales_tax_code_id` | bigint | yes | Sales tax code → `tax_taxcode` |
| `purchase_tax_code_id` | bigint | yes | Purchase tax code → `tax_taxcode` |
| `sales_tax_key` | varchar | no | Sales tax code key |
| `purchase_tax_key` | varchar | no | Purchase tax code key |
| `is_sold` | boolean | no | Sold |
| `is_purchased` | boolean | no | Purchased |
| `is_tracked` | boolean | no | Track inventory |
| `status` | varchar | no | Status |
| `archived_at` | timestamp with time zone | yes | Archived |
| `image_id` | bigint | yes | Image → `files_document` |
| `custom_fields` | jsonb | no | Custom fields |
| `allow_backorder` | boolean | yes | May the item be issued below zero; NULL = the organisation's `inventory_allow_backorder` (H-03-T04) |
| `tracking_mode` | varchar(8) | no | `none` (default), `batch`, `serial` — tracked stock only (`items_item_tracking_mode_valid`); locked once the item has stock movements (H-06-T02) |

Constraints: `items_item_code_unique`, `items_item_sku_unique`, `items_item_barcode_unique`, `items_item_type_valid`, `items_item_status_valid`, `items_item_code_not_blank`, `items_item_sku_not_blank`, `items_item_barcode_not_blank`, `items_item_tracked_matches_type`, `items_item_tracking_mode_valid`, `items_item_status_archived_at`, `items_item_sales_tax_key_side`, `items_item_purchase_tax_key_side`.

Audit actions: `items.item.created`, `.updated`, `.deleted`, `.archived`, `.reactivated`.

### `items_itemsupplier` — Item supplier {#items-itemsupplier}

A supplier of an item (H-01-T05): the supplier's own SKU, the last cost paid and its     currency, lead time and minimum order. One supplier once per item; **one preferred supplier     per item** (partial unique index): reorder suggestions (H-07, H-11) group by it. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `item_id` | bigint | no | Item → `items_item` |
| `supplier_id` | bigint | no | Supplier → `contacts_contact` |
| `supplier_sku` | varchar | no | Supplier sku |
| `last_cost` | numeric | yes | Last cost |
| `currency` | varchar | no | Currency |
| `lead_time_days` | integer | yes | Lead time (days) |
| `min_order_qty` | numeric | yes | Minimum order quantity |
| `preferred` | boolean | no | Preferred supplier |

Constraints: `items_supplier_once_per_item`, `items_supplier_one_preferred`, `items_supplier_currency_format`, `items_supplier_last_cost_positive`, `items_supplier_min_order_positive`.

Audit actions: `items.itemsupplier.created`, `.updated`, `.deleted`.

### `items_pricelist` — Price list {#items-pricelist}

A named list of item prices (H-01-T06): Base, Wholesale, Retail… in one currency, with     prices that include tax or not. At most one list per organisation is the **default** (the     precedence step after the contact's own list, H-01-T07). Names are unique, case ignored. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `name` | varchar | no | Name |
| `currency` | varchar | no | Currency |
| `tax_inclusive` | boolean | no | Prices include tax |
| `is_default` | boolean | no | Default price list |

Constraints: `items_pricelist_name_unique`, `items_pricelist_one_default`, `items_pricelist_currency_format`, `items_pricelist_name`.

Audit actions: `items.pricelist.created`, `.updated`, `.deleted`.

### `items_pricelistitem` — Price list item {#items-pricelistitem}

An item's price in a price list (H-01-T06), from ``min_qty`` (quantity breaks) and over     its validity dates, in the list's currency. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `price` | numeric | no | Price |
| `min_qty` | numeric | no | Minimum quantity |
| `valid_from` | date | yes | Valid from |
| `valid_to` | date | yes | Valid to |
| `price_list_id` | bigint | no | Price list → `items_pricelist` |
| `item_id` | bigint | no | Item → `items_item` |

Constraints: `items_pricelistitem_price_positive`, `items_pricelistitem_min_qty_positive`, `items_pricelistitem_range_valid`, `items_pricelistitem_no_overlap`.

Audit actions: `items.pricelistitem.created`, `.updated`, `.deleted`.

### `items_contactpricelist` — Contact price list {#items-contactpricelist}

The price list a customer buys from (H-01-T06): at most one per contact. A list in     another currency than the contact's is allowed (R-01 converts on the document date). `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `contact_id` | bigint | no | Contact → `contacts_contact` |
| `price_list_id` | bigint | no | Price list → `items_pricelist` |

Constraints: `items_contactpricelist_one_per_contact`.

Audit actions: `items.contactpricelist.created`, `.updated`, `.deleted`.

### `items_customeritemprice` — Customer item price {#items-customeritemprice}

A customer-specific price of an item (H-01-T06): the first step of the precedence     (H-01-T07), in the given currency (the customer's by default), from ``min_qty`` and over     its validity dates. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `price` | numeric | no | Price |
| `min_qty` | numeric | no | Minimum quantity |
| `valid_from` | date | yes | Valid from |
| `valid_to` | date | yes | Valid to |
| `contact_id` | bigint | no | Customer → `contacts_contact` |
| `item_id` | bigint | no | Item → `items_item` |
| `currency` | varchar | no | Currency |

Constraints: `items_customerprice_price_positive`, `items_customerprice_min_qty_positive`, `items_customerprice_range_valid`, `items_customerprice_currency_format`, `items_customerprice_no_overlap`.

Audit actions: `items.customeritemprice.created`, `.updated`, `.deleted`.

## Inventory (`inventory`) {#inventory}

Stock locations, the cached stock level per item × location (H-03) and the stock movements,
adjustments and transfers that change it (H-04). On hand changes only
through `numo9.inventory.stock.StockLevelService` (row lock, negative check, as-of check for
back-dated movements); archiving goes through `numo9.inventory.locations.archive_location`. The
"Main" default location is seeded when an organisation is first entitled to Inventory
(`numo9.entitlements.activation`).

### `inventory_location` — Location {#inventory-location}

A place where stock is kept (H-03-T02): warehouse → zone → bin, three levels at most. `OrgOwnedModel` and `AuditedModel`; row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `parent_id` | bigint | yes | The location it is inside → `inventory_location` |
| `code` | varchar(32) | no | Letters, digits, `.`, `_`, `-`; unique in the organisation, case ignored |
| `name` | varchar(120) | no | Name |
| `address_line1`, `address_line2`, `city`, `province`, `postal_code` | varchar | no | Optional street address |
| `country` | varchar(2) | no | ISO 3166-1 code (default `CA`) |
| `is_default` | boolean | no | The organisation's one default location (always active) |
| `status` | varchar(10) | no | `active` or `archived`; archived only at zero on hand (H-03-T07) |
| `archived_at` | timestamp with time zone | yes | Set with `status = archived` |
| `depth` | smallint | no | 1–3, derived from the parent |

Constraints: `inventory_location_code_unique`, `inventory_location_one_default` (partial unique: one live default per organisation), `inventory_location_code_format`, `inventory_location_name_not_blank`, `inventory_location_status_valid`, `inventory_location_status_archived_at`, `inventory_location_default_active`, `inventory_location_max_depth`, `inventory_location_not_own_parent`.

Audit actions: `inventory.location.created`, `.updated`, `.deleted`, `.archived`, `.reactivated`, `.made_default`.

### `inventory_stocklevel` — Stock level {#inventory-stocklevel}

The cached quantities of an item at a location (H-03-T03), in the item's base unit. `OrgOwnedModel`; row-level security; not audited row by row (stock movements are the record, H-04).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; `updated_at` is the last change |
| `item_id` | bigint | no | Item → `items_item` (PROTECT) |
| `location_id` | bigint | no | Location → `inventory_location` (PROTECT) |
| `qty_on_hand` | numeric(24,6) | no | Σ movements; below zero only for back-ordered items |
| `qty_reserved` | numeric(24,6) | no | Reserved for confirmed sales orders; never below zero |
| `qty_on_order` | numeric(24,6) | no | On approved purchase orders not yet received; never below zero |

Constraints: `inventory_stocklevel_item_location` (unique item × location), `inventory_stocklevel_reserved_not_negative`, `inventory_stocklevel_on_order_not_negative`.

### `inventory_stockmovement` — Stock movement {#inventory-stockmovement}

One change of stock (H-04-T02). `OrgOwnedModel`; row-level security; **append-only**: a
`django-pgtrigger` trigger (`pgtrigger_append_only_*`) refuses every UPDATE and DELETE at the
database — a correction is a reversal. Created only by `numo9.inventory.movements.MovementService`
(`record`, `reverse`), in the transaction of its stock level change and its journal.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; `created_by` is who posted it |
| `item_id` | bigint | no | Tracked item → `items_item` (PROTECT) |
| `location_id` | bigint | no | Location → `inventory_location` (PROTECT) |
| `date` | date | no | Movement date (the source document's; a reversal's own date) |
| `type` | varchar(20) | no | `receipt`, `issue`, `adjustment`, `transfer_out`, `transfer_in`, `assembly_issue`, `assembly_receipt`; a reversal keeps the reversed movement's type |
| `base_qty` | numeric(24,6) | no | Signed quantity in the item's base unit: + in, − out; never 0 |
| `unit_cost` | numeric(18,6) | no | Cost per base unit (≥ 0): the source's (PO line, bill line, typed adjustment cost, credited issue), else the costing service's (H-05; fixed-cost stub until then) |
| `total_cost` | numeric(18,2) | no | `base_qty × unit_cost` to the cent, same sign as the quantity — the valuation is Σ `total_cost` |
| `source_type`, `source_id`, `source_line_id` | varchar | no | The document it came from (public ids): `purchases.goods_receipt`, `purchases.bill`, `sales.invoice_revision`, `sales.credit_note`, `inventory.adjustment`, `inventory.transfer` |
| `journal_entry_id` | bigint | yes | The journal it posted → `ledger_journalentry`; empty for a transfer (one inventory account) |
| `reversal_of_id` | bigint | yes | The movement it reverses (one-to-one: a movement is reversed once) |
| `batch_ref`, `serial_ref` | varchar(64) | yes | Batch / serial number (H-06) |
| `description` | varchar(300) | no | Line text or the reversal's reason |

Constraints: `inventory_movement_qty_not_zero`, `inventory_movement_cost_not_negative`, `inventory_movement_total_sign`, `inventory_movement_type_valid`, `inventory_movement_not_own_reversal`. Indexes: `inventory_movement_asof_idx` (organisation, item, location, date) INCLUDE (base_qty) — on hand as at a date is an index-only Σ (H-03-T06); `inventory_movement_source_idx` (organisation, source_type, source_id).

#### Posting map — movement type → journal lines {#inventory-posting-map}

Every movement with a value posts its journal through `post_journal()` in the same transaction
(H-04-T05); amounts are the movement's `|total_cost|`. **Inventory** is the item's inventory
account, else the organisation's (`inventory` system account; provisioned when missing, H-01-T08);
**COGS** the item's cost-of-goods-sold account, else the organisation's.

| Movement | Source | Quantity | Journal lines | Lock module | Journal source |
|---|---|---|---|---|---|
| Receipt — goods receipt (E-01) | `purchases.goods_receipt` | + | Dr Inventory / Cr **Goods received not invoiced** (GRNI, 2150… current liability) | AP | the receipt |
| Receipt reversal — goods receipt reversed | `purchases.goods_receipt` | − | Dr GRNI / Cr Inventory (reversal_of the receipt movement) | AP | the receipt |
| GRNI clearing on bill match (not a movement; `inventory_grniclearing`) | `purchases.purchase_order` | — | Dr GRNI / Cr the bill line's account, up to the value received **and** billed; the opposite when a bill is voided or a receipt reversed | AP | the PO |
| Receipt — bill without a PO (tracked line) | `purchases.bill` | + | Dr Inventory / Cr the bill line's account (the bill debited it: net effect Dr Inventory, Cr AP); none when the line is coded to Inventory | AP | the bill |
| Issue — invoice revision (D-03a / D-03b) | `sales.invoice_revision` | − | Dr COGS / Cr Inventory | AR | the revision |
| Issue reversal — superseded revision, void | `sales.invoice_revision` | + | C-02 reversal of the revision's COGS journal (Dr Inventory / Cr COGS), on that journal's date (revision) or the void date | AR | the revision |
| Issue (return) — credit note line returned to stock | `sales.credit_note` | + | Dr Inventory / Cr COGS at the cost the credited invoice issued it at | AR | the credit note |
| Adjustment + | `inventory.adjustment` | + | Dr Inventory / Cr the reason's account | GL | the adjustment |
| Adjustment − | `inventory.adjustment` | − | Dr the reason's account / Cr Inventory | GL | the adjustment |
| Transfer out / in (pair) | `inventory.transfer` | − / + | none (both locations post to one inventory account); value travels at the source's cost | GL | — |
| Reversal of an adjustment / transfer | the document | opposite | C-02 reversal of the document's journal (none for a transfer) | GL | the document |

Reason accounts (`inventory_adjustmentreason`): count, damage, expiry, write-down, other →
*Inventory adjustments* (5040, else COGS); opening stock → *Conversion balances suspense* (2900,
opening balances, C-05). The tie-out `manage.py tieout_inventory` and the exceptions rule
`INVENTORY_GL_MISMATCH` check GL Inventory per account = Σ `total_cost` (H-04-T17). The tie-out
`manage.py tieout_stocklevels` checks the quantity cache: every `inventory_stocklevel.qty_on_hand`
= Σ `base_qty` of its item × location, a missing level row with movements counting as a
difference (H-03-T13; CI release gate with an injected-drift canary).

### `inventory_adjustmentreason` — Adjustment reason {#inventory-adjustmentreason}

Why stock is adjusted (H-04-T04). `OrgOwnedModel` and `AuditedModel`; row-level security. The six
system reasons are seeded (unaudited) on first Inventory activation and on first use.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code` | varchar(32) | no | `count`, `damage`, `expiry`, `write_down`, `opening`, `other` or the organisation's own; snake_case, unique per organisation |
| `name` | varchar(80) | no | English name; system reasons are shown translated |
| `account_id` | bigint | yes | The account adjustments post against → `ledger_account`; empty: the code's default |
| `is_system`, `is_active` | boolean | no | Seeded reason; offered in the picker |
| `position` | smallint | no | Picker order |

### `inventory_stockadjustment`, `inventory_stocktransfer` — Stock documents {#inventory-stockdocuments}

Adjustments and transfers (H-04-T03). `OrgOwnedModel` and `AuditedModel`; row-level security.
Status `draft` → `posted` → `reversed` (never edited once posted).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `number` | varchar(20) | no | Empty on drafts; `ADJ-0001` / `TRF-0001` when posted (gap-free; unique per organisation) |
| `date`, `reference`, `notes` | — | — | Document date, reference, notes |
| `status` | varchar(10) | no | `draft`, `posted`, `reversed`; a posted document has a number and `posted_at` (check) |
| `posted_at`, `posted_by_id`, `reversed_at`, `reversed_by_id`, `reversal_reason`, `reversal_date` | — | yes | Who posted / reversed it, when, why |
| `version` | integer | no | Bumped on every saved change (editor's optimistic check) |
| `location_id`, `reason_id`, `journal_entry_id`, `reversal_entry_id` | bigint | — | Adjustment: location, reason (required to post), its journal and its reversal's |
| `from_location_id`, `to_location_id` | bigint | no | Transfer: two different locations (check `inventory_transfer_locations_differ`) |

Lines (`inventory_stockadjustmentline`, `inventory_stocktransferline`): `item_id`, `entered_unit_id`,
`quantity` (as typed; signed on adjustments, > 0 on transfers), `base_qty` (H-02 conversion),
`unit_cost` (adjustments, per base unit, optional), `description`, `position`. Audit actions:
`inventory.stockadjustment.created` / `.updated` / `.posted` / `.reversed` (same for
`inventory.stocktransfer`).

### `inventory_grniclearing` — GRNI clearing {#inventory-grniclearing}

The value moved from Goods received not invoiced to the bill line's account for a PO line
(H-04-T06): `po_line_id`, `bill_line_id`, `account_id` (cleared to), `date`, `qty`, `amount`
(negative = given back), `journal_entry_id`. Append-only (pgtrigger). The cleared value of a line
is Σ `amount`.

### `inventory_creditnotereturn` — Credit-note return {#inventory-creditnotereturn}

A credit-note line whose goods come back into stock (H-04-T10): `line_id` (one-to-one →
`sales_creditnoteline`) and `location_id`. Approving the credit note records the return as a
negative issue.

### Costing (H-05) {#inventory-costing}

Design: [ADR-0011](../adr/0011-inventory-costing-model.md); guide
[Inventory costing](../user-guide/inventory-costing.md).

- `inventory_stockmovement` gains `cost_basis` (`document` — default and every movement recorded
  before H-05, `costing`, `reversal`, `transfer`, `correction`, `landed_cost`) and `adjusts_id`
  (the movement a revaluation belongs to); type `revaluation` = value only (quantity 0, unit
  cost 0 — database checks). Corrections have source `inventory.cost_correction` (source id: the
  corrected movement), landed costs `inventory.landed_cost` (the allocation).
- `inventory_costingsettings` — audited, dated history: `method` (`average` / `fifo`),
  `per_location`, `effective_from` (unique per organisation); the latest row on or before a date
  is in force (none: moving average, organisation-wide).
- `inventory_itemcost` — cache of the cost state per item and scope (`location_id` empty =
  organisation-wide): `method`, `regime_start`, `quantity`, `value` (the valuation), `avg_cost`,
  `last_cost`, `backorders` (JSON). Rebuilt from movements when missing or stale.
- `inventory_costlayer` — FIFO layers: `receipt_movement_id` (empty: opening / value-only),
  `date`, `sequence`, `qty_in`, `qty_remaining`, `unit_cost`, `value_remaining`.
- `inventory_landedcostallocation` — audited: `bill_line_id`, `basis` (`value` / `quantity` /
  `weight`), `amount` (base currency), `date`, `status` (`applied` / `reversed`, one applied per
  bill line), `journal_entry_id`, `reversal_entry_id`; lines
  `inventory_landedcostallocationline`: `receipt_id`, `weight`, `basis_value`, `amount` =
  `on_hand_amount` + `sold_amount` (check), `on_hand_qty`, `revaluation_id`.

Posting map additions: correction Dr/Cr Inventory vs the corrected movement's contra (COGS; the
reason's account for adjustments; none for transfers), dated on the movement's date or the first
open date; landed cost Dr Inventory (on hand) + Dr COGS (sold) / Cr the bill line's account
(AP lock).

### Batches and serial numbers (H-06) {#inventory-tracking}

Guide: [Batches, serial numbers and expiry](../user-guide/batches-and-serial-numbers.md).
Organisation-owned tables with row-level security; written with the stock movements by
`numo9.inventory.tracking.TrackingSession` (in `MovementService`'s transaction).

- `items_item.tracking_mode` — `none` (default), `batch`, `serial`; only tracked stock
  (`items_item_tracking_mode_valid`); can't change once the item has stock movements
  (409 `inventory.item.tracking_locked`).
- `inventory_batch` — `item_id`, `number` (unique per organisation and item
  `inventory_batch_item_number`, not blank), `mfg_date`, `expiry_date` (not before the
  manufacture date, `inventory_batch_expiry_after_mfg`), `alerted_state` / `alerted_for` (the
  expiry alert last sent: `expiring` / `expired` and the expiry date it was for). Index
  `(organisation, item, expiry_date)`.
- `inventory_batchlevel` — `batch_id`, `item_id`, `location_id`, `qty` (base unit); one per batch
  and location; never negative (`inventory_batchlevel_qty_not_negative`).
- `inventory_serialnumber` — `item_id`, `number` (unique per organisation and item
  `inventory_serial_item_number` — the same number on two items is allowed), `status`
  (`in_stock`, `issued`, `scrapped`), `location_id` (set exactly while in stock:
  `inventory_serial_location_when_in_stock` — a serial is in one location only),
  `last_movement_id`. Index `(organisation, item, status, location)`. Rows are read FOR UPDATE
  before a movement checks them (no double issue).
- `inventory_stockmovementbatch` — `movement_id`, `batch_id`, signed `qty` (unique per movement
  and batch); `inventory_stockmovementserial` — `movement_id`, `serial_id` (unique). Both
  append-only (database trigger), indexed by batch / serial for traceability.
- `inventory_linetracking` — `source_type`, `source_line_id` (unique per organisation),
  `tracking` (JSON `{"batches": [{"number", "qty", "mfg_date", "expiry_date"}], "serials":
  [...]}`): the batches / serials chosen ahead for a goods-receipt, bill, invoice or credit-note
  line; used once and removed when the line's movement is recorded.
- `inventory_stockadjustmentline.tracking`, `inventory_stocktransferline.tracking` — the same
  JSON on stock document lines.
- `inventory_trackingsettings` — audited, one per organisation: `expired_policy` (`warn` default
  / `block`: issuing an expired batch), `expiry_alert_days` (default 30, at most 365).

### Reorder, low-stock alerts and stock takes (H-07) {#inventory-reorder}

Guide: [Reorder points, suggestions and stock takes](../user-guide/reorder-and-stock-takes.md).
Assumptions (EOQ fallback, MOQ multiples, on order at the default location, SoD default):
`docs/specs/inventory-reorder.md`. Organisation-owned tables with row-level security.

- `inventory_reorderrule` — audited: `item_id` (tracked items only), `location_id`,
  `reorder_point`, `reorder_qty`, `max_level` (nullable), `use_eoq`, `alert_on` (`on_hand`
  default / `available` = on hand − reserved); quantities in the base unit, Decimal(24, 6). One
  live rule per item × location (`inventory_reorderrule_item_location`, soft-deleted rules don't
  count); quantities ≥ 0 and the max level not below the reorder point (database checks). A
  reorder point of 0 means no alerts and no suggestions.
- `inventory_lowstockalert` — system rows: `item_id`, `location_id`, `rule_id`, `status`
  (`open` / `resolved`, `resolved_at` in step), `qty` and `reorder_point` when opened, `basis`,
  `opened_at`, `notified_at` (named by the nightly digest). **One open alert per item × location**
  (`inventory_lowstock_one_open`). Opened / resolved by `numo9.inventory.reorder.evaluate` once each
  stock change commits (stock-level observer, `transaction.on_commit`) and nightly
  (`numo9.inventory.low_stock_alerts`, 07:37 UTC: re-evaluation + one digest notification
  `inventory.stock.low` per organisation).
- `inventory_trackingsettings.stock_take_separate_approver` — default true: the person who
  submitted a stock take or counted a line can't approve it (403 `inventory.stocktake.same_person`).
- `inventory_stocktake` — audited: `number` (`ST-0001` from the start, unique per organisation),
  `location_id`, `status` (`draft` → `counting` → `submitted` → `approved`, or `cancelled`),
  `blind` (default true: system quantities hidden until submitted), `notes`, `started_at` / `_by`
  (the snapshot), `submitted_at` / `_by`, `approved_at` / `_by`, `cancelled_at`,
  `adjustment_id` (the posted "count" `inventory_stockadjustment`, none without variances),
  `version`. Checks: started ⇒ numbered and dated; approved ⇒ approval time.
- `inventory_stocktakeline` — `stock_take_id`, `position`, `item_id`, `batch_id` or `serial_id`
  (never both), `snapshot_qty` (system quantity at the start), `counted_qty` (≥ 0) /
  `counted_by_id` / `counted_at`, and from submission `moved_qty` (movements at the location
  created after the start), `expected_qty` (= snapshot + moved), `variance` (= counted −
  expected). One per stock take × item × batch × serial (`NULLS NOT DISTINCT`).

Reports (K-01, category `inventory`, feature `inventory.items.read`, not book-specific — the
header names no book or basis): `inventory_valuation` (as at; group by item / category / location;
total, **GL inventory balance** and **difference** footer — an `error` alert when not 0.00),
`stock_movement_summary`, `stock_movement_detail`, `stock_aging` (0–30 / 31–90 / 91–180 /
181–365 / > 365 days, FIFO layers or receipt dates). The items API's `low_stock` is the number of
open alerts of the item.

Inventory analytics (H-09, H-10; definitions in `docs/analytics/metrics.md`):

- `inventory_salesitemfact` — derived rows written only by `numo9.inventory.analytics_facts`
  (never edited by people): `date`, `kind` (`invoice` — a line of the current invoice revision;
  `void` — the same negated on the void date; `credit_note` — negative; `cost_adjustment` — a cost
  correction of a sales movement, COGS only: quantity and revenue 0, checked), `item_id`,
  `location_id` (tracked items), `customer_id`, `category_id`, `price_list_id` (the customer's),
  `item_type` (at build time), `qty_base` (base unit, 6 dp), `revenue_base` and `cogs_base`
  (base currency, 2 dp), `document_type` (`sales.invoice` / `sales.credit_note`), `document_id`,
  `revision_id`, `line_id` (public ids) and `document_number`. **Hash-partitioned by
  organisation** (16 partitions `inventory_salesitemfact_p00` … `p15`, primary key
  `(organisation_id, id)` from `inventory_salesitemfact_id_seq`), forced RLS on the parent and
  every partition; indexes for the rankings (`organisation, date, item` including the figures),
  the item tab / drill (`organisation, item, date`) and the per-document rebuild.
- `inventory_salesfactstate` — one per organisation (unique): `built_at` (the last full rebuild —
  nightly job `numo9.inventory.rebuild_sales_facts` or Refresh — the "as of" stamp), `updated_at`
  (the last incremental update by a document), `rows`, `duration_ms`. Forced RLS.
- `inventory_analyticssettings` — audited, one live row per organisation (made on the first change):
  `abc_a` (class A share of revenue, %, default 80), `abc_b` (class B, default 15); C is the rest.
  Check: A > 0, B ≥ 0, A + B < 100. H-10 movement classes: `dead_days` (no sale for that many days
  while stock is on hand, default 180), `slow_cover_days` (cover above, 180), `fast_cover_days`
  (cover at most, 30), `window` (default analysis window: 30 / 90 / 180 / 365, 90),
  `exclude_stockouts` (default off). Check: 1 … 3650 days, fast < slow, window one of the four.
  H-12 price guard rail: `min_margin_pct` (minimum projected contribution margin %, default 0;
  check −100 < value < 100). Forced RLS.
- `inventory_stockdailysnapshot` (H-10) — derived rows written only by `numo9.inventory.snapshots`
  (nightly job `numo9.inventory.stock_snapshots`, on demand for an analysis window, command
  `backfill_stock_snapshots`): `date`, `item_id`, `location_id`, `qty` (closing on hand in the base
  unit, 6 dp) and `value` (base currency, 2 dp) = Σ of the stock movements dated on or before the
  date (the as-of on hand and the valuation). Sparse: no row when quantity and value are 0. Primary
  key `(organisation_id, date, item_id, location_id)`; no public id, creator, timestamps or soft
  delete. **Range-partitioned by month on `date`** (`inventory_stockdailysnapshot_pYYYYMMDD`
  plus `inventory_stockdailysnapshot_default`, ADR-0005 layout; months created before rows are
  written, kept 3 months ahead nightly), forced RLS on the parent and every partition. Retention:
  daily rows for 3 years, month-end rows only beyond.
- `inventory_snapshotstate` — one per organisation (unique): `first_date` … `last_date` (the
  snapshots are complete over that range; check first ≤ last), `dirty_from` (earliest date
  changed by a stock movement since the last build, set in the movement's transaction),
  `built_at`, `rows`, `duration_ms`. Forced RLS.

### EOQ parameters and settings (H-11) {#inventory-eoq}

The EOQ reorder engine's inputs (H-11-T07); formulas come from the
[Formula Registry](#formulas). Organisation-owned tables with row-level security, both audited.

- `inventory_eoqparameters` — `item_id` (tracked items only), `location_id` (nullable: every
  location; a location's own row wins); `annual_demand` D (units/year) with `demand_source`
  (`manual` / `derived` from H-10 velocity × 365), `demand_sigma` σ of daily demand (units/day),
  `ordering_cost` S (CAD/order), `holding_mode` (`amount` CAD/unit/year or `percent` of the unit
  cost a year, default `percent`) with `holding_cost` H — Decimal(18, 4), all nullable (empty =
  the organisation default; no D = no suggestion), ≥ 0 by database check and H > 0 by
  validation (`inventory.eoq.holding_zero`); `service_level` % (50 – 99.99), `safety_stock`
  (typed, base unit, Decimal(24, 6)), `lead_time_days` (≤ 730; empty = preferred supplier's, else
  the default); `derived_at`, `derivation` (JSON: window, velocity, σ, cost — not in the audit
  diff). One live row per item × location, an empty location counting once
  (`inventory_eoqparameters_item_location`, NULLS NOT DISTINCT).
- `inventory_eoqsettings` — one per organisation (`inventory_eoqsettings_one_per_org`):
  `default_lead_time_days` (14), `default_service_level` (95 %), `default_ordering_cost`
  (nullable), `default_holding_pct` (25 % of unit cost a year, > 0), `derive_window` (90 / 180 /
  365 days, default 365), `auto_draft` (draft POs from suggestions nightly, never submitted;
  default off), `digest_enabled` (weekly reorder digest, default on), `last_digest_on` (date
  the weekly digest last ran — once per ISO week, H-11-T16).
Margins & price optimisation (H-12; guide in `docs/user-guide/pricing.md`):

- `inventory_variablecostrule` — audited, soft-deleted: `scope` (`item` / `category` /
  `organisation`) with `item_id` or `category_id` (check: exactly the scope's target), `kind`
  (`freight_out`, `commission`, `payment_processing`, `packaging`, `other`), `name`, `basis`
  (`amount` per unit in base currency, `pct_revenue`, `pct_cost` — % of COGS), `value` (≥ 0; ≤ 100
  for a percentage), optional `account_id` (expense account, informational), `effective_from` …
  `effective_to` (inclusive, open end). Live rules of the same kind and scope target never overlap
  in time (`clean`). For each kind the most specific rule in force on a sale's date wins (item ›
  nearest category › organisation). Forced RLS.
- `inventory_pricescenario` — audited, soft-deleted: `name`, `status` (`draft` / `applied` /
  `discarded`), `source` (`manual` / `markdown` — from Movement & cover), `baseline_from` …
  `baseline_to` (check: ordered), `price_list_id` (where current prices come from) and its
  `currency`, `notes`, `projected_on` + `totals` (cache of the last projection, not audited),
  `applied_price_list_id`, `applied_from`, `applied_at`, `applied_by_id` (check: an applied scenario
  names its list and date). Forced RLS.
- `inventory_pricescenarioline` — one per scenario × item (unique): `current_price`, `change_type`
  (`pct`, `amount`, `target_margin`, `target_price`), `change_value`, `elasticity` (% volume change
  per 1 % price change, −50 … 50, default 0), `rounding` (`none`, `99`, `95`, `05`, `whole`),
  `expected_units` (manual units for an item without baseline sales), baseline `units`,
  `revenue`, `cogs`, `variable_costs`, `cm`, `unit_cost` (landed), projected `price`, `units`
  (check ≥ 0), `revenue`, `cogs`, `variable_costs`, `cm`, `warnings` (guard rails). Forced RLS.

## Finance (`finance`) {#finance}

Design: [ADR-0010 loan engine](../adr/0010-loan-engine.md) (FN-01, the plan's "ADR-007"); user
guide [Loans](../user-guide/loans.md). Every table is a business record: `OrgOwnedModel`
(organisation, public id, created by/at, updated at, soft delete), `AuditedModel` (field diffs;
`?scope=finance` in the audit viewer) and forced row-level security.

### `finance_loan` — Loan {#finance-loan}

One financing arrangement (FN-01-T03). Terms are editable only while `status` is `draft`
(`finance.loan.terms_locked`); after that they change through events (FN-02).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `type` | varchar(20) | no | `vehicle`, `equipment`, `term`, `line_of_credit`, `shareholder`, `lease_financing`, `mortgage` |
| `direction` | varchar(10) | no | `borrowed` (a liability) or `lent` (a receivable) |
| `contact_id` | bigint → `contacts_contact` | yes | Lender (borrowed) or borrower (lent) |
| `reference` | varchar(60) | no | Contract or loan number (blank allowed); exact key in the global search |
| `name` | varchar(120) | no | Optional label; default "<type> — <contact>" |
| `currency` | varchar(3) | no | ISO 4217, default `CAD`; another currency waits for R-02 to post |
| `principal` | numeric(18, 2) | no | Above zero (`finance_loan_principal_positive`); a revolving line's credit limit |
| `nominal_annual_rate` | numeric(7, 4) | no | Nominal annual **percentage** (6.9900 = 6.99 %), ≥ 0; the engine uses ÷ 100 |
| `rate_type` | varchar(10) | no | `fixed` or `variable` |
| `compounding` | varchar(12) | no | `monthly` (12), `semi_annual` (2), `annual` (1), `daily` (365), `simple` |
| `payment_frequency` | varchar(12) | no | `weekly` (52), `bi_weekly` (26), `semi_monthly` (24: 15th and last day), `monthly` (12), `quarterly` (4), `annual` (1) |
| `term_months` | smallint | yes | Contract (renewal) term, ≥ 1; empty for a revolving line or a demand loan |
| `amortisation_months` | smallint | yes | Amortization when longer than the term; empty = the term |
| `payment_type` | varchar(16) | no | `blended`, `fixed_principal`, `interest_only`, `custom` |
| `payment_amount` | numeric(18, 2) | yes | The lender's stated payment (`custom`) |
| `balloon_amount` | numeric(18, 2) | yes | ≥ 0 and below the principal (`finance_loan_balloon_below_principal`) |
| `disbursement_date`, `first_payment_date` | date | yes | Disbursement on or before the first payment (`finance_loan_disbursed_before_first_payment`) |
| `roll_to_business_day` | boolean | no | Payment dates move to the next business day |
| `rate_change_basis` | varchar(16) | no | `next_period` or `split_by_days` (ADR-0010 §4) |
| `is_revolving`, `daily_balance_basis` | boolean | no | Revolving line of credit (draws / repayments); interest on the end-of-day balance (actual/365) |
| `security_note` | text | no | Security / collateral |
| `loan_account_id`, `interest_account_id`, `accrued_interest_account_id`, `bank_account_id` | bigint → `ledger_account` | yes | Ledger links (FN-01-T06 provisioner) |
| `status` | varchar(12) | no | `draft` → `active` → `paid_off` / `refinanced` / `written_off` |
| `status_changed_at`, `status_reason` | timestamptz, varchar(500) | yes / no | Last status change and its reason |
| `archived_at` | timestamptz | yes | Archived (only when nothing is owed) |
| `disbursement_entry_id` | bigint → `ledger_journalentry` | yes | The one posted or linked disbursement; one loan per entry (`finance_loan_one_loan_per_disbursement`) |
| `disbursement_linked` | boolean | no | The entry was linked (nothing posted by Numo9) |
| `disbursement_account_id` | bigint → `ledger_account` | yes | Where the money went (bank, dealer / clearing) |
| `is_existing`, `opening_balance`, `opening_balance_date`, `next_payment_date`, `remaining_payments` | — | — | An existing loan entered mid-life (FN-01-T08); `opening_balance` > 0 |
| `opening_source` | varchar(12) | no | `conversion`, `posted` or `linked` (blank: not an existing loan) |
| `opening_entry_id` | bigint → `ledger_journalentry` | yes | The posted / linked / correcting opening entry |
| `financed_asset_ref` | uuid | yes | Placeholder for the I-01 asset's public id (refused until Fixed assets is installed; becomes a FK then) |
| `posting_mode` | varchar(12) | no | How its payments post (FN-03-T05): `auto`, `bank_match` (default), `manual` (`finance_loan_posting_mode_valid`) — a setting, not a term |
| `overdue_grace_days` | smallint | no | Days after a payment's date before it is overdue (FN-03-T09), default 5 |
| `late_fee_amount` | numeric(18, 2) | yes | Late fee added to an overdue payment when it posts; ≥ 0 (`finance_loan_late_fee_not_negative`) |

Indexes: `(organisation, status)`, `(organisation, reference)`. Audit actions besides the field
diffs: `finance.loan.accounts_provisioned`, `.disbursed`, `.opened`, `.drawn`, `.repaid`,
`.status_changed`, `.archived`, `.restored`. Documents (contract) are A-06 attachments with
record type `finance.Loan`.

### `finance_loanratechange` — Loan rate change {#finance-loanratechange}

A new rate from a date (FN-01-T04): `loan_id`, `effective_date`, `new_rate` (percentage, ≥ 0),
`reason` (required). One per loan and day among live rows (`finance_rate_change_one_per_day`);
not before the loan started.

### `finance_loanfee` — Loan fee {#finance-loanfee}

A fee of the loan (FN-01-T04): `loan_id`, `description` (required), `amount` (> 0), `date`,
`treatment` — `capitalise` (added to the amount financed) or `expense` (charged on its date).

### `finance_loanevent` — Line of credit draw or repayment {#finance-loanevent}

FN-01-T09: `loan_id`, `kind` (`draw` / `repayment`), `date`, `amount` (> 0), `account_id` (the
bank account), `memo`, `entry_id` (its posted journal). A draw raises the balance owed (Dr bank /
Cr loan), a repayment lowers it; draws stay within the limit, repayments within the balance.

### `finance_loanscheduleversion` — Loan schedule version {#finance-loanscheduleversion}

One amortisation schedule of a loan (FN-02-T03, ADR-0010 §5). The first calculation and every
recalculation (rate change, extra payment, payment holiday, restructure) is a new version; the
creation is audited (`finance.loanscheduleversion.created`, with the reason).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `loan_id` | bigint → `finance_loan` | no | `PROTECT` |
| `version` | integer ≥ 1 | no | 1, 2, … per loan; unique per loan (`finance_schedule_version_unique`, `finance_schedule_version_positive`) |
| `reason` | varchar(500) | no | Why this version exists; not empty (`finance_schedule_version_reason`) |
| `active` | boolean | no | The schedule in force; exactly one active version per loan (`finance_schedule_one_active`, partial unique) |
| `created_by_id`, `created_at` | — | — | Who calculated it and when (as every `OrgOwnedModel`) |

### `finance_loanscheduleline` — Loan schedule line {#finance-loanscheduleline}

One payment of a schedule version (FN-02-T03). `OrgOwnedModel` without public id, creator or soft
delete (the version's are used); not audited line by line; row-level security on the parent and
every partition. **Hash-partitioned by organisation** into 16 partitions
(`finance_loanscheduleline_p00` … `p15`, `numo9.finance.partitions`, as `ledger_journalline`):
primary key `(organisation_id, id)`. **Posted lines are immutable**: the model refuses
(`finance.schedule.line_posted`) and the trigger `finance_loanscheduleline_posted_immutable`
refuses `UPDATE` / `DELETE` of a posted row; scheduled → posted is allowed.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `organisation_id` | bigint → `tenancy_organisation` | no | The version's organisation; partition and RLS key |
| `id` | bigint | no | From `finance_loanscheduleline_id_seq` (owned by the column) |
| `version_id` | bigint → `finance_loanscheduleversion` | no | `PROTECT` |
| `n` | smallint ≥ 1 | no | Payment number; unique per version (`finance_schedule_line_n_unique`, with the organisation) |
| `due` | date | no | Contractual payment date |
| `date` | date | no | Payment date: `due` rolled forward to a business day when the loan says so; never before `due` (`finance_schedule_line_date_on_or_after_due`) |
| `opening`, `payment`, `interest`, `principal`, `closing`, `cumulative_interest` | numeric(18, 2) | no | The engine's amounts, half-up to the cent per line; payment and interest ≥ 0 (`finance_schedule_line_amounts_not_negative`) |
| `extra` | numeric(18, 2) | no | The extra / early repayment paid with this payment (part of `payment`, all principal); 0 for a regular payment (FN-02-T14, default 0) |
| `status` | varchar(10) | no | `scheduled`, `posted`, `skipped` (`finance_schedule_line_status_valid`) |
| `posted_journal_id` | bigint → `ledger_journalentry` | yes | The journal the payment posted as (FN-03); set exactly when `status` is `posted` (`finance_schedule_line_journal_when_posted`); `PROTECT` |

Partial index `(organisation, posted_journal)` where a journal is set
(`finance_schedule_line_jnl_idx`).

A recalculation (FN-02-T10, `numo9.finance.schedules.commit`) copies the lines of the active
version dated before the event and every posted line — every column, status and journal included
— into the new version, and regenerates only the later lines.

### `finance_loanscheduleevent` — Loan schedule event {#finance-loanscheduleevent}

A recalculation event (FN-02-T10, ADR-0010 §4–§5): what changed, from which payment and the
version it created. `AuditedModel` + `OrgOwnedModel` (record type `finance.LoanScheduleEvent`),
row-level security. The engine replays every event of a loan, in date order, at its recorded
payment number whenever it regenerates the lines after the kept ones.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `loan_id` | bigint → `finance_loan` | no | `PROTECT` |
| `version_id` | bigint → `finance_loanscheduleversion` | no | The version the event created; `PROTECT` |
| `kind` | varchar(20) | no | `rate_change`, `extra_payment`, `payment_holiday`, `restructure` (`finance_schedule_event_kind_valid`) |
| `date` | date | no | When it takes effect |
| `from_n` | smallint ≥ 1 | no | The first payment it changes, fixed when recorded — never a kept (posted or earlier) payment (`finance_schedule_event_from_positive`) |
| `amount` | numeric(18, 2) | yes | Extra payment amount, > 0 (`finance_schedule_event_amount_positive`) |
| `recurring`, `until` | boolean, date | no / yes | Extra paid with every payment from `from_n`, optionally up to `until` |
| `payments` | smallint | yes | Payments skipped (holiday) or remaining payments (restructure) |
| `new_rate` | numeric(7, 4) | yes | New nominal annual rate in % (rate change, restructure) |
| `payment_type`, `payment_amount` | varchar(20), numeric(18, 2) | yes | Restructure: new payment type / the lender's payment |
| `rate_change_id` | bigint → `finance_loanratechange` | yes | The loan timeline's rate change of a `rate_change` event |
| `reason` | varchar(500) | no | Why; not empty (`finance_schedule_event_reason`) |

### `finance_loanposting` — Loan posting {#finance-loanposting}

One automatic posting of a loan and its state (FN-03-T03, ADR-0010 §6). `AuditedModel` +
`OrgOwnedModel` (record type `finance.LoanPosting`), row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `loan_id` | bigint → `finance_loan` | no | `PROTECT` |
| `kind` | varchar(20) | no | `payment`, `accrual`, `statement_interest` (`finance_posting_kind_valid`) |
| `status` | varchar(10) | no | `posted`, `held` (lock date / closed period, never moved), `overdue` (`finance_posting_status_valid`) |
| `source` | varchar(12) | no | `scheduler`, `manual`, `bank_match`, `statement` |
| `idempotency_key` | varchar(160) | no | Unique per organisation (`finance_posting_key_unique`): `loan:<loan>:v<version>:n<n>`, `loan:<loan>:accrual:<date>`, `loan:<loan>:statement:<date>` |
| `version_id`, `n` | bigint → `finance_loanscheduleversion`, smallint | yes | The schedule line posted; one payment row per loan and `n` (`finance_posting_one_per_payment`, payments only); a payment has `n` (`finance_posting_payment_has_n`) |
| `date` | date | no | Posting date (the payment date, the bank line's date, the period end) |
| `payment`, `principal`, `interest`, `extra`, `fee`, `variance` | numeric(18, 2) | no | The split; `variance` signed (+ more paid than scheduled) |
| `variance_account_id` | bigint → `ledger_account` | yes | Where a variance went |
| `entry_id` | bigint → `ledger_journalentry` | yes | Set exactly when posted (`finance_posting_entry_when_posted`) |
| `hold_code`, `hold_message` | varchar(60), varchar(500) | no | A held posting's lock / period code and message |
| `notified_at` | timestamptz | yes | When the accountants were told (held, overdue) |
| `period_start`, `period_end`, `reverse_on` | date | yes | Accrual period end and reversal date; statement period |
| `calculated_interest` | numeric(18, 2) | yes | Line of credit: Numo9's calculation beside the statement's amount |
| `statement_line_id`, `bank_transaction_id` | bigint → `banking_statementline`, `banking_banktransaction` | yes | The bank line it was matched to (never suggested again) |

Indexes: `(loan, kind, status)`, `(organisation, status, date)`. Audit actions on the loan:
`finance.loan.payment_posted`, `.payment_held`, `.payment_overdue`, `.interest_accrued`,
`.bank_match_confirmed`, `.statement_interest_posted`.

### `finance_financesettings` — Finance settings {#finance-financesettings}

The organisation's Finance settings (FN-03-T06), one per organisation
(`finance_settings_one_per_org`). `AuditedModel` + `OrgOwnedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `accrue_loan_interest` | boolean | no | Post the month-end accrual of loan interest (default on) |
| `auto_interest_run` | boolean | no | FN-04-T07: charge late interest to customers on the 1st of each month (default off) |
| `discount_received_account_id`, `discount_allowed_account_id` | bigint → `ledger_account` | yes | FN-04-T11: where early-payment discounts post (E-07 too); empty = the E-07 system accounts; `PROTECT` |
| `interest_income_account_id`, `interest_expense_account_id`, `penalty_account_id` | bigint → `ledger_account` | yes | FN-04-T11: where late interest charged / paid and not-deductible penalties post; empty = the chart's interest income / expense account; `PROTECT` |

### `finance_supplierinterest` — Supplier interest {#finance-supplierinterest}

Late interest a supplier charges (FN-04-T08), posted by an ordinary bill (Dr interest expense or
the penalty account / Cr AP) and kept so it is never recorded twice. `AuditedModel` +
`OrgOwnedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `contact_id` | bigint → `contacts_contact` | no | The supplier; `PROTECT` |
| `source` | varchar(10) | no | `statement` (a supplier-statement line) or `accrual` (per the supplier's terms) (`finance_supplier_interest_source_valid`) |
| `date`, `currency`, `amount` | date, char(3), numeric(18, 2) | no | Amount > 0 (`finance_supplier_interest_positive`) |
| `non_deductible` | boolean | no | A penalty, not deductible: posts to the penalty account, listed for the K-07 tax adjustment |
| `bill_id` | bigint → `purchases_bill` | no | The interest bill that posts it; `PROTECT` |
| `statement_line_id` | bigint → `contacts_supplierstatementline` | yes | Source `statement`: once per line (`finance_supplier_interest_line_once`) |
| `for_bill_id`, `start`, `end`, `days` | bigint → `purchases_bill`, date, date, integer | yes | Source `accrual`: the overdue bill and the days charged, once per bill and end (`finance_supplier_interest_accrual_once`); the fields of each source are required by `finance_supplier_interest_source_fields` |

### `finance_lenderstatement` / `finance_lenderstatementline` — Lender statement {#finance-lenderstatement}

A lender's statement of a loan and its rows (FN-03-T11, EXTRA X8), compared with the schedule; nothing
posts from it. Both `OrgOwnedModel` with row-level security; the statement is audited.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `loan_id` | bigint → `finance_loan` | no | `PROTECT` |
| `source` | varchar(10) | no | `csv`, `xlsx`, `manual` (`finance_lender_statement_source_valid`) |
| `file_name`, `statement_date` | varchar(255), date | no | The file and the last row's date |
| `reviewed_at`, `reviewed_by_id` | timestamptz, bigint → `accounts_user` | yes | Marked reviewed |
| line: `statement_id`, `row`, `date` | bigint, integer, date | no | One per row (`finance_lender_statement_row_unique`) |
| line: `payment`, `interest`, `principal`, `balance` | numeric(18, 2) | yes | The lender's figures (empty = not on the statement) |

## Formula Registry (`formulas`) {#formulas}

Design: [ADR-0014 Formula Registry](../adr/0014-formula-registry.md) (H-11, the plan's "ADR-006").
A **platform model** (allow-listed in `tenancy.checks`): platform and practice versions belong to
no organisation; read and written only through `numo9.formulas.services`.

### `formulas_formula` — Formula version {#formulas-formula}

One version of a formula (H-11-T02) for one owner. Approved and retired versions are immutable
(`formulas.immutable`); only a draft can be deleted.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `public_id` | uuid | no | Unique |
| `key` | varchar(100) | no | Dotted lower-case key (`inventory.eoq`, `kpi.inventory.dio`) |
| `scope` | varchar(12) | no | `platform`, `practice` or `organisation` |
| `organisation_id` | bigint → `tenancy_organisation` | yes | Owner when `scope = organisation`; `PROTECT` |
| `practice_id` | bigint → `tenancy_practice` | yes | Owner when `scope = practice`; exactly the owner of the scope (`formulas_formula_one_owner`); `PROTECT` |
| `version` | integer | no | 1, 2, 3… unique per key and owner (`formulas_formula_version_unique`, NULLs equal) |
| `name`, `description` | varchar(200), text | no | What the formula computes |
| `expression` | text | no | Safe expression (ADR-0014 §1), e.g. `sqrt(2*D*S/H)` |
| `inputs` | jsonb | no | Inputs schema: `[{"name", "label", "unit", "min", "max", "sample"}]` |
| `output_unit` | varchar(40) | no | Unit label of the result |
| `status` | varchar(10) | no | `draft`, `approved`, `retired` (`formulas_formula_status_valid`); at most one approved version per key, owner and `effective_from` (`formulas_formula_one_approved_per_date`) |
| `effective_from` | date | no | First calculation date the version applies to |
| `source_note`, `is_default` | text, boolean | no | Where it comes from; Numo9's seeded defaults say "Numo9 default — replace with client formula" |
| `created_by_id` | bigint → `accounts_user` | yes | Author (empty for seeded defaults) |
| `approved_by_id`, `approved_at` | bigint → `accounts_user`, timestamptz | yes | Approver (never the author) and when; `approved_at` set unless draft (`formulas_formula_approved_dated`) |
| `retired_at` | timestamptz | yes | Set when retired (`formulas_formula_retired_dated`) |
| `created_at`, `updated_at` | timestamptz | no | |

## Payroll — CRA tables (`payroll`) {#payroll}

Statutory payroll figures as versioned platform data (N-12, N-01; [ADR-0015](../adr/0015-payroll-constants-as-versioned-data.md),
[edition template](../payroll/edition-template.md)). Platform models (tenancy allow-list): the
same for every organisation, no organisation data.

### `payroll_payrolledition` — Payroll edition {#payroll-payrolledition}

One CRA / Revenu Québec publication ("T4127 July 2026") covering FED + the 13 provinces and
territories. `PlatformAudited` (platform audit log; payload and report excluded from diffs).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `public_id` | uuid | no | API id |
| `tax_year` | smallint | no | 2000–2999 (`payroll_edition_tax_year_range`); `effective_from` is in it |
| `name` | varchar(120) | no | Edition name |
| `effective_from`, `effective_until` | date | no / yes | In force from; until (exclusive) — the day a later edition takes over (`payroll_edition_dates_ordered`) |
| `status` | varchar(12) | no | `draft` → `validated` → `active` → `superseded` (`validated` → `draft` reopen); figures frozen from `validated`; in-force editions never edited; only drafts deleted |
| `source_name`, `source_format` | varchar(255), varchar(4) | no | Uploaded file; `xlsx`, `csv`, `json` |
| `checksum` | varchar(64) | no | SHA-256 of the file, unique (duplicate-upload guard) |
| `source_payload`, `metadata`, `validation_report` | jsonb | no | Parsed figures; source / confirmation ("as confirmed by client/CRA T4127") / `confirmed`; semantic-check problems |
| `uploaded_by_id`, `activated_by_id` | bigint → `accounts_user` | yes | Two-person rule: uploader ≠ activator |
| `validated_at`, `activated_at`, `superseded_at` | timestamptz | yes | Lifecycle stamps |

Constraint `payroll_edition_no_overlap`: GiST exclusion on `daterange(effective_from,
effective_until, '[)')` for `active` / `superseded` — exactly one edition in force per day. Audit
action `payroll.edition.activated` (meta: superseded editions).

### Edition figures {#payroll-figures}

Child tables keyed by `edition_id` (→ `payroll_payrolledition`, `CASCADE` — only drafts can be
deleted); written only while the edition is a draft; every row has a `note` (provenance).

| Table | Columns | Unique |
|---|---|---|
| `payroll_federalbracket` | `lower`, `upper` (null = last), `rate` (R, numeric(9, 6) 0–1), `constant` (K) | edition, lower |
| `payroll_provincialbracket` | `jurisdiction` (AB … YT), `lower`, `upper`, `rate` (V), `constant` (KP) | edition, jurisdiction, lower |
| `payroll_provincialconstant` | `jurisdiction`, `code` (`bpa`, `surtax_threshold_1` …), `value` numeric(16, 6) | edition, jurisdiction, code |
| `payroll_statutoryconstant` | `plan` (CPP, CPP2, EI, EI_QC, QPP, QPP2, QPIP), `code`, `value` ≥ 0 | edition, plan, code |
| `payroll_miscconstant` | `code` (`bpaf_max`, `cea`, `quebec_abatement` …), `value` | edition, code |
| `payroll_claimcode` | `jurisdiction` (FED or province), `code` 0–10, `claim_from`, `claim_to`, `tc` | edition, jurisdiction, code |

## Payroll — pay schedules and pay runs (`payroll`) {#payroll-runs}

N-02 (Phase 3; [Pay runs](../user-guide/pay-runs.md)). Organisation-owned tables with **forced
row-level security**; nothing is hard-deleted except a draft run's lines and items. Audit scope
`payroll` (`?scope=payroll`).

### `payroll_payschedule` — Pay schedule {#payroll-payschedule}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(100) | no | Unique per organisation with case ignored among live rows (`payroll_schedule_name_unique`) |
| `frequency` | varchar(16) | no | `weekly`, `biweekly`, `semi_monthly`, `monthly` |
| `periods_per_year` | smallint | no | Derived: 52 / 26 / 24 / 12 (T4127 P; `payroll_schedule_periods_match_frequency`) |
| `anchor_date` | date | no | First day of one period; semi-monthly 1st or 16th, monthly 1st–28th (DB checks) |
| `pay_date_offset_days` | smallint | no | Pay date = period end + offset, −7 … 31 (`payroll_schedule_offset_range`) |
| `holiday_rule` | varchar(10) | no | `previous` (default), `next`, `none` |
| `holiday_jurisdiction` | varchar(2) | no | Province whose statutory holidays count; empty = the organisation's |
| `active` | boolean | no | Inactive schedules take no new runs |

### `payroll_workerpay` — Worker pay {#payroll-workerpay}

How a worker is paid over time (the "Job & pay" data). Audited (raises show old → new).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `schedule_id` | bigint → `payroll_payschedule` | no | `PROTECT`; the schedule whose regular runs include the worker |
| `pay_basis` | varchar(8) | no | `salary` (needs `annual_salary`) or `hourly` (needs `hourly_rate`) — `payroll_workerpay_amount_for_basis` |
| `annual_salary`, `hourly_rate`, `hours_per_period` | numeric | yes | Amounts ≥ 0 |
| `effective_from`, `effective_to` | date | no / yes | Both included; rows of a worker never overlap (`payroll_workerpay_no_overlap`, GiST) |

### `payroll_payrun` — Pay run {#payroll-payrun}

Audited: creation and field edits by diff; every transition by its own event
(`payroll.payrun.calculated` / `submitted` / `routed` / `approved` / `sent_back` / `posted` /
`paid` / `voided` / `reversal_posted`, with the status change and meta) — workflow columns are
excluded from the diff.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `year`, `sequence` | smallint, integer | no | Number `2026-25` = pay-date year + sequence (`payroll_run_number_unique`) |
| `schedule_id` | bigint → `payroll_payschedule` | yes | Required for regular runs (`payroll_run_regular_has_schedule`) |
| `run_type` | varchar(12) | no | `regular`, `bonus`, `termination`, `correction`, `reversal` |
| `status` | varchar(12) | no | `draft` → `calculated` → `submitted` → `approved` → `posted` → `paid`; `voided` by a reversal |
| `tax_method` | varchar(10) | no | `periodic` or `bonus` (T4127 bonus method; N-04 reads it) |
| `period_start`, `period_end`, `pay_date` | date | no | End ≥ start (`payroll_run_period_window`); the journal is dated the pay date |
| `stale` | boolean | no | Edited after the last calculation: can't be submitted |
| `reverses_id` | bigint → `payroll_payrun` | yes | One-to-one; set exactly on reversal runs (`payroll_run_reversal_link`) |
| `gross`, `benefits`, `employee_deductions`, `employer_contributions`, `net` | numeric(18, 2) | no | Sums of the lines |
| `calculated_*`, `submitted_*`, `approved_*`, `posted_*`, `paid_at`, `voided_at` | timestamptz / → `accounts_user` | yes | Who and when per step; `approval_limit` = the approver's limit |
| `journal_id` | bigint → `ledger_journalentry` | yes | One-to-one, `PROTECT`; required when posted or paid (`payroll_run_posted_has_journal`) |
| `posting_key` | varchar(120) | no | Idempotency key, unique per organisation when set (`payroll_run_posting_key_unique`) |
| `note` | varchar(500) | no | Off-cycle / reversal reason |

Partial unique `payroll_run_one_regular_per_period`: one regular run per schedule and period among
live runs that aren't voided.

### `payroll_payrunline` — Pay-run line (one worker) {#payroll-payrunline}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `run_id` | bigint → `payroll_payrun` | no | `CASCADE`; one line per worker (`payroll_line_one_per_worker`) |
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `province`, `department_id`, `tracking` | varchar(2), bigint, jsonb | — | Snapshots: province of employment on the pay date; department and `{"department": code}` on the last day employed |
| `pay_basis`, `rate`, `hours` | varchar(8), numeric, numeric | — | From `payroll_workerpay` |
| `days_in_period`, `days_paid` | smallint | no | Calendar-day pro-rating; paid ≤ in period |
| `gross`, `benefits`, `employee_deductions`, `employer_contributions`, `net` | numeric(18, 2) | no | Sums of the items; net = gross − deductions + reimbursements |
| `bases` | jsonb | no | N-03-T08: taxable federal / provincial, pensionable, insurable, QPIP, vacationable bases and warnings, written at calculation |

### `payroll_payrunitem` — Pay-run item {#payroll-payrunitem}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `line_id` | bigint → `payroll_payrunline` | no | `CASCADE` |
| `kind` | varchar(16) | no | `earning`, `deduction`, `benefit` (non-cash, not posted), `statutory`, `employer`, `reimbursement` (N-03: paid with net pay, not gross) |
| `code` | varchar(40) | no | Stable key (`salary`, `hourly`, `cpp`, `ei`, `income_tax`, `cpp_employer`…); not empty |
| `item_type_id` | bigint → `payroll_payitemtype` | yes | N-03: the type (treatment, slip boxes); `PROTECT` |
| `source_id` | bigint → `payroll_workerpayitem` | yes | N-03: the pay item it was generated from; `PROTECT` |
| `quantity`, `rate`, `amount` | numeric | — / — / no | Amount signed (corrections may be negative) |
| `account_id` | bigint → `ledger_account` | yes | Explicit account: wins over the GL mapping |
| `manual` | boolean | no | Typed by a person: kept when the run is re-populated or recalculated |

### `payroll_payrunapproval` — Pay-run approval step {#payroll-payrunapproval}

Append-only: `action` (`submitted`, `approved`, `routed`, `sent_back`), `actor_id`, `amount`,
`limit`, `approvers` (jsonb `[{"id", "name", "limit"}]`), `reason`, `practice_id` (→
`tenancy_practice`, nullable, `PROTECT`: the practice the person acted for — N-10-T04).

### `payroll_payrollglmap` — Payroll GL mapping {#payroll-payrollglmap}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `purpose` | varchar(24) | no | `gross_wages`, `employer_contributions` (expense), `cpp_payable` … `deductions_payable` (liability), `net_pay_clearing` (liability or bank) |
| `department_id` | bigint → `people_department` | yes | Only for expense purposes (`payroll_glmap_department_for_expenses`) |
| `account_id` | bigint → `ledger_account` | no | `PROTECT` |

One row per purpose and department, and one default row per purpose, among live rows. Unmapped
liabilities fall back to the chart's system accounts; gross wages must be mapped.

## Payroll — earnings, deductions and benefits (`payroll`) {#payroll-items}

N-03 (Phase 3; [Earnings, deductions and benefits](../user-guide/pay-items.md),
[treatment table](../payroll/pay-item-treatment.md)). Organisation-owned tables with forced
row-level security and audit, except the slip reference table (platform data).

### `payroll_payitemtype` — Pay item type {#payroll-payitemtype}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `code` | varchar(40) | no | Slug, unique per organisation among live rows, case ignored (`payroll_itemtype_code_unique`) |
| `name`, `description` | varchar | no | |
| `category` | varchar(24) | no | `earning`, `pre_tax_deduction`, `post_tax_deduction`, `taxable_benefit`, `reimbursement`, `employer_contribution` |
| `taxable_federal`, `taxable_provincial`, `taxable_quebec`, `pensionable`, `insurable`, `qpip_insurable`, `vacationable`, `non_cash`, `insurable_with_cash_pay` | boolean | no | Treatment flags (for deductions: the tax bases reduced); rules in `numo9.payroll.item_rules` |
| `calc_method` | varchar(10) | no | `fixed`, `hours`, `percent` (needs `percent_base`), `formula` (needs `formula`) |
| `multiplier` | numeric(6, 4) | no | > 0 (overtime 1.5) |
| `percent_base`, `base_type_id`, `formula` | varchar, bigint, varchar | — | `gross` / `regular` / `vacationable` / `item_type` (+ base type); formula handler name |
| `gl_account_id` | bigint → `ledger_account` | yes | Wins over the payroll GL mapping |
| `t4_box`, `t4_code`, `t4a_box`, `rl1_box` | varchar(4) | no | Must exist in `payroll_t4boxcode`; empty with `not_reported` (`payroll_itemtype_not_reported_empty`) |
| `is_system`, `active`, `sort` | — | no | System types keep treatment, calculation and boxes |

### `payroll_t4boxcode` — Slip box or code (platform) {#payroll-t4boxcode}

`slip` (`T4`, `T4A`, `RL1`), `kind` (`box` / `code` — codes only on the T4), `code` (unique per
slip), `title` / `title_fr`, `description` / `description_fr`, `included_in` (the box that already
includes the amount), `sort`, `active`. Seeded from `numo9/payroll/data/slip_box_codes.json` by
migration 0010 and after every migrate / flush.

### `payroll_workerpayitem` — Pay item of a worker {#payroll-workerpayitem}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id`, `item_type_id` | bigint | no | `PROTECT` |
| `amount`, `quantity`, `rate` | numeric | yes | By the type's calculation; quantity and rate ≥ 0 |
| `frequency` | varchar(10) | no | `every_pay`, `monthly`, `once` |
| `effective_from`, `effective_to` | date | no / yes | Both included; same worker and type never overlap except `once` (validation) |
| `inputs` | jsonb | no | Calculator inputs (automobile, group term life, housing, allowance) |
| `note` | varchar(300) | no | |

### `payroll_employercontributionrate` — Employer contribution rate {#payroll-employercontributionrate}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `item_type_id` | bigint → `payroll_payitemtype` | no | An employer type with the `eht`, `workers_comp` or `rrsp_match` formula |
| `jurisdiction` | varchar(2) | no | Province; empty = every province |
| `rate` | numeric(10, 6) | no | Fraction 0–1 |
| `annual_exemption`, `max_assessable`, `annual_cap`, `cap_percent_of_gross` | numeric | yes | EHT exemption; WCB yearly maximum per worker; RRSP match caps |
| `effective_from`, `effective_to`, `source`, `confirmed` | — | — | Rows of a type and jurisdiction never overlap |

## Notifications (`notifications`) {#notifications}

The notification centre (A-07); see [Notifications and email](../architecture/notifications.md).

### `notifications_notification` — Notification {#notifications-notification}

One in-app message to one person in one organisation (A-07-T01). `OrgOwnedModel`; not audited.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; a soft-deleted notification never shows |
| `recipient_id` | bigint → `accounts_user` | no | The person it is for; `CASCADE` (personal messages go with the person) |
| `category` | varchar(20) | no | `system`, `security`, `jobs`, `documents`, `approvals`, `reminders`, `billing` (`notifications_category_valid`) |
| `title_key` | varchar(120) | no | Message catalogue key, e.g. `notifications.job.finished`; not empty (`notifications_title_key_required`) |
| `body_params` | jsonb | no | Named parameters of the message |
| `link` | varchar(500) | no | Empty or a path inside the app starting with `/` (`notifications_link_in_app`) |
| `read_at` | timestamptz | yes | When it was read; empty = unread |

Indexes: `(organisation, recipient, read_at)` (unread count), `(organisation, recipient, -created_at)` (newest first).

### `notifications_notificationpreference` — Notification preference {#notifications-notificationpreference}

One person's choice for one category in one organisation (A-07-T02). `OrgOwnedModel`; no row = the category's default (Security is locked on).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `user_id` | bigint → `accounts_user` | no | The person; `CASCADE` |
| `category` | varchar(20) | no | A notification category (`notifications_preference_category_valid`); one live row per person and category (`notifications_one_preference_per_category`) |
| `in_app` | boolean | no | Shown in the bell |
| `email` | boolean | no | Sent by email |

### `notifications_emailmessage` — Email message (message log) {#notifications-emailmessage}

One outgoing email to one address (A-07-T03). `OrgOwnedModel` with an **optional** organisation (account emails have none); read through `platform_messages` by the sending task, webhooks and the console.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel`; `public_id` travels as provider metadata `numo9_message` |
| `organisation_id` | bigint → `tenancy_organisation` | yes | The organisation the email is for; empty for account emails |
| `kind` | varchar(120) | no | Message type (catalogue key), sent as a tag |
| `to_email` | varchar(254) | no | The one recipient address |
| `recipient_id` | bigint → `accounts_user` | yes | The person, when the address is a user's; `SET NULL` |
| `from_email`, `reply_to` | varchar(320) | no | Sender and Reply-To |
| `subject` | varchar(998) | no | One header line |
| `text_body`, `html_body` | text | no | Plain text (always) and HTML (optional) |
| `language` | varchar(10) | no | Language it was written in |
| `headers`, `metadata` | jsonb | no | Extra headers; provider metadata |
| `status` | varchar(16) | no | `queued`, `sending`, `retrying`, `sent`, `failed`, `bounced`, `complained` (`notifications_email_status_valid`) |
| `attempts`, `max_retries` | smallint | no | Tries so far; retries allowed (5) |
| `provider`, `provider_message_id` | varchar | no | Who sent it and their message id (webhooks look it up) |
| `error` | text | no | Last error (scrubbed) |
| `last_attempt_at`, `next_retry_at`, `sent_at`, `event_at` | timestamptz | yes | Last try, next try, sent, last delivery event |

Indexes: `(organisation, -created_at)`, `(status, -created_at)`, `(provider_message_id)`, `(to_email, -created_at)`.

### `notifications_organisationbranding` — Organisation email branding {#notifications-organisationbranding}

An organisation's name, logo and colour in its emails (A-07-T04). `OrgOwnedModel`; one live row per organisation (`notifications_one_branding_per_organisation`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `display_name` | varchar(120) | no | Name in emails; empty = the organisation's name |
| `logo_url` | varchar(500) | no | `https://` image address or empty |
| `colour` | varchar(7) | no | `#RRGGBB` or empty (Numo9's) |

### `notifications_practicebranding` — Practice email branding {#notifications-practicebranding}

The same fields for a practice (`practice_id` one-to-one, `CASCADE`; `updated_at`): used for its client organisations without their own branding. Platform model (no organisation data).

### `notifications_sendingdomain` — Sending domain {#notifications-sendingdomain}

An organisation's own domain for its emails (A-07-T05). `OrgOwnedModel`; one live row per organisation and name (`notifications_one_sending_domain_per_name`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id`, `organisation_id`, `created_by_id`, `created_at`, `updated_at`, `deleted_at` | — | — | As every `OrgOwnedModel` |
| `domain` | varchar(253) | no | Lower-case host name |
| `from_local_part` | varchar(64) | no | Before the @ of the sender (`billing`) |
| `provider`, `provider_domain_id` | varchar | no | The email provider and its id for the domain |
| `dkim_selector` | varchar(63) | no | DKIM selector |
| `dkim_private_key` | text (encrypted) | no | Only for the `local` provider; AES-256-GCM (`EncryptedField`) |
| `status` | varchar(16) | no | `pending`, `partial`, `verified`, `failed` (`notifications_domain_status_valid`) |
| `verified_at`, `last_checked_at` | timestamptz | yes | First verified; last DNS check |

### `notifications_sendingdomainrecord` — Sending domain DNS record {#notifications-sendingdomainrecord}

One DNS record a sending domain needs, with the last check (A-07-T05, T06). `OrgOwnedModel`; one per domain and kind (`notifications_one_record_per_kind`).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `sending_domain_id` | bigint → `notifications_sendingdomain` | no | `CASCADE` |
| `kind` | varchar(16) | no | `spf`, `dkim`, `dmarc`, `return_path` |
| `record_type`, `host`, `value` | varchar/text | no | What to publish |
| `status` | varchar(16) | no | `unchecked`, `ok`, `missing`, `wrong` |
| `found`, `checked_at` | text / timestamptz | — | What the last check found, when |

### `notifications_emailsuppression` — Email suppression {#notifications-emailsuppression}

An address not emailed after a bounce or complaint (A-07-T08). Platform model: `email` (unique, lower case), `reason` (`bounced` / `complained`), `until` (event + 30 days), `detail` (provider's reason), `created_at`, `updated_at`.

Delivery flags added by A-07-T08: `contacts_contactperson.email_status` / `email_status_at` and `accounts_user.email_status` / `email_status_at` — `bounced`, `complained` or empty.

## Management KPIs (`kpis`) {#kpis}

H-13 — management-accounting KPIs on the Formula Registry (glossary: [KPI glossary](../analytics/kpis.md)).

### `kpis_kpidefinition` — KPI definition {#kpis-kpidefinition}

The platform catalogue of KPIs (H-13-T04): the same for every organisation (allow-listed platform
model, like `formulas_formula`); organisations differ by the formula version that resolves for them,
their thresholds and their cost-account mapping. Seeded by `kpis 0003` and after every migrate.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `public_id` | uuid | no | Unique |
| `key` | varchar(120) | no | `kpi.<group>.<name>`, unique |
| `group`, `section`, `position` | varchar(32), varchar(32), smallint | no | Where the tile shows (`inventory`: `profitability` / `efficiency` / `risk`) |
| `name`, `description` | varchar(120), text | no | English source text, translated on display |
| `formula_key` | varchar(120) | no | Formula Registry key (`formulas_formula.key`), resolved per organisation and date |
| `bindings` | jsonb | no | `{input symbol: data-source code}` — codes of the fixed catalogue (`numo9.kpis.sources`) only |
| `unit`, `decimals` | varchar(10), smallint | no | `percent` / `ratio` / `days` / `units` / `currency`; 0–4 (`kpis_definition_unit_valid`, `kpis_definition_decimals_valid`) |
| `direction` | varchar(14) | no | `higher_better` / `lower_better` (`kpis_definition_direction_valid`) |
| `is_default`, `active` | boolean | no | Numo9 starter set (display fields refreshed by the seed); shown on the dashboard |

### `kpis_kpithreshold` — KPI threshold {#kpis-kpithreshold}

An organisation's target and alert level for one KPI (H-13-T04, set through the API in T08).
`AuditedModel` + `OrgOwnedModel`, row-level security, soft delete.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `kpi_id` | bigint → `kpis_kpidefinition` | no | `PROTECT`; one live threshold per organisation and KPI (`kpis_threshold_one_per_kpi`) |
| `target`, `alert` | numeric(18, 4) | no | Different (`kpis_threshold_alert_differs`); alert below the target when higher is better, above when lower is better (service rule) — On target / Watch / Alert |

### `kpis_kpicostaccount` — KPI cost account {#kpis-kpicostaccount}

The cost-account mapping the `fixed_costs` and `variable_costs` sources read (H-13-T03, T07).
`AuditedModel` + `OrgOwnedModel`, row-level security, soft delete.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `kind` | varchar(8) | no | `fixed` / `variable` (`kpis_costaccount_kind_valid`) |
| `account_id` | bigint → `ledger_account` | yes | One account — a parent includes its sub-accounts; `PROTECT` |
| `subtype` | varchar(32) | no | Or an account group: `cost_of_sales`, `operating_expense`, `amortisation`, `other_expense`; exactly one of account / sub-type (`kpis_costaccount_account_or_group`) |
| | | | One live row per organisation and account (`kpis_costaccount_one_per_account`) and per sub-type (`kpis_costaccount_one_per_group`): fixed **or** variable, never both |

## Accountant workspace (`workspace`) {#workspace}

Design: [Organisation directory](../architecture/directory.md).

### `workspace_orgdirectorysummary` — Organisation directory row {#workspace-orgdirectorysummary}

One organisation as one practice's directory shows it (V-01-T02): a **derived** read model rebuilt
from the source records by `numo9.workspace.summary` (signals after commit, nightly job); never
edited by hand. Platform model (allow-listed, read only through `workspace.search.directory_scope`);
no row-level security, no audit (derived data).

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id` | bigint | no | Primary key |
| `practice_id` | bigint | no | → `tenancy_practice` (deleted with it) |
| `organisation_id` | bigint | no | → `tenancy_organisation` (deleted with it); one row per (practice, organisation) (`workspace_summary_one_per_assignment`); a row exists only while the assignment is active |
| `name` | varchar(200) | no | Display name (settings), else the organisation's name |
| `legal_name` | varchar(200) | no | Settings legal name, may be empty |
| `bn` | varchar(9) | no | Registered Business Number (nine digits), may be empty; trigram index `workspace_summary_bn_trgm_idx` |
| `owner_name`, `owner_email` | varchar | no | Earliest owner membership, may be empty |
| `industry` | varchar(100) | no | Settings industry |
| `province` | varchar(2) | no | Physical province, else mailing; may be empty |
| `package` | varchar(64) | no | Package code (entitlement engine), may be empty |
| `status` | varchar(16) | no | `trial`, `paid`, `demo`, `read_only`, `archived` (`workspace_summary_status_valid`) |
| `trial_ends_at` | timestamptz | yes | Trialing subscription's period end |
| `fye_month`, `fye_day` | smallint | no | Fiscal year end (month 1–12, `workspace_summary_fye_month_valid`) |
| `gst_cycle` | varchar(16) | no | `monthly`, `quarterly`, `annual` or empty (provider of a later phase) |
| `payroll_enabled` | boolean | no | Payroll entitled |
| `overdue_count`, `unfiled_count` | integer | no | Providers of later phases; 0 until then |
| `tags` | jsonb | no | The practice's tags (V-02), list of names |
| `search_vector` | tsvector | yes | `simple` + `unaccent` over name, legal name, BN, owner, tags, industry, province names; GIN index `workspace_summary_search_idx` |
| `refreshed_at` | timestamptz | no | Last rebuild |

### `workspace_savedview` — Saved directory view {#workspace-savedview}

A user's own named directory state in one practice (V-01-T08). Platform model; visible to its user
only.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id` | bigint, uuid | no | Primary key; id used by the API |
| `user_id` | bigint | no | → `accounts_user` (deleted with it) |
| `practice_id` | bigint | no | → `tenancy_practice` (deleted with it) |
| `name` | varchar(80) | no | Unique per user and practice, case ignored (`workspace_view_name_unique_per_user`) |
| `filters` | jsonb | no | `{"q": …, "<filter>": [values], "archived": "include"}` — validated against the directory's filters |
| `columns` | jsonb | no | Shown column keys, in order |
| `sort` | jsonb | no | Sort keys, `-` for descending |
| `density` | varchar(16) | no | `comfortable` or `compact` |
| `is_default` | boolean | no | At most one per user and practice (`workspace_view_one_default_per_user`) |
| `created_at`, `updated_at` | timestamptz | no | Set automatically |

## Leave (`leave`) {#leave}

User guide: [Leave policies](../user-guide/leave-policies.md) (M-03). `leave_provincialleaverule`
is platform data (tenancy allow-list); the other tables are organisation-owned with forced
row-level security.

### `leave_provincialleaverule` — Provincial leave rule {#leave-provincialleaverule}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `jurisdiction` | varchar(3) | no | `FED` or a province / territory code |
| `leave_type` | varchar(24) | no | `vacation`, `sick`, `personal`, `bereavement`, `family_responsibility`, `unpaid`, `statutory` |
| `service_years` | smallint | no | The rule applies from this many completed years |
| `weeks`, `vacation_pct` | numeric | yes | Vacation: weeks and vacation pay % (both required for vacation) |
| `days`, `paid_days` | numeric | yes | Other leave: days per year, of which paid (`paid_days ≤ days`) |
| `effective_from`, `effective_to` | date | no, yes | Versions of a (jurisdiction, type, threshold) never overlap — GiST `leave_rule_no_overlap` |
| `source`, `note`, `client_confirmed` | text, text, boolean | no | Statute; confidence note; false until the client confirms |

### `leave_leavepolicy` — Leave policy {#leave-leavepolicy}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(100) | no | Unique per organisation among live policies (`leave_policy_name_unique`) |
| `leave_type`, `accrual_method` | varchar | no | Method `per_period_pct`, `per_hour`, `annual_grant`, `none` (`none` only for unpaid / statutory) |
| `jurisdiction`, `follows_rule` | varchar(3), boolean | no | Following the rule needs a jurisdiction (`leave_policy_rule_needs_jurisdiction`) |
| `accrual_rate`, `annual_days` | numeric | yes | Own entitlement; never below the rule when a jurisdiction is named (accrual service) |
| `hours_per_day` | numeric(4, 2) | no | Days ↔ hours, 0 < h ≤ 24, default 7.50 |
| `carry_over_cap_days`, `carry_over_expiry_months` | numeric, smallint | yes | Empty cap = everything carried; expiry 1–60 months |
| `allow_negative`, `negative_limit_days` | boolean, numeric | no, yes | Limit only when negative is allowed |
| `keep_service_on_rehire`, `active` | boolean | no | |
| `vacation_pay_mode` | varchar(12) | no | `when_taken` (default: accrued vacation pay paid when vacation is taken) or `each_period` (paid with every pay); the balance left is paid on termination either way (N-13-T08, `leave_policy_vacation_pay_mode_valid`) |

### `leave_leaveentry` — Leave entry (the balance ledger) {#leave-leaveentry}

Append-only: a `django-pgtrigger` trigger refuses UPDATE and DELETE. Balance = Σ entries.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id`, `policy_id` | bigint → `people_worker`, `leave_leavepolicy` | no | `PROTECT` |
| `kind` | varchar(12) | no | `accrual` (adds), `taken`, `carry_over`, `expiry`, `payout` (remove), `adjustment` (either, `reason` required) |
| `effective_date` | date | no | Index `leave_entry_balance_idx` (organisation, worker, policy, date) including days and hours |
| `days`, `hours`, `amount` | numeric(9, 4), numeric(9, 2), numeric(14, 2) | no, no, yes | Signed, one sign per entry (`leave_entry_one_sign`); `amount` = vacation pay in dollars |
| `rate`, `expires_on`, `detail` | numeric, date, jsonb | yes, yes, no | Accrual rate; carried days' expiry; how it was worked out |
| `source_key` | varchar(120) | no | Unique per worker and policy when set (`leave_entry_source_once`): `accrual:…`, `payrun:…`, `grant:<year>`, `request:<id>:taken:<year>`, `carry_over:<year>`, `expiry:<year>` |
| `request_id` | bigint → `leave_leaverequest` | yes | The request a taken entry (or its cancellation) comes from |

### `leave_leaverequest` — Leave request {#leave-leaverequest}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id`, `policy_id` | bigint | no | `PROTECT` |
| `start_date`, `end_date` | date | no | Both included, ordered (`leave_request_dates_ordered`) |
| `starts_afternoon`, `ends_morning`, `hours` | boolean, boolean, numeric(5, 2) | no, no, yes | Part days; `hours` only for a single day (`leave_request_hours_single_day`) |
| `days`, `hours_total` | numeric | no | Working time taken (weekdays until M-03-T08 adds statutory holidays) |
| `status` | varchar(10) | no | `draft` → `submitted` → `approved` / `rejected`; `cancelled` |
| `routed_to`, `approver_id` | varchar(8), bigint → `accounts_user` | no, yes | `manager` (approver = the manager's user) or `hr` |
| `submitted_at` / `_by`, `decided_at` / `_by`, `decision_reason`, `note` | | yes | Lifecycle stamps; rejection reason |

### `leave_leaveyearend` — Leave year end {#leave-leaveyearend}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `year` | smallint | no | Unique per organisation (`leave_year_end_once`): the year-end job ran |
| `result` | jsonb | no | Counts (capped, carried, granted) |

## Statutory holidays (`holidays`) — pay-run attendance {#holidays}

Design: [Vacation and statutory holiday pay rules](../payroll/stat-holiday-and-vacation-rules.md).

### `holidays_holidayattendance` — Holiday attendance of a pay run {#holidays-holidayattendance}

What the payroll officer records on the run's "Statutory holidays in this period" panel for one
employee and one holiday (N-13-T09): the exceptions to the regular schedule the run assumes.
`OrgOwnedModel` + `AuditedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id` | bigint, uuid | no | Primary key; public id |
| `organisation_id` | bigint | no | → `tenancy_organisation` |
| `run_id` | bigint → `payroll_payrun` | no | `CASCADE` |
| `worker_id` | bigint → `people_worker` | no | `CASCADE`; unique with run and holiday (`holidays_attendance_once`) |
| `holiday` | date | no | The day off (observed day of a weekend holiday) |
| `hours_worked` | numeric(5, 2) | no | Hours worked on the holiday, 0–24 (`holidays_attendance_hours_range`): premium pay |
| `substitute_day` | boolean | no | Substitute day off instead of premium, where the rule allows it |
| `absent_days` | jsonb | no | ISO dates absent without reason (last day before / first after / the holiday) |
| `note` | varchar(300) | no | |

## HR documents (`hrdocs`) {#hrdocs}

Design: [HR documents & letters](../architecture/hr-documents.md).

### `hrdocs_lettertemplate` — Letter template {#hrdocs-lettertemplate}

One HR letter template of an organisation in one language (M-05-T02). Business record:
`OrgOwnedModel` + `AuditedModel`, row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id` | bigint, uuid | no | Primary key; id used by the API |
| `organisation_id` | bigint | no | → `tenancy_organisation` |
| `key` | varchar(60) | no | Names the template across its languages (built-ins: the letter type; custom: from the name); unique per organisation and language among live rows (`hrdocs_template_unique_key`) |
| `letter_type` | varchar(32) | no | `employment_offer`, `employment_confirmation`, `salary_change`, `termination`, `reference`, `other` (`hrdocs_template_type_valid`) |
| `language` | varchar(5) | no | `en-ca` or `fr-ca` (`hrdocs_template_language_valid`) |
| `name` | varchar(120) | no | Required |
| `subject`, `body` | varchar(200), text | no | Email subject and letter body with merge tags of the registry only (`numo9.hrdocs.merge`); body ≤ 20,000 characters; empty body = an unwritten language slot |
| `version` | integer | no | ≥ 1 (`hrdocs_version_min`); +1 when subject or body change |
| `is_builtin`, `i18n_key` | boolean, varchar(80) | no | Seeded built-in and its translation key (`hrdocs.template.<key>`) shared by its languages |
| `active` | boolean | no | Offered when generating |
| `created_by_id`, `created_at`, `updated_at`, `deleted_at` | | | `OrgOwnedModel` (soft delete = archive) |

### `hrdocs_generatedletter` — Generated letter {#hrdocs-generatedletter}

A letter generated for a worker (M-05-T05). Business record: `OrgOwnedModel` + `AuditedModel`,
row-level security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `id`, `public_id` | bigint, uuid | no | Primary key; id used by the API |
| `organisation_id` | bigint | no | → `tenancy_organisation` |
| `worker_id` | bigint | no | → `people_worker` (protected) |
| `template_id`, `template_version` | bigint, integer | no | → `hrdocs_lettertemplate` (protected) and the version used |
| `letter_type`, `language` | varchar | no | Copied from the variant used (`hrdocs_letter_type_valid`, `hrdocs_letter_language_valid`) |
| `subject` | varchar(300) | no | Rendered subject |
| `document_id` | bigint | yes | → `files_document`: the PDF, attached to the worker (`files_attachment`) |
| `file_name` | varchar(200) | no | `<template>-<employee number>-<date>.pdf` |
| `inputs` | jsonb | no | Values typed in (registry input keys only) |
| `emailed_to`, `email_message` | varchar, uuid | no / yes | Address and `notifications_emailmessage.public_id` when emailed |
| `created_by_id`, `created_at`, `updated_at`, `deleted_at` | | | `OrgOwnedModel` |

### `hrdocs_acknowledgement` — Acknowledgement {#hrdocs-acknowledgement}

A worker's acknowledgement of one version of a document — a policy version (M-04-T08, M-05-T07).
Business record: `OrgOwnedModel` + `AuditedModel`, row-level security. An acknowledged row never
changes (`hrdocs.ack.locked`); a new version asks again with a new row.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint | no | → `people_worker` (protected) |
| `document_type`, `document_id` | varchar(100), uuid | no | The version's model label (`hrdocs.PolicyVersion`) and public id; one live row per worker and version (`hrdocs_ack_once_per_version`) |
| `document_version`, `document_title` | integer, varchar(200) | no | Version number (≥ 1) and title as acknowledged |
| `status` | varchar(12) | no | `pending`, `acknowledged` (needs `acknowledged_at` and `method` — `hrdocs_ack_acknowledged_complete`), `superseded` |
| `requested_at` | timestamptz | yes | When the worker was asked (publication) |
| `acknowledged_at`, `acknowledged_by_id` | timestamptz, bigint → user | yes | When and by whom |
| `method` | varchar(12) | no | `self_service`, `recorded` (HR, signed paper copy) |
| `ip_address`, `user_agent` | inet, varchar(300) | yes, no | From the request (audit context) |
| `reminder_count`, `last_reminded_at` | smallint, timestamptz | no, yes | Reminders sent (M-05-T09) |

### `hrdocs_policy` — Policy {#hrdocs-policy}

An HR policy employees acknowledge (M-05-T07). `OrgOwnedModel` + `AuditedModel`, row-level
security.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `title` | varchar(200) | no | Unique per organisation among live policies, case ignored (`hrdocs_policy_title_unique`) |
| `description` | varchar(500) | no | |
| `audience` | varchar(16) | no | `all_employees`, `departments` (`hrdocs_policy_audience_valid`); departments in `hrdocs_policy_departments` (→ `people_department`) |
| `active` | boolean | no | |

### `hrdocs_policyversion` — Policy version {#hrdocs-policyversion}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `policy_id`, `version` | bigint, integer | no | → `hrdocs_policy` (protected); unique per policy (`hrdocs_policy_version_unique`), ≥ 1 |
| `status` | varchar(10) | no | `draft`, `published`, `retired`; one draft and one published per policy (`hrdocs_policy_one_draft`, `hrdocs_policy_one_published`) |
| `body`, `document_id` | text, bigint → `files_document` | no, yes | The text (≤ 100,000 characters) and/or the policy file; frozen once published |
| `change_note` | varchar(500) | no | What changed |
| `published_at`, `published_by_id` | timestamptz, bigint → user | yes | Required once published (`hrdocs_policy_version_published_at`) |

## EFT files (`eft`) {#eft}

User guide: [Direct-deposit file (CPA 005)](../user-guide/direct-deposit-file.md) (N-06). Layout:
[CPA 005](../payments/cpa005.md). Both tables are organisation-owned (AuditedModel) and have
forced row-level security.

### `eft_eftoriginator` — EFT originator {#eft-eftoriginator}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `name` | varchar(100) | no | Unique per organisation among live rows, case-insensitive (`eft_originator_unique_name`) |
| `purpose` | varchar(10) | no | `payroll` (N-06) or `payables` (E-06); one live default per purpose (`eft_originator_one_default`) |
| `bank_account_id` | bigint → `banking_bankaccount` | yes | The account the payments leave from (`PROTECT`). Used to share file numbers with E-06 |
| `institution` | varchar(3) | no | The receiving bank's institution number, 3 digits |
| `originator_id` | text (encrypted) | no | 10 alphanumeric, S-03 envelope ciphertext; `originator_last4` is cached for masked lists |
| `data_centre` | varchar(5) | no | Destination data centre, 5 digits |
| `short_name`, `long_name` | varchar(15), varchar(30) | no | Names on the payees' statements, never blank (`eft_originator_names_given`) |
| `return_institution`, `return_transit` | varchar(3), varchar(5) | no | Return account routing, digits |
| `return_account` | text (encrypted) | no | 1–12 digits; `return_account_last4` is cached for masked lists |
| `transaction_code` | varchar(3) | no | CPA transaction code, default `200` (payroll deposit) |
| `currency` | varchar(3) | no | `CAD` / `USD` |
| `record_separator`, `unused_segment_fill`, `uppercase` | varchar, varchar, boolean | no | Bank file variant: `crlf` / `lf` / `none`; `blank` / `zeros`; upper case |
| `active`, `is_default` | boolean | no | An inactive originator is never the default |
| `last_file_number` | smallint | no | File creation number sequence, 0–9999, taken under a row lock; left out of the audit diff |

Audit: the encrypted fields and their cached last digits are recorded as `{"masked": true}`.

### `eft_eftfile` — EFT file {#eft-eftfile}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `originator_id` | bigint → `eft_eftoriginator` | no | `PROTECT` |
| `source_type`, `source_id` | varchar(40), varchar(64) | no | What the file pays: `payroll.payrun` + the run's public id. One live `generated` file per source (`eft_file_one_generated_per_source`) |
| `pay_run_id` | bigint → `payroll_payrun` | yes | The run of a payroll file (`PROTECT`) |
| `file_creation_number` | smallint | no | 1–9999 (`eft_file_number_range`) |
| `creation_date`, `due_date` | date | no | The A record's date; the deposits' date (the pay date) |
| `file_name` | varchar(100) | no | `PAYROLL-<run>-<YYYYMMDD>-<number>.txt` |
| `content` | text (encrypted) | no | The file itself: every payee's account number. Left out of the audit diff |
| `sha256` | varchar(64) | no | Checksum of the clear bytes, shown with the download |
| `payment_count`, `total` | integer, numeric(18, 2) | no | At least one payment and a positive total (`eft_file_pays_something`) |
| `excluded` | jsonb | no | Run employees not in the file and why (`cheque`, `no_net_pay`). Names only |
| `status` | varchar(10) | no | `generated` / `superseded`; superseded needs `superseded_at` and `superseded_reason` (`eft_file_superseded_with_reason`) |
| `superseded_by_id` | bigint → `eft_eftfile` | yes | The file that replaced it |
| `download_count`, `last_downloaded_at` | integer, timestamptz | no, yes | Every download is also audited (`eft.file.downloaded`) |

## Remittances (`remittances`) {#remittances}

User guide: [Source-deduction remittances](../user-guide/remittances.md) (N-07).
`remittances_remittancerule` is platform data (tenancy allow-list); the other tables are
organisation-owned with forced row-level security. Amounts are numeric(18,2).

### `remittances_remitterprofile` — Remitter profile {#remittances-remitterprofile}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `registration_id` | FK `orgsettings_taxregistration` | no | The RP payroll program account of the organisation (PROTECT) |
| `remitter_type` | varchar(16) | no | `regular`, `quarterly`, `accelerated_1`, `accelerated_2` |
| `effective_from`, `effective_to` | date | no, yes | Starts on a remitting-period start of its type; one profile in force per date per organisation — GiST `remittances_profile_no_overlap` |
| `amwa`, `amwa_year` | numeric(14,2), smallint | yes | The CRA's average monthly withholding amount the type is based on (reference) |
| `note` | varchar(500) | no | |

Audited (created / updated / deleted); archived by soft delete.

### `remittances_remittancerule` — Remittance rule (platform) {#remittances-remittancerule}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `remitter_type`, `sequence` | varchar(16), smallint | no | One row per segment of the month / quarter; unique with `effective_from` |
| `months` | smallint | no | 1, or 3 (calendar quarter, whole months) |
| `start_day`, `end_day` | smallint | no, yes | 1–28; empty end = month end; segments must cover the month |
| `due_kind` | varchar(20) | no | `day_of_month` (`due_day` of the month `due_months_after` later) or `working_days_after` (`due_working_days`) |
| `effective_from`, `effective_to` | date | no, yes | Seeded from 2020-01-01 (CRA T4001 ch. 8) |
| `source`, `note`, `client_confirmed` | text, text, boolean | no | False until the client confirms |

### `remittances_remittance` — Remittance {#remittances-remittance}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `profile_id`, `registration_id` | FK | no | The profile in force on the pay dates; its RP account |
| `agency` | varchar(3) | no | `cra`, or `rq` — the Revenu Québec remittance of the same period (N-07-T06) |
| `remitter_type` | varchar(16) | no | Snapshot |
| `period_start`, `period_end` | date | no | Unique (organisation, agency, registration, period start) among live rows |
| `nominal_due_date`, `due_date`, `holidays_checked` | date, date, boolean | no | Due date after the next-business-day roll (federal holidays); false when the year's calendar is missing |
| `status` | varchar(8) | no | `open`, `due`, `overdue`, `paid` |
| `cpp_employee` … `ei_employer`, `income_tax`, `amount` | numeric | no | Components and their sum = Σ liability postings of the runs paid in the period |
| `rq_amount` | numeric | no | Québec amounts of those runs (owed to Revenu Québec, not in `amount`) |
| `qpp_employee` … `qpip_employer`, `quebec_tax`, `hsf` | numeric | no | `rq` rows only: QPP / QPP2 / QPIP employee and employer, Québec tax, Health Services Fund (employer contribution type `hsf`); their sum is the row's `amount` |
| `gross_payroll`, `employee_count`, `run_count` | numeric, int, int | no | PD7A figures |
| `paid_amount`, `recalculated_after_payment`, `calculated_at` | numeric, boolean, timestamptz | no, no, yes | Paid so far; a run posted after payment changed the amount |

Figures and status are left out of the generic diff: events `remittances.remittance.recalculated`,
`.due` / `.overdue` / `.paid` / `.open`, `.payment_recorded`.

### `remittances_remittancereminder` — Reminder sent {#remittances-remittancereminder}

`remittance_id`, `milestone` (7, 3, 1, 0 = overdue notice; unique per remittance), `sent_at`,
`recipients`.

### `remittances_remittancepayment` — Remittance payment {#remittances-remittancepayment}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `remittance_id` | FK | no | |
| `method` | varchar(8) | no | `g09` (paid from Numo9) or `manual` |
| `confirmation` | varchar(100) | no | CRA confirmation or the person's reference; unique per remittance (live rows) |
| `bank_account_id` | FK `banking_bankaccount` | no | Paid from |
| `amount`, `paid_on` | numeric, date | no | Amount > 0 |
| `journal_id` | FK `ledger_journalentry` (one-to-one) | no | Dr liabilities / Cr bank, type payment, category Payroll |
| `allocation` | jsonb | no | Split over the liabilities (`cpp_payable`, `ei_payable`, `income_tax_payable`) |
| `idempotency_key` | varchar(120) | no | Unique per organisation when set |

## Year-end slips (`yearend`) {#yearend}

User guide: [Year-end slips](../user-guide/year-end-slips.md) (N-08). Every table is
organisation-owned with forced row-level security; models are audited (created / updated /
deleted) and archived by soft delete unless noted. Amounts are strings with two decimals in JSON
(`boxes`, `totals`) or numeric(18,2).

### `yearend_slipyear` — Slip year {#yearend-slipyear}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `tax_year` | smallint | no | 2020–2100; unique per organisation among live rows |
| `status` | varchar(10) | no | `open` → `reviewed` → `generated` → `amended` (reviewed → open to reopen) |
| `reviewed_at` / `_by`, `generated_at` / `_by` | timestamptz, FK user | yes | Who and when |
| `rz_account` | varchar(15) | no | T5 filer account (`123456789RZ0001`), empty until entered |

### `yearend_slip` — Slip {#yearend-slip}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `slip_year_id`, `slip_type` | FK, varchar(4) | no | `t4`, `t4a`, `t5` |
| `report_type` | varchar(10) | no | `original` (O), `amended` (A), `cancelled` (C); an A / C slip `replaces` one (one-to-one) and has a `reason` |
| `worker_id` / `contact_id` / `recipient_id`, `holder_key` | FK, varchar(40) | yes / no | Exactly one holder (`worker:12`, `contact:7`, `t5recipient:3`) |
| `province` | varchar(2) | no | Province of employment (T4: required — one slip per worker and province) |
| `boxes` | jsonb | no | Amounts by CRA box code (`{"14": "68000.00"}`), slip order; zero-amount slips refused (a cancelled one may be empty) |
| `details` | jsonb | no | Non-amount fields: `employment_code` (29), `exempt_cpp_qpp` / `exempt_ei` / `exempt_ppip` (28), `dental_benefit_code` (45), `rpp_number` (50), T5 `recipient_type`, `currency` |
| `sources` | jsonb | no | Provenance (pay runs, bill payments, worksheet payments) |
| `is_current` | boolean | no | One current slip per (slip year, type, holder, province) |

### `yearend_slipsummary` — Summary {#yearend-slipsummary}

`slip_year_id`, `slip_type`, `report_type` (`original` / `amended`), `slip_count`, `totals` (box
totals = Σ current slips; T4 may add `employer_cpp`, `employer_cpp2`, `employer_ei`),
`remittances`, `difference`, `computed_at`, `is_current` (one current per year and type).

### `yearend_slipfiling` — XML filing {#yearend-slipfiling}

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `slip_year_id`, `slip_type`, `report_type` | FK, varchar | no | One return; report type `original` / `amended` |
| `reference` | varchar(8) | no | T619 `sbmt_ref_id` (`N9000001`), unique per organisation |
| `xml`, `sha256` | text, varchar(64) | no | The document byte for byte (contains full SINs) |
| `slip_count`, `slips` | int, jsonb | no | The slips in document order `{id, holder, report_type}` (validation maps errors back) |
| `summary_id` | FK `yearend_slipsummary` | yes | The Summary written with it |
| `problems`, `layout_version` | jsonb, smallint | no | Writer warnings; version of `data/cra_xml_layout.json` |
| `validated_at`, `valid`, `validation`, `schema_version` | timestamptz, boolean, jsonb, varchar(20) | yes / yes / no / no | XSD validation (empty = not validated); issues mapped to slip / box |

Filings are history: an amendment adds a filing. Events `yearend.filing.generated`, `.validated`.

### `yearend_transmittersettings` — Transmitter {#yearend-transmittersettings}

One live row per organisation: `transmitter_number` (`MM` + 6 digits, BN15, BN9, trust, NR4),
`transmitter_type` (`own` / `service_provider`), `transmitter_name` (≤ 35), `language` (`E` / `F`),
`contact_name`, `contact_phone` (E.164), `contact_extension`, `contact_email`, `contact_email_2`.

### T4A and T5 sources {#yearend-sources}

- `yearend_t4aboxmapping` — `account_id` → T4A `box` (not 022), one per account.
- `yearend_t5accountflag` — `account_id` → `kind` (`eligible_dividend`, `other_dividend`,
  `interest`), one per account.
- `yearend_t5recipient` — `recipient_type` (CRA 1–5), names, `sin` / `bn` (encrypted, write-only),
  `identifier_last`, `contact_id`, address.
- `yearend_t5payment` — `tax_year`, `date`, `kind`, `amount` (> 0), `recipient_id`, `source`
  (`ledger`: `entry_id` + `journal_line_id`, unique; `manual`), `description`.

### `yearend_yearendreminder` — Reminder sent {#yearend-yearendreminder}

`tax_year`, `milestone` (30, 14, 7, 1, 0 = overdue notice; unique per organisation and tax year),
`sent_at`, `recipients`. Not audited (the notifications are the record).

### `yearend_slipissue` — Slip issued to an employee {#yearend-slipissue}

N-08-T18 (`yearend.0009_slip_issues`, forced row-level security): what an employee sees in
self-service and received by email. `slip_year_id`, `worker_id`, `slip_id` (the T4 / T4A slip —
none for an RL-1; one issue per slip, `yearend_issue_once_per_slip`), `slip_type` (`t4` / `t4a` /
`rl1`), `report_type` (original / amended), `province`, `boxes` (as issued), `language`,
`is_current` (one current issue per year, worker, type and province, `yearend_issue_one_current`)
and `replaces_id`, the employee copy PDF in A-06 storage (`file_key`, `file_name`, `size`,
`sha256`; none for an RL-1), `emailed_at` / `email_id` (A-07 message, set once), `created_at` /
`created_by` (issued when, by whom).

Business events (audit viewer, `?scope=yearend`): `yearend.slip_year.reviewed` / `.reopened` /
`.generated`, `yearend.filing.generated` / `.validated`, `yearend.slip.amended` / `.cancelled`,
`yearend.slip_year.issued` (counts only).

## Records of Employment (`roe`) {#roe}

N-09 (Phase 3; [ROE blocks and codes](../payroll/roe.md)). Reference tables are platform data
(tenancy allow-list) seeded from `numo9/roe/data/roe_reference.json` by migration `roe 0002`;
the ROE and its lines are organisation-owned with **forced row-level security**, soft-deleted
only.

### Reference tables {#roe-reference}

| Table | Columns | Unique / checks |
|---|---|---|
| `roe_roereasoncode` | `code` (A00 … Z00), `group` (letter), `name_en`, `name_fr`, `recall_allowed` (false for E, G, M), `needs_comment` (K00), `active`, `note`, `sort` | `code`; format `[A-Z][0-9]{2}` |
| `roe_roepayperiodrule` | `code` (W, B, S, E, M, O, H), `periods_per_year`, `hours_periods` (15A), `earnings_periods` (15C), `total_earnings_periods` (15B), names | `code`; counts 1–53 |
| `roe_roemoneycode` | `block` (17A, 17C, 19), `code`, names, `note`, `active` | `block`, `code` |

### `roe_roe` — Record of Employment {#roe-roe}

`AuditedModel` (text scrubbed of SIN / bank shapes). Blocks 4, 5, 7, 8, 9 are not stored: they
are read from the organisation and the worker at export.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `status` | varchar(10) | no | `draft` ⇄ `ready` → `submitted` → `amended`; new ROEs are drafts; submitted / amended never change (`roe.filed`) |
| `serial_number` | varchar(9) | no (blank) | Block 1, `W`/`M` + 8 digits; required once submitted (`roe_filed_has_serial`) |
| `amends_id` | bigint → `roe_roe` | yes | Block 2: the ROE amended (same worker) |
| `payroll_reference` | varchar(15) | no (blank) | Block 3 |
| `pay_period_type` | varchar(1) | no | Block 6: W, B, S, E, M, O, H |
| `first_day_worked`, `last_day_paid`, `final_pay_period_end` | date | no | Blocks 10–12, in order (`roe_dates_ordered`); due 5 days after block 12 |
| `occupation` | varchar(40) | no (blank) | Block 13 |
| `recall_code`, `recall_date` | varchar(1), date | no / yes | Block 14: U, N, Y; Y ⇔ date (`roe_recall_date_with_code_y`); Y refused for reasons E, G, M |
| `insurable_hours`, `insurable_earnings` | numeric(7, 2), numeric(12, 2) | yes | Blocks 15A, 15B, ≥ 0 |
| `reason_id` | bigint → `roe_roereasoncode` | no | Block 16, `PROTECT` |
| `contact_name`, `contact_phone` | varchar | no (blank) | Block 16 contact |
| `comments` | varchar(500) | no (blank) | Block 18 |
| `language` | varchar(1) | no | Block 20: E, F |
| `issuer_name`, `issuer_phone` | varchar | no (blank) | Blocks 22, 21 |
| `submitted_at`, `submitted_by_id` | timestamptz, bigint | yes | Recorded submission |

### ROE lines {#roe-lines}

| Table | Columns | Unique / checks |
|---|---|---|
| `roe_roepayperiodearning` | `roe_id` (`CASCADE`), `period_number` (1 = final pay period), `amount` ≥ 0 | `roe`, `period_number`; 1–53 |
| `roe_roepayment` | `roe_id` (`CASCADE`), `block` (17A, 17B, 17C, 19), `code` (from `roe_roemoneycode` for 17A/17C/19; empty for 17B), `start_date`, `end_date`, `amount` ≥ 0, `period` (day / week, block 19) | 17B needs its holiday date; dates in order |

### `roe_roereminder` — ROE reminder sent {#roe-roereminder}

N-09-T07. One row per reminder the hourly job `numo9.roe.daily` sent; forced RLS.

| Column | Type | Null | Rules / meaning |
|---|---|---|---|
| `worker_id` | bigint → `people_worker` | no | `PROTECT` |
| `roe_id` | bigint → `roe_roe` | yes | The ROE reminded about; empty for a termination without an ROE yet |
| `interruption_on` | date | no | Last day paid (block 11) or termination date |
| `due_on` | date | no | Due date shown in the reminder |
| `milestone` | varchar(8) | no | `due` / `overdue` (`roe_reminder_milestone_valid`) |
| `sent_at`, `recipients` | timestamptz, smallint | no | When, and to how many people |

Unique `worker`, `interruption_on`, `milestone` (`roe_reminder_once`): a reminder is never sent
twice. Audit: `roe.roe.created` / `.updated` / `.deleted` (field diffs, incl. status and serial
number) and `roe.roe.exported` (format, file name, count only) — labelled in the audit viewer,
`?scope=roe`.

## Pay stubs and register tie-out (`payroll`, N-05) {#pay-stubs}

User guide: [Pay stubs and the payroll register](../user-guide/pay-stubs-and-register.md) (N-05).
All three tables are organisation-owned with forced row-level security (migrations
`payroll.0015_pay_stubs`, `payroll.0016_payroll_tieout`). Amounts are numeric(18,2).

### `payroll_paystubbatch` — one generation of a run's stubs

| Column | Type | Null | Notes |
|---|---|---|---|
| `run_id` | bigint → `payroll_payrun` | no | PROTECT |
| `kind` | varchar(10) | no | `initial` (after posting, one per run) / `reissue` (`payroll_stubbatch_kind_valid`) |
| `status` | varchar(10) | no | `queued` → `running` → `done` / `partial` / `failed` (`payroll_stubbatch_status_valid`) |
| `total`, `ready`, `failed`, `chunks` | integer | no | Counts; `chunks` = Celery chord header tasks |
| `job_id` | bigint → `jobs_jobrun` | yes | The A-08 job that generated it (SET NULL) |
| `created_by_id` | bigint → user | yes | Who started it (empty = after posting) |
| `started_at`, `finished_at` | timestamptz | yes | |

### `payroll_paystub` — one employee's stub of a run, one row per version

| Column | Type | Null | Notes |
|---|---|---|---|
| `run_id`, `line_id`, `worker_id` | bigint | no | The posted run line it shows (PROTECT) |
| `batch_id` | bigint → `payroll_paystubbatch` | yes | The generation that made it |
| `version` | smallint | no | 1, 2…; unique per line (`payroll_stub_one_per_line_version`), ≥ 1 |
| `is_current` | boolean | no | One current version per line (`payroll_stub_one_current_per_line`); a new version becomes current when ready |
| `status` | varchar(10) | no | `pending` / `ready` / `failed` (+ `error`); a ready stub has its file (`payroll_stub_ready_has_file`) |
| `language` | varchar(5) | no | `en-ca` / `fr-ca` (the employee's) |
| `data` | jsonb | no | The stub figures as issued (`StubData.as_dict()`): sections and rows with current / YTD, totals, masked deposit account, vacation — never the SIN or bank numbers |
| `net` | numeric(18,2) | no | Net pay of the stub |
| `file_key`, `file_name`, `size`, `sha256` | varchar, varchar, integer, varchar(64) | no | The PDF in A-06 object storage (`org/<organisation>/…`) |
| `generated_at` | timestamptz | yes | |
| `reason`, `replaces_id`, `source_run_id`, `created_by_id` | | yes | Re-issue: why (required), the version it replaces (one-to-one), the correction run, who |
| `emailed_at`, `email_id` | timestamptz, bigint → `notifications_emailmessage` | yes | When the stub was emailed to the employee and the A-07 message (N-05-T05, `payroll.0018_pay_stub_email`): set once — a stub is emailed at most once |

Index `payroll_stub_worker` (organisation, worker, is_current) serves self-service (M-06).
Audit: the run's events `payroll.payrun.stubs_generated` / `stubs_reissued` with the counts.

### `payroll_payrolltieout` — latest register ↔ journal check of a run

| Column | Type | Null | Notes |
|---|---|---|---|
| `run_id` | bigint → `payroll_payrun` | no | One-to-one (replaced by every check), CASCADE |
| `journal_id` | bigint → `ledger_journalentry` | yes | The payroll journal checked |
| `status` | varchar(8) | no | `ok` / `failed` (`payroll_tieout_status_valid`) |
| `rows` | jsonb | no | Per GL account: account id, code, name, register, journal, difference (debit − credit) |
| `difference` | numeric(18,2) | no | Largest absolute difference |
| `checked_at`, `checked_by_id` | timestamptz, bigint | no, yes | Empty `checked_by` = the check after posting |

Audit: a failed check writes `payroll.payrun.tieout_failed` with the differing accounts and alerts
owners, admins and payroll (`payroll.tieout_failed`).

## Practice payroll (`payroll`, N-10) {#practice-payroll}

N-10 (Phase 3; [Running payroll for client organisations](../user-guide/practice-payroll.md)).

### `payroll_practicepayrollaccess` — what the practice's payroll specialists may do {#payroll-practicepayrollaccess}

| Column | Type | Null | Notes |
|---|---|---|---|
| `organisation_id` | bigint → `tenancy_organisation` | no | One live row per organisation (`payroll_practice_access_one_per_org`); RLS |
| `granted` | jsonb | no | Grant-only permissions the organisation grants: `payroll.runs.approve`, `payroll.sin.view` |
| `withheld` | jsonb | no | Payroll / HR permissions of the Payroll specialist role taken away |

No row = the defaults (the role's set without the grant-only permissions). `AuditedModel`: every
change is `payroll.practicepayrollaccess.created` / `updated` in the organisation's audit log.

### Audit events "on behalf of" (N-10-T04)

`audit_event.practice_id` is also set on **organisation** events written by practice staff acting
in the organisation, with `meta.on_behalf_of = {"id", "name"}` and the actor label
"Name (email) — on behalf of <practice>" (sealed into the hash chain).

## Website CMS (`website_cms`, Q-03) {#website-cms}

Platform data (no organisation, no RLS): the public website's content, edited in the Django
admin and served by the public content API. Model design: [Website CMS](../architecture/website-cms.md).

### `website_cms_page` — a website page {#website-cms-page}

| Column | Type | Null | Notes |
|---|---|---|---|
| `public_id` | uuid | no | Unique |
| `key` | varchar(80) | no | Internal name, unique, slug format (`cms_page_key_format`) — `home`, `pricing`, `legal-privacy` |
| `kind` | varchar(16) | no | `standard` / `product` / `legal` / `landing` |
| `created_at`, `updated_at`, `created_by_id` | | | |

### `website_cms_pagelocale` — one language of a page {#website-cms-pagelocale}

| Column | Type | Null | Notes |
|---|---|---|---|
| `page_id` | bigint → `website_cms_page` | no | One row per page × locale (`cms_page_locale_unique`) |
| `locale` | varchar(5) | no | `en-ca` / `fr-ca` |
| `slug` | varchar(120) | no | Unique per locale (`cms_page_slug_per_locale`), slug format |
| `status` | varchar(16) | no | `draft` / `scheduled` (needs `publish_at`) / `published` (needs `published_revision_id` and `published_at`) / `archived` |
| `publish_at` | timestamptz | yes | Scheduled publication; partial index `cms_page_locale_due_idx` for the scheduler |
| `published_at` | timestamptz | yes | When the live revision was published |
| `latest_revision_id` | bigint → `website_cms_pagerevision` | yes | What the editor and the preview see |
| `published_revision_id` | bigint → `website_cms_pagerevision` | yes | What the public API serves |
| `updated_at`, `updated_by_id` | | | |

### `website_cms_pagerevision` — a saved version (append-only) {#website-cms-pagerevision}

| Column | Type | Null | Notes |
|---|---|---|---|
| `page_locale_id` | bigint → `website_cms_pagelocale` | no | PROTECT |
| `number` | integer | no | 1, 2, 3… per page locale (`cms_page_revision_number_unique`) |
| `title`, `meta_title`, `meta_description` | varchar(120 / 70 / 300) | no | Search title empty = the title |
| `blocks` | jsonb | no | Ordered typed blocks (`numo9/website_cms/schemas/`) |
| `note` | varchar(200) | no | e.g. "Restored from version 3" |
| `restored_from_id` | bigint → self | yes | The revision a rollback copied |
| `created_at`, `created_by_id` | | | |

Trigger `append_only` (django-pgtrigger) refuses UPDATE and DELETE.

### `website_cms_blogpost` — blog article {#website-cms-blogpost}

`translation_key` (uuid, shared by the article's locales; unique with `locale`), `locale`, `slug`
(unique per locale), `title`, `excerpt`, `body` (sanitised HTML), `cover_id` → media asset,
`author_name`, `topic`, `meta_description`, `status` (as page locales), `publish_at`,
`published_at`, timestamps, `created_by_id`.

### `website_cms_faqitem` — FAQ question {#website-cms-faqitem}

`translation_key` (unique with `locale`), `locale`, `topic` (slug), `question`, `answer`
(sanitised HTML), `position`, `status`, timestamps. Index `cms_faq_topic_idx` (locale, topic,
position).

### `website_cms_mediaasset` — media library image {#website-cms-mediaasset}

| Column | Type | Null | Notes |
|---|---|---|---|
| `file_key` | varchar(500) | no | Object key in the A-06 `files` bucket under `cms/` — unique |
| `filename`, `content_type`, `size`, `sha256` | | no | |
| `width`, `height` | integer | no | ≥ 1 (`cms_media_dimensions`) |
| `alt_text_en` | varchar(250) | no | Required, not blank (`cms_media_alt_text_required`) |
| `alt_text_fr` | varchar(250) | no | Blank = the English alt text is used |
| `renditions` | jsonb | no | Resized copies by width |
| `created_at`, `created_by_id`, `archived_at` | | | |

## External references (importer) {#external-references}

Records imported from another system keep a link to the record they came from, so a second
import of the same file **matches** instead of duplicating (phase plan T-01-T06). The link is a
row of the importer's external-reference table: one row per imported record, keyed by
*(organisation, source, external type, external id)* and pointing at the Numo9 record it created
(generic relation: content type + id).

Rules:

- **Unique per organisation, source, type and id** — the database refuses a second row for the
  same external record (an import retried after a crash finds the first row and updates in
  place).
- **Matching before creating** — every loader looks the external id up first: found → update
  the linked record (blank source cells never clear a field); not found → create the record and
  the reference in the same transaction.
- **Undo** — undoing an import batch (possible only before finalisation, T-01-T48) removes the
  batch's references with the records it created; once finalised, the references stay and the
  next (delta) import matches against them.
- **Not a business record** — references are never shown on documents or in reports; they appear
  in the import history and the audit report only.
- **Conversion** — amounts are never converted through a reference: the imported record is
  posted by the normal services (ADR-0003), so the ledger rules and numbering apply.

The column-level description of the table appears in the generated
[data dictionary by module](schema/index.md) once the importer (T-01) is merged; its design note
is T-01-T60.

## Lead capture (`leads`, Q-02) {#leads}

Platform data (no organisation, no RLS): enquiries sent to Numo9 from the public website. Only
Platform owner roles read them (`platform.leads.manage`). Design: [Lead capture](../architecture/leads.md).

### `leads_lead` — a website enquiry {#leads-lead}

| Column | Type | Null | Notes |
|---|---|---|---|
| `public_id` | uuid | no | Unique |
| `type` | varchar(16) | no | `contact` / `demo` / `partner` / `newsletter` (`leads_type_valid`) |
| `name`, `email`, `phone`, `company` | varchar | no | Only what the form asks; blank when not asked. `email` required until anonymised (`leads_email_until_anonymised`) |
| `province` | varchar(2) | no | Canada Post code or blank |
| `message` | text | no | ≤ 5,000 characters |
| `client_count` | varchar(16) | no | Partner enquiry: approximate number of clients |
| `preferred_time`, `preferred_date` | varchar(16), date | date yes | Demo request: `morning` / `afternoon` / `any`, optional date |
| `locale` | varchar(8) | no | `en-ca` / `fr-ca` — language of the auto-reply |
| `utm_source` … `utm_content`, `referral_code` | varchar(100) | no | First-touch source (Q-02-T06) |
| `referrer`, `landing_path` | varchar(500), varchar(300) | no | First-touch referring page (no query string) and landing path |
| `consent_marketing`, `consent_newsletter` | boolean | no | Box states (CASL). A ticked box needs `consent_at` and `consent_text_version` (`leads_consent_recorded`); a newsletter lead needs `consent_newsletter` (`leads_newsletter_needs_consent`) |
| `consent_at` | timestamptz | yes | When the consent was given |
| `consent_text_version` | varchar(32) | no | Version of the wording shown (`numo9/leads/consent.py`) |
| `status` | varchar(16) | no | `new` / `contacted` / `qualified` / `won` / `lost` / `spam` (`leads_status_valid`) |
| `assigned_to_id` | bigint → user | yes | Platform user following up |
| `notified_at`, `auto_reply_sent_at` | timestamptz | yes | Team notification and auto-reply, each once |
| `anonymised_at` | timestamptz | yes | Personal data removed by the retention job; partial index `leads_retention_due` on `created_at` where not anonymised |
| `created_at`, `updated_at` | timestamptz | no | |

### `leads_leadroutingrule` — who is told about a lead {#leads-leadroutingrule}

| Column | Type | Null | Notes |
|---|---|---|---|
| `public_id` | uuid | no | Unique |
| `name` | varchar(100) | no | |
| `type` | varchar(16) | no | Lead type or blank = any (`leads_rule_type_valid`) |
| `province` | varchar(2) | no | Province or blank = any |
| `recipients` | varchar(254)[] | no | At least one address (`leads_rule_has_recipients`) |
| `active` | boolean | no | |
| `created_at`, `updated_at` | timestamptz | no | |

### `founding_acquisitionattribution.landing_path` (Q-02-T06) {#founding-attribution-landing-path}

| Column | Type | Null | Notes |
|---|---|---|---|
| `landing_path` | varchar(300) | no | First page of the website visit (first touch, path only); blank when unknown |

## Xero import (`xero_import`, T-01) {#xero-import}

Design: [Xero importer](../architecture/xero-import.md). Batches, files, rows and mapping
decisions are described there; this section records the table that makes a re-import idempotent
and the rules every loader follows when it turns a Xero record into a Numo9 one.

### `xero_import_externalref` — a Numo9 record's identity in the source system {#xero-import-externalref}

| Column | Type | Null | Notes |
|---|---|---|---|
| `organisation_id` | bigint → `tenancy_organisation` | no | RLS (A-01) |
| `source` | varchar(10) | no | `xero` (only source today) |
| `external_type` | varchar(40) | no | What the source ID names — see the table below |
| `external_id` | varchar(255) | no | Trimmed and lower-cased (`refs.normalise_id`); never empty (`xero_ref_id_required`) |
| `target_ct_id` | integer → `django_content_type` | no | PROTECT; the Numo9 model |
| `target_id` | varchar(64) | no | The record's `public_id` |
| `batch_id` | bigint → `xero_import_importbatch` | yes | PROTECT; the import that made the link — undo (T-01-T48) removes the links of its batch |

Unique (`organisation`, `source`, `external_type`, `external_id`) (`xero_ref_unique`); index
(`organisation`, `target_ct`, `target_id`) (`xero_ref_target_idx`) for "where did this record
come from".

| `external_type` | Numo9 record | `external_id` (in order of preference) | Loader |
|---|---|---|---|
| `account` | `ledger_account` | Xero account code (the chart export carries no AccountID) | accounts (10) |
| `bank_account` | `banking_bankaccount` | Xero account code of a bank account | bank_accounts (15) |
| `contact` | `contacts_contact` | `ContactID`; else `name:` + B-01 `name_key` | contacts (20) |
| `item` | `items_item` | Item code | items (30) |
| `opening_balance` | `conversion_conversionline` | Numo9 account code the line opens | opening_balances (40) |
| `opening_invoice` | `sales_invoice` (opening) | Invoice number | open_receivables (50) |
| `opening_bill` | `purchases_bill` (opening) | B-01 `name_key` of the supplier + `:` + bill number | open_payables (55) |
| `opening_journal` | `ledger_journalentry` | Conversion session `public_id` | opening_post (58) |
| `sales_invoice`, `sales_credit_note` | `sales_invoice` / `sales_creditnote` | `InvoiceID`; else the invoice number | sales_invoices (60) |
| `receivable_payment` | `sales_customerpayment` | account code · date · amount · reference · contact `name_key`, then `#n` for the n-th identical row | receivable_payments (65) |
| `bill`, `supplier_credit` | `purchases_bill` / `purchases_suppliercredit` | `InvoiceID`; else supplier `name_key` + `:` + number | bills (70) |
| `payable_payment` | `purchases_billpayment` | as `receivable_payment` | payable_payments (75) |
| `manual_journal` | `ledger_journalentry` | `JournalID`; else journal number; else date + narration | manual_journals (80) |
| `bank_line` | `banking_banktransaction` / `banking_banktransfer` | bank account code · date · source · reference · description · contact · amount, then `#n` | bank_lines (90) |
| `asset` | `assets_fixedasset` | Asset number | fixed_assets (95) |
| `payroll_ytd` | `payroll_ytdopening` | worker `public_id` + `:` + year | payroll_ytd (98) |

### ADR note — ExternalRef matching and conversion rules (T-01-T60) {#xero-import-rules}

| | |
|---|---|
| **Status** | accepted |
| **Date** | 2026-12-07 |
| **Deliverable / task** | T-01-T60 (rules implemented by T-01-T31 … T44) |

**Context.** Xero's own conversion matches contacts by name and posts whatever does not balance
to *Historical Adjustment* (teardown §3.3, §6.11; gap #21). A migration that is run more than
once — a dry run, a resumed job, a second export after the cut-over date — must find the record
it made before, never a look-alike, and must never invent an amount to make the books balance.

**Decision — matching.**

1. A source record is found by its `ExternalRef` only (`refs.target_of`). A name, number or
   amount is **never** used to find an existing record, except as the documented fallback key
   above when Xero's export has no stable ID — and then only to find a record *this importer
   linked* under the same key.
2. One source ID is one record, always: linking the same `(type, id)` to a second record is
   refused (`xero_import.ref.conflict`); linking it again to the same record is a no-op.
3. A merge decision (T-01-T21) links the merged `ContactID` to the survivor; the merged contact
   is not created.
4. Keys built from row content (payments, bank lines) end with `#n`, the occurrence of that
   content in the file, so two genuinely identical rows stay two records and a re-import of the
   same file finds both.
5. Re-import of the same exports creates 0 records and changes 0 fields: the loader compares
   through the owning service's diff (B-03 `diff`, `normalise_row`) and writes only differences;
   a blank cell never clears a field.
6. A bank line already in the ledger that the importer did not make (e.g. entered by hand
   before the import, same account, date, amount and reference) is skipped and listed in the
   loader's `duplicates` total — never linked and never overwritten.

**Decision — conversion.**

1. Everything reaches the ledger through the owning service: C-05 for openings, C-02
   `post_journal` for journals, D-03a/D-05/D-06/E-02/E-03/E-06/F-01 for documents, payments and
   bank lines, H-01/H-04, I-01/I-03 and the N payroll YTD opening. No loader writes a
   `JournalLine` itself.
2. An opening that does not balance **blocks** the import; no balancing or suspense line is ever
   added. The tie-out (T-01-T45) must show 0.00 at the conversion date and every month-end
   before finalising (T-01-T49).
3. Tax rates map to Numo9 codes valid **on the document date** (G-01/G-02 resolver); a rate that
   has expired is never mapped to a current code. The 820 *Sales Tax* account is split into
   collected and ITC accounts by a person's decision.
4. Every automatic choice is a `MappingDecision` with its reason; a skipped decision means the
   record is not imported; a pending one uses the suggestion.
5. Every audit event written by a loader carries `import_source`, `import_batch`,
   `import_file` and `import_row` in its meta, so a posted amount can be traced to the cell it
   came from (T-01-T50).
6. Undo (T-01-T48) reverses or removes what the batch made and deletes the batch's links;
   records that existed before the import and were only linked are left as they are.

**Consequences.** Re-imports and resumed jobs are safe; the cost is that a record Xero exports
without a stable ID is matched on a content key, so an edited row in a later export is a new
record (never silently merged). Confirmed by the per-loader re-import tests
(`test_xero_import_load_*.py`: 0 created, 0 changed), `test_xero_import_refs.py` (conflict),
`test_xero_import_tieout.py`, `test_xero_import_undo.py` and `test_xero_import_property.py`
(T-01-T55).
