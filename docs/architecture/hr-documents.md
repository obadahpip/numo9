# HR documents & letters (M-05)

App `numo9.hrdocs` (People: HR), kept apart from `numo9.people` (the worker master). It owns letter
templates, the merge-field registry with its sandboxed renderer, the Letter PDF and generated
letters. User guide: [HR letters](../user-guide/hr-letters.md); wireframes: M-05 section of
[the wireframes](../design/wireframes.md).

## Data

| Model | Kind | What it holds |
|---|---|---|
| `LetterTemplate` | OrgOwned, audited, RLS | `key` (names a template across languages), `letter_type`, `language` (en-ca / fr-ca), `name`, `subject`, `body`, `version` (bumped when subject or body change), `is_builtin`, `i18n_key`, `active`, soft delete. Unique (organisation, key, language) among live rows |
| `GeneratedLetter` | OrgOwned, audited, RLS | worker, template + `template_version`, `letter_type`, `language`, rendered `subject`, the PDF (`files.Document`) and `file_name`, `inputs` typed in, `emailed_to`, `email_message` |

Built-ins come from `numo9/hrdocs/data/builtin_templates.json`: five English templates and, per
key, a French **slot** (empty subject and body, French name from the catalogue) created by
`seed.ensure_builtin_templates(organisation)` the first time the templates are listed. Seeding is
idempotent and never overwrites an edited or archived built-in.

## Merge fields and the sandbox (`numo9.hrdocs.merge`)

A template is plain text with tags `{{ group.field }}`. Nothing else is interpreted — no Django or
Jinja template language, no attribute access, filters or expressions — so a template can't run
code or read anything the registry doesn't expose.

- `REGISTRY` — 28 fields in 7 groups (worker, position, manager, salary, dates, org, letter); each
  has a resolver, a kind (text, date, money, multiline) and whether it can be typed in.
- `FORBIDDEN` — SIN, bank numbers and date of birth: refused with their own message.
- `validate(text)` → refusals (`hrdocs.merge.unknown`, `.forbidden`, `.syntax` for `{% %}` /
  `{# #}`, `.unclosed`); `LetterTemplate.clean()` refuses a bad subject or body.
- `resolve(context, keys)` — values formatted in the letter's language; `None` means missing.
- `render_html` / `render_text` — one pass; template text and values are HTML-escaped, a value is
  never read again as a template.
- `missing_fields(texts, context)` — the fields used without a value, with a hint per field.

**Seam — compensation.** The worker master has no pay rate yet (pay rates belong to N-02 / N-03).
Salary fields take the value typed in for the letter, else the answer of a provider payroll
registers:

```python
from numo9.hrdocs.merge import Compensation, register_compensation_provider

@register_compensation_provider
def payroll_pay(worker, day):
    return Compensation(annual_salary=..., hourly_rate=..., pay_frequency="biweekly")
```

## PDF (`numo9.hrdocs.pdf`)

`render_letter_pdf(template, context)` renders `hrdocs/letter.html` through the A-10 pipeline
(`numo9.documents.pdf`: locale, demo watermark hook, `data:`-only URL fetcher). The letter has its
own page rule — Letter, **0.75 in margins** (the M-05 card) — instead of the 1 in baseline of
invoices; the letterhead uses the organisation's email-branding accent colour (black by default),
a logo only when it is a `data:image/…` URI (a remote logo is never fetched), and the legal name,
address, telephone and email from organisation settings. `letter_html` is the live preview;
`sample_context` the preview's sample employee.

## Generating (`numo9.hrdocs.generate`)

`generate_letter(worker, template, inputs=, email=, user=, language=)`:

1. `variant_for` picks the template's written variant in the employee's language (or the one
   asked for), else the English text with `fallback`;
2. only registry input keys are accepted; emailing needs the worker's email address;
3. `missing_fields` must be empty (`LetterMissingFields`, `hrdocs.letter.missing_fields`);
4. PDF → `files.services.store_received` (checked and virus-scanned) →
   `files.attachments.attach(document, "people.Worker", worker.public_id)`;
