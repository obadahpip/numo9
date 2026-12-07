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
