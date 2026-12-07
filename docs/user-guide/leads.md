# Website leads (Platform owners)

Visitors of the Numo9 website reach us through four forms. Each one becomes a **lead** in the
platform console. This guide is for Platform owners — nobody else sees leads (platform support and
content editors don't). How it works inside: [Lead capture](../architecture/leads.md).

## Where the forms are

| Form | Page | What the visitor gives |
|---|---|---|
| Contact | Contact | Name, email, company, province, message |
| Book a guided demo | Demo | Name, work email, phone, business, province, preferred time and date |
| Accountant partnership | For Accountants | Name, email, firm, province, number of clients, message |
| Newsletter | Resources | Email and the newsletter consent box |

Every form also sends, invisibly, where the visitor came from on their first page (campaign
`utm_*` parameters, referral code, the site that referred them, the page they landed on) — without
cookies.

## When a lead arrives

1. It is stored once. Bots are filtered out (a hidden trap field, the CAPTCHA when configured, and
   at most 10 submissions a minute from one connection).
2. The people the **routing rules** name get an email within a minute, with the enquiry and an
   **Open in the console** button. Reply to that email to answer the visitor directly.
3. The visitor gets one automatic confirmation in their language (English or French).

## Routing rules

Django admin → **Leads → Lead routing rules**. A rule says "leads of this type and / or from this
province go to these addresses". The most specific rule wins: type + province, then type, then
province, then a rule with neither. With no rule, emails go to `NUMO9_LEADS_NOTIFY_EMAILS`, or, if
that is empty, to every Platform owner. Changes are recorded in the audit log.

## Console → Leads

- **Filter** by type, status, province, or search a name, email or company; **Apply**.
- **Status**: New → Contacted → Qualified → Won / Lost, or Spam. **Assigned to**: a Platform
  owner, or nobody. Both save at once and are recorded in the audit log.
- **Export CSV** downloads exactly the leads of the filtered list, every page, in the same order.
  The export is recorded in the audit log; treat the file as personal information.
- A lead opened from a notification email is highlighted.

## Consent (CASL)

The newsletter box is never pre-ticked and is required to subscribe; the "product news" box on the
other forms is optional. A lead stores whether each box was ticked, when, and the **version of the
wording** the visitor saw. Only email people with the matching consent.

## How long leads are kept

After `NUMO9_LEADS_RETENTION_MONTHS` (24 by default) a lead's personal details are removed
automatically every night — it then shows as "Personal data removed" — while its type, province,
status and source stay for reports. Leads marked Spam are deleted after 30 days.
