# ADR-0021: i18n architecture — two locales (en-CA, fr-CA) plus the en-XA pseudo-locale, ICU JSON / gettext .po / XLIFF 2.0, user → organisation → browser precedence, no locale in app URLs, English fallback that is logged, logical CSS for a later RTL locale

| | |
|---|---|
| **Status** | proposed — becomes accepted when the X-01 pull request is merged |
| **Date** | 2026-12-07 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | X-01-T01 (the Phase 6 plan calls it "ADR-005"; repository numbering is sequential and ADR-0005 is already the partitioning decision, so it is ADR-0021 — renumber on merge if another ADR takes the number first). Builds on A-10-T13 (next-intl, pseudo-locale), A-10-T14 (backend locale middleware, error catalogue), S-01-T10 (missing-key and glossary gates). |

## Context and problem statement

Since Phase 0 every screen ships with English (Canada) and French (Canada) keys (Plan §5.3
rule 5), but the pieces grew per deliverable: the web app resolves its locale from a cookie, the
API from the user's `locale`, documents from `Contact.language`, emails from the organisation's
`locale`; formatting lives in `@numo9/ui` (web) and `numo9.documents.formatting` (PDFs); the
missing-key gate is report-only for French. Phase 6 (X-01, X-02, X-03) fills and enforces French
on every surface — app, API messages, emails, SMS, PDFs, website, portal, mobile — so the rules
that every surface follows have to be written down once: which locales exist, where messages
live and in which format, how a request or a document picks its locale, what URLs look like,
what happens when a message is missing, and how the layout stays ready for a right-to-left
language (Gap #61).

## Decision drivers

1. **Recipient's language, not the sender's** — documents and emails follow the contact (Phase 6
   §1.2 rule 5; Bill 96: Quebec contacts default to French).
2. **One message syntax everywhere** — ICU MessageFormat for plurals/select (no `"1 factures"`),
   full-sentence keys, never concatenation.
3. **Git is the source of truth** — translators never edit code, but catalogues stay in the
   repository and the product builds without the translation server (TMS downtime risk).
4. **Identical formats on every surface** — `1 234,56 $`, `7 novembre 2026`, `16 h 33` the same in
   the browser, the PDF and the email (gap-17, gap-44).
5. **Never show a raw key** — a missing French message must degrade to English and be seen by
   the team.
6. **Stable deep links** — an app URL works for every user whatever their language.
7. **No layout rewrite for a future `ar` locale** (Gap #61).

## Considered options

1. **Per-surface conventions as they are** (cookie in the web app, `Contact.language` in
   documents, `Organisation.locale` in emails), documented only.
2. **One precedence model and one catalogue model for all surfaces** (this ADR).
3. **Locale in every URL** (`/fr/o/<org>/…`) driven by Next.js i18n routing.

## Decision outcome

**Chosen option:** "One precedence model and one catalogue model" (2), because it is the only
option that meets drivers 1, 4 and 6 together; option 1 keeps the inconsistencies the phase
must remove and option 3 breaks deep links and doubles the route tree.

### Locales

| Code (BCP 47 / web) | Stored (Django, DB) | gettext dir | Use |
|---|---|---|---|
| `en-CA` | `en-ca` | `en_CA` | Source language, default, fallback |
| `fr-CA` | `fr-ca` | `fr_CA` | Full translation, fr-CA formats |
| `en-XA` | — (never stored) | — | Pseudo-locale for QA: en-CA text accented, +30 % length, in brackets; selectable only where `NUMO9_PSEUDO_LOCALE=1` or outside production |

- Choices in the database are the lower-case Django codes (`accounts.Locale`); every API accepts
  any casing / `_` form and normalises (`numo9.i18n.locale.normalise_locale`); unsupported values
  are rejected (whitelist — locale parameter injection is not possible).
- `bilingual` is not a locale: it is a document-language option (primary + secondary locale,
  `DocumentLocaleResolver`).
- Adding a locale (e.g. `ar`) = a code in `LOCALES` / `SUPPORTED`, a catalogue file per surface,
  `dir="rtl"` on `<html>`; nothing else changes (see RTL-readiness).

### Catalogue formats

| Surface | Format | File(s) | Extraction |
|---|---|---|---|
| Web app, website, portal | ICU MessageFormat JSON, nested dotted lower-camel keys (`area.screen.item`) | `frontend/messages/{en-CA,fr-CA}.json` | `formatjs extract` from `defineMessages` |
| Mobile (Phase 7) | the same ICU JSON, exported | `mobile/locales/{en-CA,fr-CA}.json` | `scripts/i18n/export_mobile.py` (X-01-T25) |
| Backend: API messages, enum labels, emails, PDFs, SMS | gettext `.po` (Python `%(name)s` placeholders; `ngettext` for plurals) | `backend/locale/{en_CA,fr_CA}/LC_MESSAGES/django.po` | `manage.py makemessages -l en_CA -l fr_CA --no-location --no-wrap` |
| CMS content (website, packages) | database fields per language (`*_fr`) | — | `i18n_report` counts them |
| Exchange with translators / TMS | XLIFF 2.0 | `build/i18n/*.xlf` (generated, not committed) | `scripts/i18n/sync_catalogues.py` (X-01-T13) |

- English is the source text (`defaultMessage` = en-CA value; gettext msgid = English).
- Translation **status** per key (`translated`, `needs_review`, `approved`) and the hash of the
  English source the French was made from are kept in `i18n/state/<surface>.json`; when the
  English changes, the French entry becomes `needs_review` (X-01-T13).
- ICU validity, placeholder parity between English and French, concatenation bans and the
  glossary (forbidden terms per locale) are lint gates (X-01-T15, X-01-T16).

### Precedence rules

**UI (web app, API messages)** — `numo9.i18n.locale.LocaleResolver`, first match wins:

1. the signed-in **user's** `locale` (profile, top-bar switcher — `PATCH /api/v1/me`);
2. the `numo9_locale` **cookie** — the choice made on this browser before signing in;
3. the **organisation's** `default_ui_locale` (an organisation-scoped page without a user's
   choice, e.g. a portal or pay page; also the default `locale` of users invited to it);
4. the browser's **`Accept-Language`** (`fr`, `fr-FR` → fr-CA; q=0 ignored);
5. **en-CA**.

The DRF/Django middleware sets `request.locale` and activates the Django translation for the
request; responses carry `Content-Language` and `Vary: Accept-Language, Cookie`.

**Documents, emails, SMS to a contact** — `numo9.i18n.documents.DocumentLocaleResolver`
returns `{primary, secondary?}`:

1. the **contact's** explicit document language (`en-CA`, `fr-CA`, or `bilingual` → primary =
   organisation's document locale, secondary = the other one);
2. a contact **in Quebec** without an explicit choice → `fr-CA` when the organisation's
   `qc_contacts_default_fr` is on (the default);
3. the **organisation's** `default_document_locale`;
4. **en-CA**.

A document's language is **frozen at issue** and recorded on the document/revision; reprinting
uses the recorded language unless the user explicitly regenerates it (X-02). Revision numbers
(`101-1`), codes, SKUs, account numbers and stored amounts/dates are never localised (stored as
ISO dates and decimals).

**Work without a request** (jobs, notifications to a user): the recipient user's locale, else the
organisation's `locale`, else en-CA (`locale_for`).

### Formatting

- Backend: `numo9.i18n.fmt` on **Babel** (CLDR): money, decimal, percent, date short/long, time,
  date-time in a time zone, accounting negatives `(1 234,56 $)`.
- Frontend: `@numo9/i18n-format` on `Intl.*`, same functions and names.
- Both are checked against one fixture file, `packages/i18n-format/i18n_format_cases.json`
  (Vitest and pytest). Space characters are normalised in both: in numbers, amounts and
  percentages the group separator and the space before `$` / `%` are U+00A0 (no U+202F, whose
  use differs between ICU versions and browsers); times use plain spaces (`16 h 33`,
  `4:33 p.m.`).
- Amount input accepts `1 234,56`, `1234,56`, `1,234.56`, `1234.56`; an input that could be
  read both ways (`1,234` in fr-CA) is never guessed — the field shows a hint (X-01-T08).

### URL strategy

- **App** (`/o/<org>/…`, `/account/…`, `/console/…`): no locale segment; the locale comes from the
  precedence above. Deep links are identical for every user.
- **Public website**: sub-path per language with localised slugs (`/en/pricing`, `/fr/tarifs`),
  `hreflang` alternates, one sitemap per language, a suggestion banner (never a forced redirect)
  when `Accept-Language` differs from the page (X-03).
- **API**: no locale in the URL; `Accept-Language` or the user's locale decides message
  language; machine fields (`code`) never change with the language.

### Fallback policy

- Frontend: a key missing in fr-CA renders the **en-CA value** (never the raw key); the first
  occurrence per key and route in a session sends a `missing_i18n_key` event (key + route) that
  the backend forwards to Sentry, rate-limited (X-01-T19).
- Backend: gettext falls back to the English msgid by construction.
- CI: the missing-key gate is **blocking for fr-CA on `release/*`** branches (report-only on
  feature branches, where other deliverables add keys in parallel), with a per-surface report
  artefact (backend, frontend, emails, PDFs, CMS, mobile) (X-01-T14).
- A release requires `i18n_report` = 0 missing on every surface (phase exit).

### RTL-readiness (Gap #61)

- `<html lang dir>` set from the locale; mixed-language fragments carry their own `lang`
  (e.g. "Français" in the language switcher).
- Styles use **logical** properties / Tailwind logical utilities (`ms-*`, `me-*`, `ps-*`, `pe-*`,
  `start-*`, `end-*`, `text-start`, `border-s`); physical left/right is a lint error in new code
  (stylelint-use-logical on CSS, `tools/ci/check_logical_css.py` on Tailwind classes with a
  ratchet baseline, X-01-T21), with icons that imply direction mirrored by CSS.
- No string is built by concatenation (word order differs between languages).

### Translation management system

**Weblate** (self-hosted, Docker, GPL-3.0 — used as a service, no distribution) is chosen over
Tolgee: it is Git-native (pulls the catalogues from the repository and opens pull requests with
a bot account, so Git stays the source of truth — driver 3), reads ICU JSON, gettext `.po` and
XLIFF 2.0 natively, and has glossaries, translation memory, screenshots and a REST API (used by
the translator workbench, X-01-T23, and the screenshot-context script, X-01-T24). Tolgee's
strength is in-context editing in the running app; its repository sync is a CLI push/pull rather
than PRs. Deployment: `infra/tms/` (X-01-T02).

### Consequences

- Good: every surface answers "which language?" the same way; French documents for a Quebec
  customer no longer depend on who sends them; English never ships as a raw key.
- Good: catalogues build without the TMS; the TMS can be replaced without code changes.
- Bad: two catalogue formats (JSON and `.po`) — mitigated by one sync script, one report and one
  XLIFF exchange format.
- Bad: Babel and `Intl` differ in whitespace by ICU version — mitigated by the shared fixture
  file and the whitespace normalisation above.
- Bad: blocking only on `release/*` lets feature branches add untranslated keys — intended (they
  are translated in X-02 before release), visible in the per-surface report.

### Confirmation

- Unit matrix of the UI precedence (8 cases) and of the document resolver (pytest).
- Shared format fixture passes in Vitest and pytest.
- CI: missing-key gate (blocking on `release/*`), ICU validity lint, glossary lint, logical-CSS
  check; `manage.py i18n_report` at phase exit.

## Pros and cons of the options

### Option 1 — per-surface conventions

- Good, because nothing changes.
- Bad, because documents follow the sender's or the organisation's language, not the contact's;
  formats differ between web and PDF; no single report of what is missing.

### Option 2 — one model (chosen)

- Good, because one precedence, one format library per runtime with shared fixtures, one report.
- Bad, because a few existing call sites move to the resolvers over Phase 6 (X-02 tasks).

### Option 3 — locale in every URL

- Good, because the language is visible and cacheable per URL.
- Bad, because shared deep links open in the sender's language, every route exists twice, and a
  user's profile choice is overridden by whatever link they followed.

## More information

- Phase 6 plan, §1.2, §3, X-01 card; Plan v2 §1.7 (Language), §5.3 rule 5.
- Developer how-to: [Localisation guide](../dev/localisation-guide.md) (X-01-T26).
- Revisit when a third locale (e.g. `ar`) is scheduled.
