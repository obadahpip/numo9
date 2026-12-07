# Lead capture (Q-02)

Enquiries from the public Numo9 website — **Contact**, **Book a guided demo**, **Accountant
partnership** and **Newsletter** — are stored as `Lead` rows with where the visitor came from,
routed to the platform's inboxes, acknowledged in the visitor's language and listed in the
platform console. Designs: [wireframes Q-02](../design/wireframes.md#q-02-lead-capture-demo-requests-q-02-t01).
Columns: [data dictionary](../reference/data-dictionary.md#leads).

## Model

`numo9.leads.models.Lead` is **platform data**: enquiries sent to Numo9 itself, no organisation's
data, on the tenancy allow-list (`PLATFORM_MODELS`), no RLS. Only Platform owner roles read it.

- **Personal data is minimal** — only the fields the form shows; blank otherwise.
- **Consent (CASL)** — `consent_marketing` (optional product-news box on the contact, demo and
  partner forms) and `consent_newsletter` (required for a newsletter sign-up) store the box
  states; any ticked box also stores `consent_at` and `consent_text_version`, the version of the
  wording in `numo9/leads/consent.py` (versions are added, never edited, so the exact text a
  visitor saw can always be shown again). Database checks enforce both rules.
- **Source** — first-touch `utm_*`, `referral_code`, `referrer`, `landing_path`.
- **Workflow** — `status` (new → contacted → qualified → won / lost, or spam) and `assigned_to`.
- **Once-only side effects** — `notified_at` and `auto_reply_sent_at`.
- **Retention** — `anonymised_at` once the personal data is removed.

## Public endpoint and spam protection (Q-02-T03)

`POST /api/public/v1/leads/` (`numo9/leads/public.py`) — anyone, no session, no CSRF (no
authentication classes), `PUBLIC` permission, `core` feature. One JSON body for all four forms:
`type` (`contact` / `demo` / `partner` / `newsletter`), the visitor's fields, consent, the
first-touch source, the honeypot `website` and the CAPTCHA token `captcha`.

| Type | Required (besides `email`) |
|---|---|
| `contact` | `name`, `message` |
| `demo` | `name`, `company`, `province` (+ optional `phone`, `preferred_time`, `preferred_date` ≥ today) |
| `partner` | `name`, `company` (the firm), `province` (+ optional `client_count`) |
| `newsletter` | `consent_newsletter: true` |

Answers: **202** `{"status": "received"}`; **400** field errors with codes (`leads.required`,
`leads.newsletter_consent_required`, `leads.bad_phone`, `leads.date_in_past`, `leads.bad_path`,
`leads.consent_version_unknown`) or `leads.captcha_failed`; **429** `leads.rate_limited` with
`Retry-After`. Query strings are dropped from `referrer` and `landing_path` (they can carry
addresses or tokens).

Spam protection (`numo9/leads/spam.py`), cheapest first:

1. **Rate limit** — `NUMO9_LEADS_RATE_PER_MINUTE` (10) submissions per client address per
   minute, fixed window in the shared cache; every POST counts. The address (from the trusted
   proxy chain) is hashed into the cache key and never stored on the lead.
2. **Honeypot** — the hidden `website` field; a filled one gets the same 202 and nothing is
   stored, audited, notified or answered.
3. **CAPTCHA** — `NUMO9_CAPTCHA_VERIFIER` = `numo9.security.captcha.turnstile` or
   `numo9.security.captcha.hcaptcha`, secret in `NUMO9_CAPTCHA_SECRET`; the website gets the
   public site key (`NUMO9_CAPTCHA_SITE_KEY`). When configured, every lead needs a token the
   provider accepts; a provider outage counts as "not verified". The same verifier serves the
   login CAPTCHA hook (S-03-T07).

A stored lead writes the platform audit event `leads.lead.received` (type, province, source and
consent flags — no personal data) and, after commit, runs the `ON_SUBMITTED` hooks.

## Routing and the team notification (Q-02-T04)

`LeadRoutingRule` (Django admin → Leads → Lead routing rules; `platform.leads.manage` only, every
save / deletion audited as `leads.routing_rule.saved` / `.deleted`) maps a lead **type** and/or a
**province** (blank = any) to a list of **recipients**. `routing.recipients_for(lead)`:

1. active rules that match the lead;
2. the most specific of them win — type + province, then type, then province, then the
   catch-all — their recipients merged without duplicates;
3. no rule → `NUMO9_LEADS_NOTIFY_EMAILS` (the Platform owner inbox, comma-separated);
4. none configured → every active platform user holding `platform.leads.manage`.

| Example rule | Type | Province | Recipients |
|---|---|---|---|
| Everything | — | — | owner inbox |
| Quebec | — | QC | Quebec desk |
| Partners | partner | — | partnerships |
| Partners QC | partner | QC | Quebec partnerships |

A partner lead from Quebec goes to "Partners QC" only; a demo lead from Quebec to "Quebec"; a demo
lead from Ontario to "Everything".

`notify.notify_team(lead)` is the first `ON_SUBMITTED` hook: under a row lock, a lead not yet
notified gets **one email per recipient** through the A-07 pipeline (`queue_email` → Celery
`high` queue → provider, Mailpit in development — delivered within seconds of the commit), kind
`leads.lead.notification`, template `email/lead_notification/` (in English), `Reply-To` the
visitor. It shows the enquiry, the source and a link to the lead in **Console → Leads**
(`/console/leads?lead=<id>`, Q-02-T08) — the lead's console entry. `notified_at` is stamped in the
same transaction (never twice); audit `leads.lead.notified` with the recipient count. Visitor text
is escaped in the HTML part.

## Auto-reply (Q-02-T05)

`autoreply.send_auto_reply(lead)` is the second `ON_SUBMITTED` hook: one email to the address the
visitor typed, **once** (row lock; `auto_reply_sent_at` stamped in the same transaction; an
anonymised lead or a honeypot hit never gets one), kind `leads.lead.auto_reply`, `Reply-To`
`NUMO9_LEADS_REPLY_TO` when set. Template `email/lead_auto_reply/` with **EN / FR variants**
(`subject|body|body.html` × `en-ca|fr-ca`), chosen by `lead.locale` (the language of the page the
form was on); wording per type:

| Type | Subject (EN) | Body |
|---|---|---|
| contact | We received your message — Numo9 | Reply within one business day |
| demo | We received your demo request — Numo9 | A specialist sets a time (preferred time repeated, Eastern) + "Open the instant demo" |
| partner | We received your partnership enquiry — Numo9 | Partnerships team within two business days + accountants page |
| newsletter | You're subscribed to the Numo9 newsletter | About one email a month; how to unsubscribe |

Addresses on the A-07 suppression list (recent bounce or complaint) are logged, not sent.

## First-touch source (Q-02-T06)

The website remembers where a visit came from **without cookies**: `<FirstTouch>` (in the website
layout) calls `rememberFirstTouch()` (`frontend/src/auth/attribution.ts`) on every page; the first
page of a tab stores, in that tab's `sessionStorage` (key `numo9.firstTouch`), its `utm_*`,
referral (`ref` / `referral_source`), promo code, the **external** referrer without query string
and the landing path. Nothing is stored in a cookie or `localStorage`, nothing is sent until a form
is submitted, and it disappears with the tab.

- **Lead forms** send it as hidden fields (`leadSource()`: `utm_*`, `referral_code`, `referrer`,
  `landing_path`) → `Lead`.
- **Sign-up funnels** (accountant and organisation, and the app's `/signup`) send it with the
  sign-up (`currentAttribution()`: the stored first touch, completed by the current page) → U-08
  `AcquisitionAttribution` (new column `landing_path`, founding migration
  `0005_attribution_landing_path`; `referral_code` accepted as `referral_source`; query strings
  dropped server-side too).

First touch wins: a later page with other UTM parameters in the same tab does not replace it.

## Website forms (Q-02-T07)

`frontend/src/web/leads/LeadForm.tsx` — one component, four forms (`FORMS` holds what each shows
and requires — the server's rules):

| Form | Page | Fields (required **bold**) |
|---|---|---|
| Contact | `/contact` | **name**, **email**, company, province, **message**, product-news consent |
| Book a guided demo | `/demo` | **name**, **work email**, phone, **business name**, **province**, preferred time (morning / afternoon / any, Eastern), preferred date (≥ today), message, product-news consent |
| Accountant partnership | `/accountants` | **name**, **email**, **firm name**, **province**, number of clients, message, product-news consent |
| Newsletter | `/resources` | **email**, **newsletter consent** (unticked, required) |

Behaviour (wireframes Q-02.1 / Q-02.2): labels above fields; inline errors on blur and on submit
(border + text, `aria-invalid`, `aria-describedby`) and the funnels' error summary (`role="alert"`,
focused, links to fields); one request, button disabled while sending; success replaces the form
(heading focused, `role="status"`); 429, CAPTCHA refusal and network / server failures keep what
was typed. Hidden: the honeypot `website` (off-screen, `aria-hidden`, `tabindex=-1`) and the
first-touch source (`leadSource()`, T06). Consent wording comes from message keys that must equal
the backend's current version (`tests/test_leads_consent_wording.py`); the forms send
`consent_text_version` (`CONSENT_VERSION` in `web/leads/api.ts`).

CAPTCHA: with `NUMO9_CAPTCHA_PROVIDER` (`turnstile` / `hcaptcha`) and `NUMO9_CAPTCHA_SITE_KEY` set
on the website, the widget loads (explicit render, visitor's language) and its token is sent; the
Content Security Policy then allows the provider's origins (`CAPTCHA_SOURCES` in
`security/csp.ts`), and only then. Without them nothing loads.

Analytics: a `lead_submitted` event with the form type only (cookie-less, Q-01-T26).

## Console → Leads (Q-02-T08)

`/console/leads` (nav "Leads", only with `platform.leads.manage`) over the API in
`numo9/leads/console.py`:

| Method | Path | What |
|---|---|---|
| GET | `/api/v1/platform/leads` | Newest first; filters `type`, `status`, `province` (`none`), `assigned` (user id, `me`, `none`), `q` (name / email / company, accents and case ignored), `received_from` / `received_to`; `page` / `page_size` (1–200, default 50) |
| GET | `/api/v1/platform/leads/export` | Same filters → CSV of **every** matching row in the list's order (export equals list); formula-like cells prefixed with `'`; audited `leads.lead.exported` (row count, filters) |
| PATCH | `/api/v1/platform/leads/<id>` | `status` and / or `assigned_to` (a user holding `platform.leads.manage`, or null); audited `leads.lead.updated` with before / after |
| GET | `/api/v1/platform/leads/assignees` | People a lead can be assigned to |

A bad filter answers 400 `platform.bad_filter` naming it. The screen keeps the filters in the
export link, saves a row's status or assignee at once (announced politely), pages through the
list, and highlights `?lead=<id>` (the link in the team notification). Anonymised leads show
"Personal data removed".

## Retention (Q-02-T09)

Daily platform job `numo9.leads.retention` (A-08, beat 03:41; `numo9/leads/retention.py`):

- leads received more than `NUMO9_LEADS_RETENTION_MONTHS` (default **24**; `0` = off) months ago
  are **anonymised**: name, email, phone, company, message, number of clients, preferred date and
  referring page cleared, `anonymised_at` stamped. Kept (not personal): type, province, status,
  UTM / referral source, landing path, consent box states with time and wording version, dates —
  source and funnel counts survive. Their A-07 email-log rows (team notification, auto-reply)
  are redacted (address, subject, bodies);
- leads marked **spam** more than `NUMO9_LEADS_SPAM_RETENTION_DAYS` (default 30) days ago are
  **deleted**.

Idempotent; audit `leads.retention.applied` with the counts and cut-off. The console shows an
anonymised lead as "Personal data removed".

## Tests (Q-02-T10)

| Suite | Covers |
|---|---|
| `backend/tests/test_leads_models.py` | Model, platform allow-list, CASL checks |
| `backend/tests/test_leads_public_api.py` | Endpoint, validation by type, honeypot, CAPTCHA, 10 / minute |
| `backend/tests/test_leads_routing.py` | Routing rules, team email once, admin |
| `backend/tests/test_leads_autoreply.py` | Auto-reply once, EN / FR, every type |
| `backend/tests/test_leads_console.py` | Console list, filters, export equals list, status / assignee |
| `backend/tests/test_leads_retention.py` | Anonymisation, spam deletion, beat job |
| `backend/tests/test_leads_consent_wording.py` | Website consent wording = backend version |
| `backend/tests/test_leads_acceptance.py` | **Deliverable acceptance: leads stored and notified** |
| `backend/tests/test_founding_attribution.py` | Sign-up carries the first-touch source (T06) |
| `frontend/src/web/leads/LeadForm.test.tsx` | The four forms, errors, states, axe |
| `frontend/src/auth/attribution.test.ts` | First touch in sessionStorage |
| `frontend/src/console/leads/LeadsScreen.test.tsx` | Console screen |
| `frontend/e2e/web/leads.spec.ts` | Playwright: forms with axe, source end to end |

User guide for Platform owners: [Website leads](../user-guide/leads.md).