5. `GeneratedLetter` row;
6. optional `notifications.mail.queue_email` (template `email/hr_letter`, sent on commit, the PDF
   attached from object storage).

`check_letter` runs steps 1–3 without making anything.

## Policies and acknowledgements (`numo9.hrdocs.policies`, `numo9.hrdocs.acknowledgements`)

- `Policy` (title unique per organisation, description, audience: all employees or some
  departments) and `PolicyVersion` (number, text and/or an A-06 document, what changed, status
  draft → published → retired; one draft and one published version per policy; a published
  version never changes — `hrdocs.policy.version_locked`).
- `publish(version, user)`: retires the previous version and supersedes its unanswered
  requests, then creates a pending `Acknowledgement` (M-04-T08) for every employee the policy
  applies to that day — active or on leave, employees only, by primary-assignment department for a
  department policy — and notifies their users after commit (A-07 event
  `hrdocs.policy_published`, category Documents; texts render in the reader's language). A new
  version therefore resets the percentage; earlier acknowledgements stay as history.
- `Acknowledgement` is generic (`document_type` + `document_id` of the version), stores who, when,
  IP and device, self-service or recorded by HR, and never changes once given.
- `summary(policy)`: acknowledged ÷ audience of the current version, whole percent rounded half
  up, 100 % only when everyone acknowledged.

## API — `/api/v1/o/<org>/hr-documents/`

| Route | Methods | Permission | Feature key |
|---|---|---|---|
| `templates` | GET, POST | `hr.documents.view` / `.edit` | `payroll.hr_documents.read` / `.write` |
| `templates/<id>` | GET, PATCH, DELETE (archive) | `hr.documents.view` / `.edit` | read / write |
| `templates/<id>/restore` | POST | `hr.documents.edit` | write |
| `templates/preview` | POST | `hr.documents.view` | read |
| `fields` | GET | `hr.documents.view` | read |
| `letters` | GET, POST (generate) | `hr.documents.view` / `.generate` | read / write |
| `letters/check` | POST | `hr.documents.generate` | write |
| `letters/<id>` | GET | `hr.documents.view` | read |
| `policies` | GET, POST | `hr.documents.view` / `.edit` | read / write |
| `policies/<id>` | GET, PATCH | `hr.documents.view` / `.edit` | read / write |
| `policies/<id>/versions`, `policies/<id>/remind` | POST | `hr.documents.edit` | write |
| `policy-versions/<id>` | PATCH | `hr.documents.edit` | write |
| `policy-versions/<id>/publish` | POST | `hr.documents.edit` | write |

All routes are covered by the tenant sweep (`tests/test_hrdocs_api.py`). Feature keys are seeded
by catalogue migration 0020 (the plan's "hr.documents" as area `hr_documents` of Payroll).

## Frontend

`/o/:org/people/hr-documents` — `frontend/src/hrdocs/TemplateEditor.tsx`: template list, editor,
merge picker (inserts at the cursor), live preview in a sandboxed frame (`sandbox=""`, `srcdoc`),
tag problems blocking Save, French slot note.

`/o/:org/people/policies` — `frontend/src/hrdocs/PolicyLibrary.tsx` (M-05-T09): policy table with
acknowledged count, percent and bar (✓ at 100 %), Remind, draft editor, publish confirmation with
the reset warning, new-policy dialog (all employees or departments), version history and the
not-acknowledged list.

## Integration points

- **Documents tab** of the employee profile (M-01): list the `people.Worker` attachments with the
  files `AttachmentsPanel` — generated letters appear there.
- **Generate dialog** on the profile (wireframe m05-481): `letters/check` then `letters`.
- **Compensation provider** from payroll (above).
- **Self-service** (M-06): employees read a published policy and call
  `numo9.hrdocs.acknowledgements.acknowledge(worker, version, user)` (IP and device from the
  request); the notification link (`policies.link`) moves to the self-service page.
