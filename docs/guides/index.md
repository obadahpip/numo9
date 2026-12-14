# Guides

Task-based guides for the people who run and use Numo9. Each guide answers "How do I…?" in the
order the work is done, links to the detailed pages of the [user guide](../user-guide/invoices.md)
and is also published as a PDF (see [PDF set](#pdf-set)).

| Guide | For | What it covers |
|---|---|---|
| [Platform-owner guide](platform-owner.md) | Numo9 staff who run the platform | Packages and prices, companion apps, the founding offer, demos, trials and dunning, support sign-in, feature flags, operations screens, the UAT sheet |
| [Organisation admin guide](organisation-admin.md) | The person who administers one organisation | Settings, registrations, lock dates, users, roles and limits, the sending domain, the subscription, Numo9 apps |
| [Accountant guide — part 1](accountant-part-1.md) | Accountants and bookkeepers | The practice workspace, moving from another system, chart of accounts and journals, sales, purchases, banking |
| [Building a Numo9 companion app](companion-apps.md) | The Numo9 product team (internal) | Manifest, registration and approval, scopes and tokens, webhooks, uninstall and billing, testing |
| [Accountant guide — part 2](accountant-part-2.md) | Accountants and payroll specialists | Tax engine, returns, filing cycles and payments; two books, CCA and corporate tax; inventory and finance; payroll and HR; Sheets; reports, exceptions and period close |

The guides are added to this section as they are written (T-04-T08 … T-04-T11). Operations
procedures are in the [Runbook](../runbook/index.md); the public API is documented in
[Public API](../api/index.md); every table is described in the
[data dictionary](../reference/data-dictionary.md); the reasons behind the design are in the
[architecture decisions](../adr/index.md).

## Writing rules

- Canadian English (en-CA spelling: *organisation*, *cheque*, *licence* as a noun) and Numo9's own
  wording — never text or screenshots from another product.
- One task per heading, written as the reader's question ("How do I set a lock date?").
- Irreversible actions get a `!!! warning` callout that says what cannot be undone.
- Screenshots come from the training organisation only (T-03-T02), never from real client data.
- No secrets, hostnames of production servers or personal data in examples.

## PDF set { #pdf-set }

Every release tag builds this site and a PDF of each guide (`tools/docs/build_pdf.py`, books
listed in `docs/pdf/books.yml`). The PDFs are attached to the GitHub release of the tag and kept
as workflow artefacts (`.github/workflows/docs-release.yml`). To build them locally:

```bash
pip install -r docs/requirements.txt
mkdocs build --strict
python tools/docs/build_pdf.py           # writes site/pdf/numo9-<book>.pdf and SHA256SUMS
```

The set handed over in the acceptance package (T-05-T24) is the one attached to the release tag:

| PDF | Contents |
|---|---|
| `numo9-platform-owner-guide.pdf` | Platform-owner guide |
| `numo9-organisation-admin-guide.pdf` | Organisation admin guide |
| `numo9-accountant-guide-1.pdf`, `numo9-accountant-guide-2.pdf` | Accountant guide, parts 1 and 2 |
| `numo9-user-guide.pdf` | Every user-guide page |
| `numo9-runbook.pdf` | Runbook, including cut-over and rollback |
| `numo9-api.pdf` | Public API reference, engineering guide, webhooks |
| `numo9-architecture-decisions.pdf` | ADR-0001 … ADR-0020 |
| `numo9-data-dictionary.pdf` | Data dictionary notes |
| `SHA256SUMS` | Checksums of the set (`sha256sum -c SHA256SUMS`) |
