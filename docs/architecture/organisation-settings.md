# Organisation settings and lock dates (A-05)

| | |
|---|---|
| **Deliverable** | A-05 · Org settings, fiscal year, per-module lock dates, Phase 0 (component A — Platform Core) |
| **Branch** | `feature/A-05-org-settings-locks` |
| **Code** | `backend/numo9/orgsettings/` (models, validators, service, numbering); `frontend/src/settings/` (settings navigation and frame, module gear) |
| **Libraries** | `phonenumbers` (telephone numbers, A-05-T02) |
| **Depends on** | A-01 (tenancy: `OrgOwnedModel`), A-03 (roles: advisers), A-04 (audit: `AuditedModel`) |
| **Used by** | C-02 posting engine (lock dates), documents (numbering, default terms), G-01 tax codes (home province), U-05 trial (time zone), K-09 exceptions (missing BN, missing lock date) |
| **Gaps** | gap-03 (settings deep links), gap-39 (Province / Postal code, one Tax Registrations page), gap-44 (per-module locks, attribution), gap-55 (numeric legal name) |

What Xero ships (xero_teardown §6.1, §6.8): a Canadian organisation's address form asks for
"State" and "ZIP Code" with no province picker; the Business Number lives in Financial settings
while the branding editor shows "No BN" — information split over three pages; there are only two
lock dates (both empty in the teardown organisation) and no per-module lock; the system removed
"GST Type" with no user attribution; a statement header printed a number as the legal name.

## Organisation settings (A-05-T01)

`OrganisationSettings` is the one settings row of an organisation (`orgsettings_one_per_org`):

