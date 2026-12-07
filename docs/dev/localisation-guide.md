# Localisation guide (en-CA / fr-CA)

How to add and change text in Numo9 so it works in English and French on every surface — the web
app, the website, API messages, emails, PDFs and the mobile apps. The decisions behind this guide
are in [ADR-0021](../adr/0021-i18n-architecture.md); the runtime pieces are described in
[Localisation (architecture)](../architecture/i18n.md).

!!! tip "In one line"
    Every user-visible string is a **message** with an English source text; the French goes
    through the **translation server** (or the console workbench) and is checked by **CI**.
    Never concatenate, never hard-code, never edit `fr-CA.json` by hand for a whole screen.

## 1. Where text lives

| Surface | File | How text is written |
|---|---|---|
| Web app, website, portal | `frontend/messages/en-CA.json`, `fr-CA.json` (ICU MessageFormat) | `defineMessages` + `useFormatMessage()` / `getFormatMessage()` |
| Mobile apps (Phase 7) | `mobile/locales/*.json` — **exported**, never edited | `python3 scripts/i18n/export_mobile.py` |
| API messages, enum labels | `backend/locale/{en_CA,fr_CA}/LC_MESSAGES/django.po` (gettext) | `gettext_lazy` / `numo9.i18n.errors.define(...)` |
| Emails | `backend/numo9/*/templates/email/<name>/*.{en-ca,fr-ca}.*` | one file per language and part (subject, text, MJML) |
| PDFs | `backend/numo9/*/templates/**/*.html` | `{% translate %}` / `{% blocktranslate %}` |
| Website content | the CMS (database), one locale per page | the CMS editor (X-03) |

## 2. Adding a message

### Web app (ICU JSON)

```tsx
import { defineMessages, useFormatMessage } from "@/i18n";

const m = defineMessages({
  overdue: {
    id: "sales.invoices.overdue",               // dotted lower-camel, area.screen.item
    defaultMessage:
      "{count, plural, one {# invoice is overdue} other {# invoices are overdue}}",
    description: "Banner count on the invoice list", // context for translators (required)
  },
});

function Banner({ count }: { count: number }) {
  const fm = useFormatMessage();
  return <p>{fm(m.overdue, { count })}</p>;
}
```

Then:

1. `make i18n` (or `pnpm --filter @numo9/frontend run i18n:extract` and
   `python backend/tools/check_i18n.py frontend --extracted frontend/.i18n/extracted.json --write`)
   adds the key to **both** catalogues — the French gets the English as a placeholder.
2. Write the French in `fr-CA.json` for the keys of your change (real French, Canadian usage), or
   leave the placeholder for the translator: it is reported as **missing**, never shown as a raw key
   (the English shows and a `missing_i18n_key` event is sent).
3. `node frontend/scripts/i18n-route-namespaces.mjs` refreshes the per-route catalogue map
   (`pnpm build` does it too).

Formats: never format numbers, money or dates by hand — use `@numo9/i18n-format` (`money`,
`decimal`, `percent`, `date`, `time`, `dateTime`) or the design system's formatters. Amount inputs
use `AmountInput` (`1 234,56` and `1,234.56` both accepted; `1,234` in French is never guessed).

### Backend (gettext)

```python
from django.utils.translation import gettext_lazy as _
from numo9.i18n.errors import define

INVOICE_LOCKED = define(
    "sales.invoice.locked",
    _("Invoice %(number)s is in a locked period. Choose a later date or ask an adviser."),
)
```

Then `python manage.py makemessages -l en_CA -l fr_CA --no-location --no-wrap`, write the French
`msgstr` of your new msgids, and `python tools/compile_messages.py`. (On shared branches, append only
your new entries to the `.po` files rather than committing a full re-ordering.)

### Emails and PDFs

- An email is a folder of parts per language: `subject.en-ca.txt` / `subject.fr-ca.txt`,
  `body.en-ca.txt`, `body.html.en-ca.mjml`… — add the French file next to each English one.
