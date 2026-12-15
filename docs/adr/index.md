# Architecture decision records

An ADR records one significant decision: the context, the options considered, the choice and its
consequences. ADRs follow [MADR](https://adr.github.io/madr/) and live in `docs/adr/`.

## When to write one

- Choosing or replacing a technology, provider or hosting region.
- A decision that is expensive to reverse (data model, tenancy, money type, posting engine).
- A decision the client must sign off (for example ADR-001 hosting and data residency).

## How

1. Copy [the template](template.md) to `docs/adr/NNNN-short-title.md` (next free number, kebab-case).
2. Fill it in; status starts as `proposed`.
3. Add it to the `nav` in `mkdocs.yml` and to the list below.
4. Open a PR (`docs/<ID>-adr-short-title`). When it is merged, status becomes `accepted`.
5. Never edit an accepted ADR's decision; supersede it with a new ADR and link both ways.

## Plan numbering and the go-live ADR set { #plan-numbering }

The phase plans number ADRs per phase ("ADR-002", "ADR-004"…); the repository numbers them once,
sequentially, so each plan ADR has a repository number. The go-live documentation set (Phase 5,
T-04, "ADR-001…004") is:

| Plan ADR | Topic | Repository ADR | Status at go-live |
|---|---|---|---|
| ADR-001 | Hosting and data residency (final) | [ADR-0002](0002-hetzner-helsinki-hosting.md) (supersedes [ADR-0001](0001-hosting-and-data-residency.md)) | accepted |
| ADR-002 | Invoice revisions: reversal + re-post, numbering, filed-period rules | [ADR-0006](0006-invoice-revisions.md) | accepted |
| ADR-003 | Tax-payment route/provider: chosen provider, assisted fallback, idempotency | [ADR-0017](0017-tax-payment-route.md) | interface, fallbacks and idempotency settled; **production provider pending the Client's choice** |
| ADR-004 | Two-book model: book dimension, tax-adjustment journals, reconciliation | [ADR-0008](0008-two-book-model.md) | accepted |

## Decisions

| ADR | Title | Status |
|---|---|---|
| [ADR-0001](0001-hosting-and-data-residency.md) | Host Numo9 on AWS Canada (Central) with Canada (West) for backups (S-02-T01) | superseded by ADR-0002 |
| [ADR-0002](0002-hetzner-helsinki-hosting.md) | Host Numo9 on Hetzner Cloud in Helsinki (supersedes ADR-0001) | accepted (2026-11-08) |
| [ADR-0003](0003-posting-engine-and-book-dimension.md) | Journal posting engine with a book dimension: append-only lines, gap-free numbers, hash-partitioned by organisation (C-02-T01, plan "ADR-006") | accepted (2026-11-14, on merge) |
| [ADR-0004](0004-entitlement-resolution-and-caching.md) | Entitlement resolution and caching: one engine, versioned cache keys, read retention, read-only guard after access checks (U-03-T01, plan "ADR-005") | accepted (2026-11-15, on merge) |
| [ADR-0005](0005-partitioning-strategy.md) | Partitioning strategy: audit events by month (pg_partman when installed, native otherwise), journal lines by organisation hash; partitions 3 months ahead with an alarm (S-06-T02) | accepted (2026-11-18, on merge) |
| [ADR-0006](0006-invoice-revisions.md) | Posted invoices are edited as revisions (101 → 101-1) by reversal and re-post; filed periods take the difference as a late adjustment (D-03b-T01, plan "ADR-002") | accepted (2026-11-25, on merge) |
| [ADR-0007](0007-bank-accounts-never-depend-on-a-feed.md) | A bank account never depends on a feed, an import or a reconciliation: feed-optional accounts, the ledger balance everywhere (F-01-T17, gap-27) | accepted (2026-11-28, on merge) |
| [ADR-0008](0008-two-book-model.md) | Two books from one ledger: who posts the tax book, a Schedule 1 category per difference, retained earnings and opening balances per book, immutable books, the reconciliation gate (K-07-T01, plan "ADR-004") | accepted (2026-11-30, on merge) |
| [ADR-0009](0009-unit-conversion-precision-and-rounding.md) | Unit conversions are exact ratios; base quantities round half up to the item's precision with the residual kept (H-02-T16) | proposed (accepted on merge) |
| [ADR-0010](0010-loan-engine.md) | Loan engine: nominal rate with separate compounding and payment frequencies, effective periodic rate, Decimal half-up per line with a final residual, rate changes per loan setting, versioned schedules with immutable posted lines, the loan posting model (FN-01-T01, plan "ADR-007") | proposed (accepted on merge) |
| [ADR-0011](0011-inventory-costing-model.md) | Inventory costing: moving average (default) and FIFO per organisation or per location, effective only from a fiscal-year start; append-only revaluation movements for corrections and landed cost; deterministic replay of back-dated changes; corrections in locked periods post on the first open date (H-05-T01, plan "ADR-005") | proposed (accepted on merge) |
| [ADR-0012](0012-document-extraction-provider.md) | Document extraction: a provider interface, an on-server default engine (pdfplumber text layer, Tesseract en/fr OCR with deskew and rotation) and data-residency rules for optional paid readers behind a per-organisation flag and a region allow-list (E-05-T02) | proposed (accepted on merge) |
| [ADR-0013](0013-sheets-grid-and-formula-engine.md) | Sheets: an own virtualised DOM grid on TanStack Virtual and an own formula engine written twice (TypeScript, Python) from one spec and one shared test-vector file; HyperFormula rejected for its GPLv3 / commercial licence (L-01-T01, plan "ADR-005") | proposed (accepted on merge) |
| [ADR-0014](0014-formula-registry.md) | Formula Registry: formulas as versioned, approved data; a whitelisted Decimal expression language on Python's `ast` with limits and a timeout; resolution organisation → practice → platform; approver ≠ author; unit-labelled inputs (H-11-T01, plan "ADR-006") | proposed (accepted on merge) |
| [ADR-0015](0015-payroll-constants-as-versioned-data.md) | Payroll constants as versioned data: CRA editions uploaded from one template, validated, diffed, activated with effective dates (exactly one in force per day), immutable once active; the resolver picks the edition by pay date (N-12-T17, plan "ADR-005") | proposed (accepted on merge) |
| [ADR-0016](0016-statutory-calculation-architecture.md) | Statutory payroll calculations: pure functions over input / output DTOs, an assembly step that does all reading, a JSON calculation trace, ROUND_HALF_UP at each contribution and at the per-pay tax, YTD per worker, employer and tax year (N-04-T01, plan "ADR-006") | proposed (accepted on merge) |
| [ADR-0017](0017-tax-payment-route.md) | Tax-payment route: a `TaxPaymentProvider` interface (quote / initiate / status / cancel, int cents, normalised statuses) with a sandbox stub, a bank bill-payment file fallback (CPA 005 via the shared EFT service) and a feature-flagged production adapter; the assisted route always available; the provider chosen by the Client (P-06-T01, plan "ADR-003") | proposed — decision pending the Client's choice |
| [ADR-0018](0018-engagement-esignature-evidence.md) | Engagement letters: in-house click-to-sign with the evidence (signer, time, IP, browser, SHA-256 of the PDF, consent) on the letter and a certificate PDF, signed letters immutable, behind an `ESignatureProvider` interface (O-02-T05/T19) | proposed (accepted on merge) |
| [ADR-0019](0019-public-api-versioning-and-webhooks.md) | Public API v1: URL-major versioning with Deprecation/Sunset, organisation from the credential (API keys + OAuth 2.0), scopes = products (402/403), RFC 9457 problem+json, keyset pagination, Idempotency-Key, ETag/If-Match, signed at-least-once webhooks from the transactional outbox (W-01-T01, plan "ADR-006") | proposed (accepted on merge) |
| [ADR-0020](0020-stripe-connect-topology.md) | Organisations and practices accept their customers' payments through Stripe Connect Express accounts with direct charges (Standard by OAuth as the alternative), behind one gateway interface; application fee 0 by default (P-01-T01, plan "ADR-005") | proposed (accepted on merge) |
| [ADR-0021](0021-i18n-architecture.md) | i18n architecture: en-CA / fr-CA (+ en-XA pseudo-locale), ICU JSON / gettext .po / XLIFF 2.0, UI precedence user → cookie → organisation → Accept-Language → en-CA, document precedence contact → Quebec rule → organisation → en-CA, no locale in app URLs, logged English fallback, logical CSS for RTL, Weblate as TMS (X-01-T01, plan "ADR-005") | proposed (accepted on merge) |
| [ADR-0022](0022-companion-apps.md) | Companion apps: a registry of Numo9-owned apps only (publisher fixed to Numo9), installed per organisation as a client-credentials OAuth client bound to the installation with the consented version's scopes, the app as a U-01 product (included, founding when marked, or add-on), uninstall revokes tokens, webhooks and add-on in one transaction and keeps the data (W-02-T01, plan "ADR-006") | proposed (accepted on merge) |
| [ADR-0023](0023-one-role-aware-mobile-app.md) | One role-aware Numo9 app per store (`ca.numo9.app`, `.dev` / `.preview` variants): Owner/Admin/Sales/Purchasing get the owner tabs, Employee the employee tabs, both a role switcher (Y-01-T01, Phase 7 plan "ADR-005") | accepted (2026-12-16, project lead) |
| [ADR-0024](0024-mobile-online-only-policy.md) | The app needs a connection: a full-screen offline state with the waiting count and Retry; the encrypted query cache is a speed cache; a persistent, idempotent send queue for captures, uploads, drafts and timesheet entries; ledger actions online-only (Y-01-T01, Phase 7 plan "ADR-006") | accepted (2026-12-16, project lead) |
| [ADR-0025](0025-mobile-ota-update-policy.md) | Over-the-air updates: EAS Update, runtime version = app version (one update stream per store release), staged 10 % → 100 %, rollback by republishing the previous update, JavaScript and assets only (Y-01-T01, Phase 7 plan "ADR-007") | accepted (2026-12-16, delegated by the project lead) |