| Group | Fields |
|---|---|
| Who | `legal_name` (as registered, printed on statements and tax forms), `display_name` (required), `industry`, `structure` (sole proprietorship, partnership, corporation, non-profit, registered charity, co-operative, trust, other) |
| Where | Mailing address and physical address, each `attention`, `line1`, `line2`, `city`, `province`, `postal_code`, `country` (CA by default); `physical_same_as_mailing` (true by default: the physical address follows the mailing one) |
| Contact | `phone`, `email`, `website` |
| Accounting | `fye_month` / `fye_day` (31 December by default; 29 February means the last day of February), `base_currency` (**CAD by default, locked after the first posting** — R-01-T06: not editable in the settings form; `numo9.currencies.base.change_base_currency` changes it while no journal has been posted, and refuses afterwards with the date and number of the first posted journal; the database accepts ISO codes only — `orgsettings_base_currency_iso`), `time_zone` (IANA name), `time_format` (12 h / 24 h on the organisation's documents and emails — each person still sees their own preference in the app) |
| Default terms | `sales_terms_type` / `sales_terms_days`, `purchase_terms_type` / `purchase_terms_days` — *n* days after the document date, *n* days after the end of the document month, the *n*th of the following month, the *n*th of the current month (30 days after the document date by default; 0–365 days, or a day 1–31) |

Rules:

- **Read it with `get_settings()`** (`numo9.orgsettings.service`): the row is created on first use
  from the organisation (display name, time zone; the name becomes the legal name only when it has
  letters — an imported "1001633222" is not a legal name, gap-55).
- **Display name and time zone are mirrored** onto `tenancy.Organisation` (`name`, `time_zone`) in
  the same transaction: the directory, the org switcher, the audit log and scheduled jobs read the
  organisation; the settings page is the one place to change them.
- **Every change is audited** (`AuditedModel`): `orgsettings.organisationsettings.created` /
  `.updated` with old → new values, attributed to the person or to `System: <job>` (gap-44).
- `printed_name` — the legal name, else the display name; `address("mailing" | "physical")`.

## Validation (A-05-T02)

`save()` tidies the input (surrounding spaces, upper-case province, country and postal code, the
locked currency) and then reports **every** problem at once as a `ValidationError` keyed by field,
each with a stable code — the settings form shows them inline (A-05-T11).

| Field | Rule | Code |
|---|---|---|
| `legal_name` | Must contain letters: "1001633222", "123-456" or "#1" are refused, "1001633222 Ontario Inc." is fine (gap-55) | `orgsettings.legal_name.numeric` |
| `*_province` (Canada) | One of AB, BC, MB, NB, NL, NS, NT, NU, ON, PE, QC, SK, YT (`validators.Province`) | `orgsettings.province.invalid` |
| `*_postal_code` (Canada) | Canada Post format `A1A 1A1` (no D, F, I, O, Q, U; no W or Z first); typed in any case, with or without the space; stored as `M5X 1A9` | `orgsettings.postal_code.invalid` |
| `*_postal_code` + `*_province` | [EXTRA] The first letter belongs to the province: A NL · B NS · C PE · E NB · G H J QC · K L M N P ON · R MB · S SK · T AB · V BC · X NT/NU · Y YT | `orgsettings.postal_code.province_mismatch` |
| `*_country` | Two-letter ISO code; an address outside Canada keeps its own region and postal code (no Canadian rules) | `orgsettings.country.invalid` |
| `phone` | Parsed by `phonenumbers` as Canadian unless it starts with `+`; must be a valid number; stored as E.164 (`+14165550123`) | `orgsettings.phone.invalid` |
| `fye_day` | A day the month has | `orgsettings.fye_day_invalid` |
| `*_terms_days` | 0–365 days, or a day 1–31 for the "of the month" terms | `orgsettings.terms_day_invalid` |

The physical address is checked only when it is separate (`physical_same_as_mailing` false).

## Tax registrations (A-05-T03)

Every statutory number lives in one place — `TaxRegistration`, shown on the one Tax Registrations
page (A-05-T12) — instead of Xero's split across organisation details, financial settings and the
GST/HST settings (gap-39). One row per registration and period:

| `type` | What | Stored as | Shown as | Check |
|---|---|---|---|---|
| `bn` | Business Number | `123456782` | `123456782` | 9 digits, [EXTRA] Luhn check digit (not `000000000`) |
| `rt` | GST/HST program account | `123456782RT0001` | `123456782 RT 0001` | A valid BN + the type's own letters + a reference 0001–9999 |
| `rp` | Payroll program account | `123456782RP0001` | `123456782 RP 0001` | as RT |
| `rc` | Corporate income tax program account | `123456782RC0001` | `123456782 RC 0001` | as RT |
| `qst` | Quebec QST number | `1234567890TQ0001` | `1234567890 TQ 0001` | 10 digits + TQ + a reference 0001–9999 |
| `pst_bc` | British Columbia PST | `PST-1234-5678` | `PST-1234-5678` | 8 digits (the `PST` prefix is optional when typed) |
| `pst_sk` | Saskatchewan PST | digits | digits | 6–10 digits (no published check digit) |
| `rst_mb` | Manitoba RST | digits | digits | 6–10 digits (no published check digit) |

Input is forgiving (spaces, dashes, lower case). Other fields: `effective_from` / `effective_to`
(either may be open; the end is never before the start — also a database check),
`status` (`pending` "Applied for", `active` "Registered", `closed` "Closed") and
`cra_approval_ref` (the reference of the CRA or Revenu Québec approval letter).

Rules (`TaxRegistration.clean`, codes `orgsettings.registration.*`):

- **One BN at a time**: Business Number periods may not overlap; the same program account (same
  number) may not be registered twice for overlapping dates — several RT accounts (RT0001, RT0002
  for a branch that files separately) are fine (`overlap`).
- **Program accounts carry the organisation's BN**: an RT/RP/RC number must start with the BN
  registered for the same dates, and a BN must match the program accounts already there
  (`bn_mismatch`).
- A soft-deleted registration no longer blocks anything.
- **Attribution**: every change is in the audit log (`orgsettings.taxregistration.*`) with old →
  new values and the person or `System: <job>` who made it — no silent "GST Type – removed"
  (gap-44).
- Not here yet: "a Quebec organisation needs a QST number" is a prompt on the registrations page
  (A-05-T12) and an exceptions-engine rule (K-09), not a save rule.

## Lock dates (A-05-T04)

Xero has two lock dates for the whole file (both empty in the teardown organisation). Numo9 has
**one lock per module and level** — `LockDate(module, level, date, reason)`, one row per
organisation, module and level (`orgsettings_lock_one_per_module_level`):

| Module (`module`) | Covers |
|---|---|
| `gl` General ledger | Manual journals and every posting to the ledger |
| `ar` Sales and accounts receivable | Invoices, credit notes, customer payments |
| `ap` Purchases and accounts payable | Bills, supplier credits, supplier payments |
| `bank` Bank | Bank transactions, transfers, reconciliation |
| `payroll` Payroll | Pay runs and payroll journals |
| `tax` Sales tax | GST/HST, QST and PST returns (set when a return is filed, G-03-T07) |

| Level (`level`) | Stops |
|---|---|
| `advisers_only` "Everyone except advisers" | Everyone but the advisers — accountants of an assigned practice (A-03) |
| `everyone` "Everyone" | Advisers too |

So "AP locked, GL open" or "locked for the client at 30 June, for the accountant at 31 March" are
both one row each. Rules (codes `orgsettings.lock.*`):

- `date` empty = not locked at that level. Changes dated **on or before** the date are refused —
  the lock service (A-05-T05) applies it in the organisation's time zone.
- **Moving a lock back needs a reason** (`reason_required`): an earlier date, or removing it,
  reopens closed periods. `set_lock(date, reason)` sets both for one change.
- **Levels in order** (`levels_out_of_order`): the everyone date is never later than the
  advisers-only date of the same module — an adviser is never locked out of more than the client.
- Module and level of a row never change (`immutable`): set another lock instead.
- **History via audit**: every change is an `orgsettings.lockdate.created` / `.updated` event with
  old → new `date` and `reason` and its author or `System: <job>`; the record history drawer
  (A-04-T10) reads it (`object_type = orgsettings.LockDate`, `object_id` = the lock's public id).

## Lock service (A-05-T05)

`numo9.orgsettings.locks`: `check_lock(organisation, module, date, user)` → `LockViolation(module,
level, date)` or `None`; `assert_not_locked(...)` raises `LockedPeriod` — HTTP **409**,
`{"detail": "The Sales and accounts receivable lock date is 2026-03-31 (everyone): changes dated
on or before it are refused. Date it after 2026-03-31, or ask someone who manages lock dates.",
"code": "lock.violation", "lock": {"module", "level", "date"}}`.

| Rule | |
|---|---|
| On or before | a change dated on or before the lock date is refused; after it is allowed |
| Organisation-local | a date-time is converted to the organisation's time zone first (22:30 on 31 March in Toronto is the 31st, even though it is 1 April in UTC) |
| Levels | `everyone` stops everybody; `advisers_only` stops everybody except **advisers** — staff of a practice actively assigned to the organisation, with access to it, as practice admin, accountant, reviewer or payroll specialist (read-only staff are not advisers). A system change (no user) is stopped like everyone |
| GL applies everywhere | a module's own lock **and** the GL lock apply; when both stop the change, the module's own lock is named |
| No caching | every check reads the database — a lock set a moment ago applies at once |

Tests: `backend/tests/test_orgsettings_lock_service.py` (incl. a property test: refused ⇔ date ≤ lock).

### Hooks: posting engine and document save (A-05-T06)

`numo9.orgsettings.locks.LockGuardMixin` — a model declares `lock_module` and `lock_date_field`
(and, if not every save counts, `lock_applies(stored)`): saving checks the **new** date and, when
an existing record's date changes, the **old** one (moving a document out of a locked period is a
change in that period); deleting checks the stored date. The person is the audit context's (the
request's user; a system job is stopped like everyone).

- **Journal entries** (C-02): `lock_module = "gl"`; the check runs when an entry **becomes
  posted** — a draft dated in a locked period may be kept and edited but not posted; Posted →
  Reversed (status only) is allowed, the reversal being a new entry checked on its own date.
- **Documents** (invoices, bills… as modules arrive): the same mixin with their module (`ar`,
  `ap`, …); drafts usually don't count (`lock_applies`).

Tests: `backend/tests/test_orgsettings_lock_hooks.py`.

### Lock impact preview (A-05-T07) [EXTRA]

`GET /api/v1/o/<org>/settings/lock-dates/impact?module=gl&date=2026-03-31`
(`organisation.settings.manage`) → `{"module", "date", "items": [{"module", "kind", "label",
"count"}], "total"}`: the records **not yet posted** dated on or before the date — after locking
they can't be posted without moving the lock back. Sources register with
`numo9.orgsettings.impact.register_impact(module, kind, label, count)`; Phase 0 has `gl` /
`journals` (draft or awaiting approval); AR, AP, bank, payroll and tax add theirs as they arrive.
A module's preview lists its own sources; the GL preview lists **every** module's (the GL lock
stops them all).

Tests: `backend/tests/test_orgsettings_lock_impact.py`.

## Numbering (A-05-T08)

`NumberingSequence(doc_type, prefix, next_number, padding)` — one per organisation and document
type (`orgsettings_numbering_one_per_doc_type`). A number is `prefix` + `next_number` padded with
zeros to `padding` digits; a number longer than the padding just grows.

| `doc_type` | Default pattern | Used by |
|---|---|---|
| `invoice` | `INV-0001` | D-03a invoices (allocated at approval) |
| `credit_note` | `CN-0001` | D-04 credit notes |
| `quote` | `QU-0001` | D-02 quotes |
| `purchase_order` | `PO-0001` | E-01 purchase orders |
| `contact` | `C-0001` | B-01 contact numbers (allocated when a contact is saved without one) |

Plain numbers (`101`) are `prefix=""`, `padding=1`. Prefixes use letters, digits and `- / _ . #`
(≤ 10 characters); padding 1–10; `next_number` ≥ 1 (also database checks). Manual journals keep
their own gap-free sequence (C-02) and cheques one per bank account (E-06).

**Allocation** — `numo9.orgsettings.numbering.allocate_number(doc_type)`:

```mermaid
sequenceDiagram
    participant A as Approval (transaction A)
    participant B as Approval (transaction B)
    participant S as numbering sequence row
    A->>S: SELECT … FOR UPDATE (locks the row)
    B->>S: SELECT … FOR UPDATE (waits)
    A->>S: next_number := next_number + 1 → INV-0042
    A-->>S: COMMIT (lock released)
    S-->>B: row with next_number 43
    B->>S: next_number := 44 → INV-0043
```

- **Unique**: the row lock serialises allocations of one document type (tested with 8 threads ×
  25 documents on PostgreSQL: 200 distinct, contiguous numbers).
- **Gap-free**: the increment is part of the caller's transaction — a document that fails to save
  rolls its number back and the next document gets it. Allocate as late as possible (at
  approval) so the lock is held briefly.
- The row is created on first use with the default pattern (`get_sequence()`); two first uses at
  once are settled by the unique constraint (a savepoint keeps the caller's transaction usable).
- **Audit**: a person changing the prefix, padding or next number is an
  `orgsettings.numberingsequence.updated` event; allocations are not (the document's own creation
  is). Lowering `next_number` is allowed (a typo can be fixed); documents keep their own unique
  number constraint (D-03).

## Settings API (A-05-T09)

Under `/api/v1/o/<org>/` — reading `organisation.profile.view` (every role), changing
`organisation.settings.manage` (owners, admins); feature `CORE`. Models validate and audit every
change; their errors come back as **400** with the field and the message (e.g. a numeric-only
legal name, an invalid BN, a lock moved back without a reason, levels out of order). OpenAPI
operation ids `settings_*` (`/api/schema/`).

| Method and path | What |
|---|---|
| `GET / PATCH settings` | The organisation settings (A-05-T01); `base_currency` is CAD, read-only; `printed_name` read-only |
| `GET / POST settings/registrations` | Tax registrations (A-05-T03); 201 on add |
| `GET / PATCH / DELETE settings/registrations/<id>` | One registration; DELETE is a soft delete (204); another organisation's id is 404 |
| `GET settings/lock-dates` | Every module × level: `[{module, module_label, advisers_only: {date, reason, updated_at}, everyone: {…}}]` |
| `PATCH settings/lock-dates` | `{module, level, date | null, reason}` — set, move or remove one lock; answers the whole matrix |
| `GET settings/lock-dates/impact?module=&date=` | Impact preview (A-05-T07) |
| `GET settings/numbering` | Every document type's sequence: `doc_type`, `prefix`, `next_number`, `padding`, `preview` |
| `PATCH settings/numbering` | `{doc_type, prefix?, next_number?, padding?}` |

Tests: `backend/tests/test_orgsettings_api.py`.

## Settings shell and module gears (A-05-T10, gap-03)

Xero sends every module's "Settings" link to one generic hub page. In Numo9 every settings
section has its own URL and every module's gear opens the section that configures it.

**Sections** — `/o/:org/settings/<section>`, in the route registry's order
(`frontend/src/routing/routes.ts`, wireframe 04-settings): General · Tax registrations · Lock dates
· Users and roles · Email domain · Subscription · Numbering · Custom fields · Audit log · Package
and features. Each registry entry of a section has a `sectionLabel` (the short name in the
navigation and the breadcrumb, "Lock dates"); `settingsSections()` lists them.

**Frame** — `SettingsLayout` wraps every settings page (the placeholders of `[...module]` and the
real screens: users and roles, audit log, package and features): `SettingsNav` on the left from
768 px — every section as a deep link, the current one `aria-current="page"` — and above the
content as a wrapping list on phones (no sideways scroll at 360 px). The breadcrumb reads
*Organisation / Settings / Lock dates*, with *Settings* linking to General. A new settings screen
replaces its placeholder and keeps the frame:

```tsx
<AppShell org={org} modulePath="settings/lock-dates">
  <SettingsLayout org={org} section="settings/lock-dates">
    <LockDatesScreen org={org} />
  </SettingsLayout>
</AppShell>
```

**Module gears** — a module's registry entry names its section in `settings`; the shell shows a
gear link ("Contacts settings") at the end of the breadcrumb bar that opens it:

| Module | Gear opens |
|---|---|
| Contacts | Custom fields |
| Accounting → Chart of accounts | General (fiscal year end, base currency) |
| Accounting → Journals | Lock dates |

Home and Documents have no settings section yet, so no gear (A-06 adds the documents section).
Later modules add theirs the same way (Sales → numbering and invoice settings, Tax →
registrations, Payroll → payroll settings).

**Tests** — `frontend/e2e/gap-03.spec.ts` (Playwright): every section renders on its own URL with
the full navigation and itself marked; clicking through the navigation lands on each section; the
360 px page has no serious axe finding and no sideways scroll; each gear links to and opens its own
section and no two modules share one generic page. Unit: `SettingsNav.test.tsx`,
`AppShell.test.tsx`.

## General settings page (A-05-T11)

Settings → General (`/o/:org/settings/general`, `frontend/src/settings/general/`): organisation
(display and legal name, industry, business structure), **mailing address** (street, city,
**Province picker** — provinces and territories grouped, in the reader's language — and
**Postal code** masked to `A1A 1A1` as typed), contact (telephone, email, website), **fiscal
year end** (month, day) and **time zone** (Canadian zones); base currency shown read-only (CAD).
Client rules show under the field before any request (display name required, postal code
format, day 1–31, email shape); the server's rules come back on the field from the 400
(numeric-only legal name, postal code ↔ province…). Form kit: error summary, sticky save bar,
unsaved-changes guard.

Tests: `frontend/e2e/settings-general.spec.ts`.

## Tax registrations page (A-05-T12, gap-39)

Settings → Tax registrations (`/o/:org/settings/registrations`): the **one** page for every
statutory number — BN, its program accounts (RT, RP, RC) and provincial numbers (QST, PST BC/SK,
RST MB). A repeater: one editable row per registration (type, number, effective from / to,
status), saved on its own with the server's rules shown on the row's field (BN check digit,
BN ↔ program account, overlapping periods), removed (soft), and a **History** drawer per row
(A-04-T10, `orgsettings.TaxRegistration`). No other page edits tax registrations (until G-06
extends this page with sales-tax settings).

Tests: `frontend/e2e/settings-registrations.spec.ts`.

## Lock dates page (A-05-T13, flow F6)

Settings → Lock dates (`/o/:org/settings/lock-dates`): a matrix of the six modules × the two
levels (*Everyone except advisers*, *Everyone*); each cell shows its date or "Not locked" (the
button's accessible name starts with that text). Choosing a cell opens a dialog with:

- the **date** (empty = remove the lock);
- the **impact preview** (A-05-T07), refreshed as the date changes: "3 records not posted are
  dated on or before 2026-06-30: after locking, they can't be posted unless the lock moves
  back", with the count per source;
- the **reason**, required (client and server) when the lock moves back or is removed.

Saving updates the matrix and announces it; the server's rules (e.g. the *everyone* lock later
than the *advisers* lock) show in the dialog. The organisation's **other owners and admins are
notified** (event `settings.lock_changed`, category *Account and system*, link to the page) —
flow F6's "notification to org admins"; the audit entry comes from the model (A-05-T04).

Tests: `frontend/e2e/settings-lock-dates.spec.ts`, `backend/tests/test_orgsettings_api.py`
(`test_lock_change_notifies_the_admins`).

## Attribution: no silent system change (A-05-T14, gap-44)

Every settings record — `OrganisationSettings`, `TaxRegistration`, `LockDate`,
`NumberingSequence` — is an `AuditedModel`, so the actor of each change comes from the audit
context (A-04-T04): the signed-in person in a request, or **`System: <job label>`** inside a
background job, with the job's id, task and the person who started it in `meta.job`.

`backend/tests/test_orgsettings_attribution.py` (marker `gap-44`, run by the CI gap-tests job)
replays Xero's "Edited by System Generated on 5 Jan 2026 at 16:33PM — GST Type – removed": a job
labelled *Close GST/HST registration* closes the RT account, sets the Tax lock and edits the
settings. It proves that

- each of the three changes is one audit event attributed to `System: Close GST/HST registration`
  (never a bare "System" or "System Generated"), with the job and its starter;
- the audit log API (`?user=system`) and the registration's record history show that label;
- the CSV export prints it with a real 12-hour (`p.m.`) or 24-hour time per the viewer's
  preference — never `16:33PM`;
- the same change made by a person names the person.

## Translations and Canadian terminology (A-05-T15)

Every string of the organisation-settings module ships in **en-CA and fr-CA**: the backend
`orgsettings` messages (field labels, validation errors, lock violations, impact preview text) in
`backend/locale/fr_CA/LC_MESSAGES/django.po`, and the settings shell, General, Tax registrations,
Lock dates and navigation keys in `frontend/messages/fr-CA.json`. No entry is left empty or fuzzy.

Terminology follows the Canadian glossary (CI glossary lint): *GST/HST*, *QST*, *business number
(BN)*, *program account*, *fiscal year end*, *lock date*; French uses Revenu Québec / ARC terms
(*TPS/TVH*, *TVQ*, *numéro d'entreprise (NE)*, *compte de programme*, *fin d'exercice*,
*date de verrouillage*). Xero's "Tax" / "GST" / "Financial settings" wording is not used.

Tests: `frontend/e2e/settings-i18n.spec.ts` (each settings page renders in French with no
English leftovers and passes axe), `backend/tests/test_orgsettings_api.py`
(`test_french_reader_gets_french_errors`), and the frontend `check_i18n` parity check.