- PDF templates use `{% translate "Invoice" %}` / `{% blocktranslate with number=… %}`; the
  document's language comes from `DocumentLocaleResolver` (contact → Quebec rule → organisation →
  en-CA), never from the sender's interface language, and is frozen when the document is issued
  (`numo9.documents.issued`, X-02-T24).
- Formats in PDFs (X-02-T26): `{% load documents %}` then `|money:document_locale`
  (`1 234,56 $`), `|docdate:document_locale` (`7 nov. 2026`), `|date_long:document_locale`
  (`7 novembre 2026`), `|percent:document_locale` (`13 %`) and `|quoted:document_locale`
  (`« … »`). `<html lang>` is the BCP 47 tag (`fr-CA`), so prose (`p`, `.notes`, `td.text`) is
  hyphenated in the document's language; amounts (`.num`) never are. The Inter / DejaVu Sans
  fonts are embedded and carry every French glyph.
- Bilingual layout (X-02-T39): the invoice, quote, credit note and statement load
  `{% load i18n documents bilingual %}`. When the document has a second language
  (`secondary_locale`: the contact chose « bilingual », or a bilingual rendition), each
  `{% translate %}` label prints in both languages: « Facture / Invoice », stacked in table
  headers. Sentences (`{% blocktranslate %}`) stay in the document's language. In `<title>`,
  attributes and CSS, use `{% translate "…" as var %}`, which keeps one language.

## 3. ICU rules

- **Whole sentences.** One message per sentence; variable parts are arguments:
  `"Due on {date}"`, not `fm(m.due) + " " + date`. The lint rejects concatenation
  (`numo9-i18n/no-message-concat`); joining two complete messages with a separator constant
  (`const SEP = " · "`) is fine.
- **Plurals** always have `other`: `{count, plural, one {# facture} other {# factures}}`.
  `#` is the formatted number. French: `0` and `1` take the singular — let `one` cover it.
- **Gender / variants** with `select`: `{role, select, owner {…} other {…}}`.
- **Same arguments in both languages**: the French uses exactly the English's `{names}` (and
  `%(names)s` in gettext) — checked by `check_icu.py`.
- **Apostrophes**: in ICU, `'` before `{` starts quoting; write `l’ARC` with the typographic
  apostrophe (U+2019) in French.
- **French typography**: no-break space before `:`, `;`, `!`, `?`, `»` and inside `« »`;
  `1 234,56 $` (the formatter writes the no-break spaces); sentence case; *vous*.

## 4. Glossary and terminology

- English (Canada) terms: `backend/tools/glossary.toml` — *organisation*, *cheque*, *GST/HST*,
  *vacation pay*, *Province*, *Postal code*; banned: *VAT*, *annual leave*, *Organization*,
  *Check(s)*…
- French (Canada) forbidden terms: `i18n/glossary_forbidden_fr-CA.toml` — *TVA* → *TPS/TVH, TVQ*;
  *e-mail* → *courriel*; *chéque* → *chèque*; *congé annuel* → *vacances*…
- Statutory labels follow CRA / Revenu Québec French exactly (*TPS/TVH*, *TVQ*, *CTI/RTI*,
  *numéro d’entreprise (NE)*, *RPC/RRQ*, *AE*, *RQAP*, *Relevé 1*, *DPA*, *FNACC*).
- The glossary `docs/i18n/glossary_fr-CA.csv` (X-02-T02; sources in
  [French terminology sources](../i18n/sources.md)) is validated by
  `python backend/tools/glossary_csv.py`. The `avoid` variants of every **approved** row are
  fr-CA lint errors; rows still in review (`draft`, `open_question`) are warnings with
  `--with-draft`. `python scripts/i18n/tms_bootstrap.py --glossary-only` replaces the Weblate
  glossary component `glossary-fr-ca` with the CSV, so translators see the terms as hints.

