# UAT scripts — Components Q, R and W · Website, multi-currency, public API

The public Numo9 website on staging (design and content, lead capture, CMS, SEO), currencies
and foreign documents with FX, and the versioned public API with webhooks. The Plan's Q-02 …
Q-04 and R cards say "as v1.0": their rows quote the Phase 4 / Phase 2 plan cards. W-02 and W-03
are Phase 8 (companion apps) and are not part of this run. User guides:
`docs/user-guide/website-editor-guide.md`, `website-content-guide.md`,
`currencies-and-exchange-rates.md`; `docs/api/index.md`, `docs/api/webhooks.md`. Data set and
conventions: [UAT test scripts](index.md).

## Q-01 · Site design and content

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| Q-01-AC1 | Lighthouse ≥ 90 | 1. Open the CI run of the Lighthouse job (`frontend/lighthouserc.json`: home and pricing, 3 runs).<br>2. On staging run Lighthouse (Chrome DevTools, mobile) on `/en`, `/en/pricing`, `/fr` and a product page. | Automated: `frontend/e2e/web/performance.spec.ts` | Performance, accessibility, best practices and SEO each ≥ 90 in CI and on staging. Attach the reports. | — |
| Q-01-AC2 | WCAG 2.1 AA | 1. Open the CI run of `frontend/e2e/web/a11y.spec.ts` (axe on every page).<br>2. On staging navigate the home, pricing and start-trial pages with the keyboard only and a screen reader. | Automated: `frontend/e2e/web/a11y.spec.ts` | No axe violations; every control reachable and named; focus visible; contrast and text alternatives meet WCAG 2.1 AA. | — |
| Q-01-AC3 | trial sign-up to first screen under 2 minutes | 1. On staging, from `/en` choose **Start free trial** (`/en/start/trial`), sign up as a new organisation and verify the email; time it until the organisation's first screen. | New mailbox.<br>Automated: `frontend/e2e/auth-signup.spec.ts` | The first screen of the new organisation (trial banner, set-up prompts) appears within 2 minutes of landing on the site. | — |

## Q-02 · Lead capture and demo requests

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| Q-02-AC1 | Contact, guided-demo, accountant-enquiry and newsletter forms store a lead with UTM / referral, spam protection, routing to the platform owner, EN/FR auto-reply, CASL consent explicit and timestamped (phase plan Q-02) | 1. Open `/en/contact?utm_source=uat`, send a message; book a guided demo from `/en/demo`; subscribe to the newsletter with and without ticking consent.<br>2. As Platform owner open the leads list in the console. | Steps follow the plan: Q-02 was not on `main` when the scripts were written. | Each form gives a clear success state; leads are listed with type, UTM and referral (visible to platform roles only); the newsletter subscription is stored only with explicit, timestamped consent; the auto-reply arrives in the visitor's language. | — |

## Q-03 · CMS

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| Q-03-AC1 | pages with typed blocks in en-CA / fr-CA, draft / scheduled / published with append-only revisions and rollback, preview, media library; only platform owner / content editor; a published change is live within 60 s without a deploy (phase plan Q-03) | 1. As the Content editor, edit the Pricing FAQ in the CMS admin, preview, publish; time until `/en/pricing` shows it.<br>2. Schedule a change for the next minute; upload an image without alt text, then with it.<br>3. Roll back to the previous revision; as Platform support try to open the CMS. | Automated: `backend/tests/test_cms_acceptance.py` | The page updates within 60 seconds (revalidation), the scheduled change goes live on its minute, the image needs English alt text, rollback creates a new revision restoring the content; platform support gets 403. | — |

## Q-04 · SEO, analytics, domain, mail DNS

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| Q-04-AC1 | subdomains with TLS / HSTS; SPF / DKIM / DMARC for the platform sending domain; sitemap.xml, robots.txt (noindex on staging), canonical URLs, hreflang en-CA / fr-CA, JSON-LD; cookie-less analytics with funnel goals (phase plan Q-04) | 1. Open `https://staging…/robots.txt`, `/sitemap.xml`; view the source of `/en/pricing` (canonical, hreflang, JSON-LD).<br>2. Check the TLS and HSTS headers of www, app, api and pay; check the platform domain's SPF / DKIM / DMARC records. | Steps follow the plan: Q-04 was not on `main` when the scripts were written. | Staging is noindex; the sitemap lists both locales; each page has its canonical and hreflang pair and valid JSON-LD; every subdomain serves TLS with HSTS; the mail records verify. | — |

## R-01 · Currencies and rates

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| R-01-AC1 | base currency CAD locked after the first posting; nightly Bank of Canada rate fetch; manual override per date with audit; the rate used is the rate on the document date, else the last prior business day, labelled (phase plan R-01) | 1. At `/o/<org>/settings/currencies` turn on USD and EUR; try to change the base currency of Maple & Pine.<br>2. Override the USD rate for today with a reason; open the rate history.<br>3. Create a USD invoice dated last Sunday. | Automated: `backend/tests/test_currencies_resolver.py` | The base currency is locked (postings exist); the override wins for its date and is audited with the reason; Sunday's invoice uses Friday's rate, labelled as the prior business day's; a contact in USD defaults its documents to USD. | gap-11, gap-20 |

## R-02 · Foreign documents and FX

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| R-02-AC1 | every line in document currency and CAD; payment at another rate posts the realised gain / loss; month-end revaluation previewed, posted and auto-reversed; "always show currency code" option (phase plan R-02) | 1. Invoice Lakeview Builders LLC (USD) 1,000.00 at 1.3600; receive 1,000.00 USD at 1.3800 into a USD bank account.<br>2. At `/o/<org>/settings/currencies/revaluation` preview and post the month-end revaluation of an open USD invoice; open next month's first day.<br>3. Download a USD invoice PDF with "always show currency code" on. | Automated: `backend/tests/test_fx_realised.py` | AR in CAD 1,360.00 at the document rate; the payment posts a realised gain of 20.00 to 4520 Foreign exchange gain or loss; the revaluation journal (adjusting) reverses on day 1; the PDF shows "USD" on every amount. | gap-11 |

## W-01 · Versioned public API and webhooks

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| W-01-AC1 | contract tests from the spec | 1. Open the CI run of `tests/test_public_api_contract_seeded.py` (OpenAPI contract tests on a seeded organisation).<br>2. On staging create an API key at `/o/<org>/settings/developers`, call `GET /api/public/v1/invoices` and compare with `/developers/reference`. | Automated: `backend/tests/test_public_api_contract_seeded.py` | Every operation's responses match the OpenAPI document in CI; the staging call returns what the reference documents (problem+json errors included); scopes follow the package's feature keys. | gap-48, gap-50 |
| W-01-AC2 | a webhook replay is idempotent | 1. At `/o/<org>/settings/developers` add a webhook endpoint (a request-bin test URL) for `invoice.posted` and `invoice.revised`.<br>2. Approve and revise an invoice; then **replay** a delivered event. | Automated: `backend/tests/test_public_api_webhook_replay.py` | Deliveries are signed; the replay carries the same event id (and idempotency key) as the original, so a consumer deduplicates it; delivery history shows both attempts. | gap-48, gap-50 |
