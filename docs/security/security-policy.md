# Security policy: vulnerability disclosure and incident contact (S-03-T12)

This is the policy that `security.txt` points to. The website's **Security** legal page
(`/en/legal/security`, `/fr/juridique/securite`, CMS legal document `security`) must carry the
"Reporting a vulnerability" section below in the client-approved wording; this file is the
engineering source of it.

## security.txt

Served by the frontend at **`/.well-known/security.txt`** on every host (website and app —
Caddy proxies everything but the backend paths to the frontend), RFC 9116:

| Field | Value | Where it comes from |
|---|---|---|
| `Contact` | `mailto:security@numo9.ca` | `NUMO9_SECURITY_CONTACT` (a `mailto:` or `https:` URI; anything else falls back to the default) |
| `Expires` | one year after the first of the current month, minus one second | computed per request, so it is always less than a year ahead and never stale |
| `Policy` | `<site>/en/legal/security` | `NUMO9_SITE_URL` |
| `Canonical` | `<site>/.well-known/security.txt` | `NUMO9_SITE_URL` |
| `Preferred-Languages` | `en, fr` | — |

Code: `frontend/src/security/securityTxt.ts`, route `frontend/src/app/.well-known/security.txt/route.ts`
(Vitest `securityTxt.test.ts`). Check on any environment:

```sh
curl -si https://www.numo9.ca/.well-known/security.txt
```

No `Encryption` field: no PGP key is published. When one is, add `Encryption:` with the key's
URL and say so here.

**Operations:** the `security@numo9.ca` mailbox must exist and reach the on-call engineer and the
security owner (Gray Matter AI during warranty, then the client's named contact). It is checked at
go-live and after any mail-domain change.

## Reporting a vulnerability

Write to **security@numo9.ca** with:

- what you found and where (URL, API endpoint, app screen);
- the steps to reproduce it, and what an attacker could do with it;
- your name or handle if you'd like to be credited.

Please don't include real customer data you came across; describe it instead.

**What we do:**

| Step | Target |
|---|---|
| Acknowledge the report | 2 business days |
| First assessment (valid or not, severity) | 5 business days |
| Fix — critical / high | 7 / 30 days, with a status update at least weekly |
| Fix — medium / low | next scheduled release / best effort |
| Tell you it's fixed, and credit you if you wish | when the fix is live |

Severity follows CVSS 3.1 adjusted for Numo9's data: anything that crosses an organisation's
boundary (tenancy), exposes payroll, SIN or bank data, or moves money is treated as **critical**.

## Safe harbour

We will not take legal action against, or ask anyone to take action against, people who, in good
faith:

- test only accounts they own or demo organisations (`/en/demo`), and stop as soon as they reach
  another person's data;
- don't degrade the service (no denial of service, spam, social engineering or physical tests);
- don't keep, share or change data that isn't theirs;
- give us reasonable time to fix the issue before telling anyone else.

**Out of scope:** findings that need a rooted or jail-broken device, missing best-practice
headers without a demonstrated impact, rate limits on non-sensitive endpoints, self-XSS, clickjacking
on pages with no state-changing action, reports from automated scanners without a proof of
concept, and third-party services (Stripe, the tax-payment provider, email delivery) — report
those to the vendor.

There is no paid bug bounty.

## Incident contact

- **Customers and the public:** security@numo9.ca (security), the status page linked in the app's
  account menu (`/status`) for outages.
- **Internal:** a report that is confirmed and exploitable, or any suspected data exposure, opens
  an incident under the [incident response runbook](../runbook/incident-response.md) — SEV-1 when
  personal data may have left an organisation. A breach of security safeguards involving personal
  information is assessed for PIPEDA "real risk of significant harm": if met, the Privacy
  Commissioner and the affected people are notified as soon as feasible and a record of the
  breach is kept for 24 months (see the [employee data and privacy](employee-data-privacy.md)
  register for payroll data).