Checks: `python backend/tools/check_glossary.py` (en-CA) and
`python scripts/i18n/glossary_lint.py` (en-CA + fr-CA).

## 5. Review flow

```text
developer adds keys (EN + FR draft or placeholder)
   └─► CI: missing-key report per surface, ICU lint, glossary lint (blocking: invalid ICU, banned terms)
        └─► merge → Weblate pulls main (frontend + backend components)
             └─► translators / console workbench write French (status translated)
                  └─► glossary reviewer approves (status approved)
                       └─► Weblate's bot opens the sync PR → review → merge
release/* branch: the fr-CA missing-key gate is blocking (0 missing on every surface)
```

- **Status** per key (`i18n/state/*.json`, updated by `python scripts/i18n/sync_catalogues.py`):
  *missing* → *translated* → *approved*; when the English of a translated key changes it becomes
  *needs review* until the French is edited.
- **Console workbench**: *Platform console › Translations* lists keys by status with the English
  source, the French, a screenshot of where the key appears and glossary hints; saving writes
  through the TMS (never the repository).
- **Exchange with an agency**: `sync_catalogues.py` writes XLIFF 2.0 (`build/i18n/*.xlf`);
  `--import file.xlf` brings the French back.
- **Screenshots for translators**: `node --experimental-strip-types scripts/i18n/screenshot_context.ts --upload`.

## 6. Checks to run before a pull request

| Command | What it checks |
|---|---|
| `pnpm --filter @numo9/frontend run lint:i18n` | no hard-coded text, valid ICU, plurals with `other`, no concatenation |
| `python backend/tools/check_i18n.py frontend --extracted frontend/.i18n/extracted.json` | every key in en-CA and fr-CA |
| `python backend/tools/check_icu.py` | ICU validity, argument / placeholder parity EN ↔ FR |
| `python backend/tools/check_glossary.py` and `python scripts/i18n/glossary_lint.py` | terminology |
| `python backend/tools/fr_qa.py` (`--fix` repairs) | French typography: no-break space before `:` and inside « », `13 %`, `’`, no space before `;?!`; term consistency (X-02-T47) |
| `python backend/tools/i18n_report.py` / `python manage.py i18n_report` | fr-CA counts per surface (backend, frontend, emails, PDFs, CMS, mobile) |
| `python backend/tools/i18n_report.py --area portal --fail-on-missing` | the client portal alone (frontend `portal*` ids + `numo9/portal` msgids) — must be 0 missing (X-03-T12) |
| `pnpm run lint:css` and `python tools/ci/check_logical_css.py` | logical (direction-agnostic) styles |
| `pnpm --filter @numo9/frontend run test:visual:i18n` | layouts in en-XA and fr-CA (needs approved baselines) |

## 7. Testing in other languages

- Switch with **EN | FR** in the top bar or `Alt+L`; *Profile › Language and region* sets the
  language and time format with a live preview.
- **Pseudo-locale `en-XA`** (`XA` in the switcher, dev and staging): every message accented,
  about 30 % longer and in brackets — text that stays plain English is hard-coded, and clipped
  layouts show up at once.
- **French demo organisation** (X-02-T46, dev and staging):
  `python manage.py seed_fr_demo --owner you@example.ca` creates Érablière Saint-Laurent inc.
  (Montréal, GST/HST and QST registered), with French, English and bilingual customers and a
  French revised invoice. Running it again changes nothing.
- Use logical CSS (`ms-*`, `pe-*`, `text-start`, `border-s`) so a right-to-left language can be
  added later without layout changes.

## Same text in French by design (X-03-T12)

A French message identical to the English counts as **missing** — unless it has no words of its
own (only placeholders and punctuation, e.g. `{label} ({count})`), or its key (frontend id or
backend msgid) is listed in `i18n/same-in-french.json` with the reason it is correct French
(« Documents », « Total », « Messages »…). Add a key there only for a real French word, never to
pass the gate with English left in place.

