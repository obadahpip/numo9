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
