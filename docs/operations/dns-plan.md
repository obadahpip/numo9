# DNS plan (Q-04-T01)

The records the Numo9 domain needs, kept as code in `infra/dns/zone.toml` and checked in CI by
`tools/ci/check_dns_plan.py` (infra job). This page mirrors that file; when the two differ, the file
wins.

**Status: proposed — approval pending with the project lead and the client** (they own the
domain and its DNS provider). Working assumption: the domain is `numo9.ca`; every name below
is relative to it.

## Decisions

- **One public IP per environment.** Production and staging each sit behind one address (S-02-T02
  Terraform output). Every web host is a CNAME to the apex (production) or to `staging`, so a new
  address is one change; Caddy (Q-04-T02) routes by host name and gets one certificate per host.
- **Apex → www.** `https://numo9.ca` redirects (308) to `https://www.numo9.ca`; `www` is the
  canonical website host (sitemap, canonical tags, hreflang — Q-04-T05/T06).
- **Certificates**: only Let's Encrypt may issue (CAA), no wildcards; Caddy renews automatically.
- **Mail (Q-04-T03)**: SPF allows only the transactional provider (SP-03, not chosen yet — its
  include, DKIM and return-path hosts are placeholders); DMARC starts at **`p=quarantine`** with
  daily aggregate reports to `dmarc-reports@numo9.ca`; a null MX says the apex receives no mail until
  inbound mail (`in.<domain>`, E-05) is set up — MTA-STS and TLS-RPT come with it.
- **Search engines (Q-04-T10)**: a Google Search Console *Domain* property (TXT at the apex) and a
  Bing CNAME — **production only**; staging is never verified nor submitted.
- **Staging**: `staging.numo9.ca` and `*.staging.numo9.ca` (www, app, api …) — basic auth and
  `noindex` (Q-04-T04).
- **TTL** 3600 s; lower to 300 s a day before a planned address change.

## Values to fill at go-live

The plan holds `{PLACEHOLDER}` values until they are known; `check_dns_plan.py --strict` (the
go-live gate) refuses any left:

| Placeholder | Comes from |
|---|---|
| `PROD_IPV4`, `PROD_IPV6`, `STAGING_IPV4`, `STAGING_IPV6` | Terraform output (S-02-T02) |
| `SPF_INCLUDE`, `DKIM_SELECTOR_A_TARGET`, `DKIM_SELECTOR_B_TARGET`, `DKIM_RETURN_PATH_TARGET` | The transactional email provider's domain setup screen (SP-03) |
| `GOOGLE_SITE_VERIFICATION` | Search Console → Add property → Domain → TXT value |
| `BING_VERIFICATION_NAME` | Bing Webmaster Tools → CNAME verification (the host name; target `verify.bing.com`) |

## Records

| Name | Type | Value | Purpose |
|---|---|---|---|
| `@` | A | `{PROD_IPV4}` | Apex — Caddy redirects to https://www.<domain> (308) |
| `@` | AAAA | `{PROD_IPV6}` | Apex over IPv6 |
| `www` | CNAME | `@` | Public website (Next.js, /en and /fr) |
| `app` | CNAME | `@` | The Numo9 web app |
| `api` | CNAME | `@` | REST API, public API v1, webhooks, OAuth (Django) |
| `pay` | CNAME | `@` | Invoice pay pages and receipts (P-02) |
| `developers` | CNAME | `@` | Developer portal and OpenAPI docs (W-01) |
| `status` | CNAME | `@` | Status page (Uptime Kuma, Q-04-T12) |
| `stats` | CNAME | `@` | Cookie-less analytics (self-hosted Plausible, Q-04-T09) |
| `staging` | A | `{STAGING_IPV4}` | Staging (basic auth, noindex — Q-04-T04) |
| `staging` | AAAA | `{STAGING_IPV6}` | Staging over IPv6 |
| `*.staging` | CNAME | `staging` | Staging subdomains (www.staging, app.staging, api.staging …) |
| `@` | CAA | `0 issue "letsencrypt.org"` | Only Let's Encrypt may issue (Caddy's automatic TLS) |
| `@` | CAA | `0 issuewild ";"` | No wildcard certificates |
| `@` | CAA | `0 iodef "mailto:security@numo9.ca"` | Where CAs report refused requests |
| `@` | MX | `0 .` | Null MX (RFC 7505) until inbound mail (in.<domain>) arrives — the apex receives no mail |
| `@` | TXT | `v=spf1 include:{SPF_INCLUDE} -all` | SPF: only the transactional provider sends as the domain; everything else fails |
| `numo9a._domainkey` | CNAME | `{DKIM_SELECTOR_A_TARGET}` | DKIM key 1 (provider-hosted, rotatable) |
| `numo9b._domainkey` | CNAME | `{DKIM_SELECTOR_B_TARGET}` | DKIM key 2 (rotation spare) |
| `bounce` | CNAME | `{DKIM_RETURN_PATH_TARGET}` | Return path (bounces) — aligned SPF for the provider's envelope sender |
| `_dmarc` | TXT | `v=DMARC1; p=quarantine; sp=quarantine; pct=100; adkim=r; aspf=r; fo=1; rua=mailto:dmarc-reports@numo9.ca` | DMARC: quarantine what fails, aggregate reports daily |
| `@` | TXT | `google-site-verification={GOOGLE_SITE_VERIFICATION}` | Google Search Console — Domain property |
| `{BING_VERIFICATION_NAME}` | CNAME | `verify.bing.com` | Bing Webmaster Tools — CNAME verification |

## Import into the DNS provider

```bash
python tools/ci/check_dns_plan.py infra/dns/zone.toml --strict --bind --values values.toml > zone.bind
```

`values.toml` holds `PLACEHOLDER = "value"` lines (not committed). Most DNS providers import a
BIND zone file; otherwise copy the table. Verification after the change: the
[DNS & SEO runbook](dns-seo-runbook.md).

## Edge: Caddy (Q-04-T02)

`infra/caddy/Caddyfile` (production) and `infra/caddy/Caddyfile.staging` serve every host of this
plan; `NUMO9_DOMAIN` and `NUMO9_ACME_EMAIL` come from the environment.

| Host | Goes to | Notes |
|---|---|---|
| `<domain>` | — | 308 → `https://www.<domain>{uri}` |
| `www` | frontend; backend for `/api/v1/*`, `/_allauth/*`, `/api/public/*`, `/oauth/*` | Canonical website host |
| `app` | as `www`, plus Django admin, static files and `/healthz` → backend | The web app |
| `api` | backend | `X-Robots-Tag: noindex`; provider webhooks `/webhooks/*` |
| `pay` | as `www` | `X-Robots-Tag: noindex, nofollow` |
| `developers` | as `www`; `/` → `/developers` | Developer portal |
| `status` | Uptime Kuma | Q-04-T12 |
| `stats` | Plausible | Q-04-T09; `noindex` |

Every site: automatic Let's Encrypt certificate and HTTP → HTTPS, TLS 1.2 / 1.3 only, HTTP/3,
HSTS `max-age=63072000; includeSubDomains; preload` (preload-ready — submit to the preload list
only when every subdomain is HTTPS), `nosniff`, `strict-origin-when-cross-origin`, a
Permissions-Policy, COOP, no `Server` / `X-Powered-By`, zstd / gzip, JSON access logs. The
application's own headers (CSP with nonces from Next.js, Django's) pass through.

Staging: the same hosts under `staging.<domain>`, basic auth (`NUMO9_STAGING_USER` +
`NUMO9_STAGING_PASSWORD_HASH`, a bcrypt hash from `caddy hash-password`) except `/healthz`,
`/webhooks/*` and the analytics beacon `/api/event`, and `X-Robots-Tag: noindex, nofollow, noarchive` on every response.

Checked in CI: `tools/ci/check_caddyfile.py` (the rules above, the hosts against this plan, the
backend paths against the frontend's) and `caddy validate`. The external grades (SSL Labs A+,
securityheaders.com A) are run against the live hosts — runbook.

## Mail authentication (Q-04-T03)

Numo9's own mail (`DEFAULT_FROM_EMAIL`, e.g. `no-reply@<domain>`: verification, invitations,
lead auto-replies, platform notices) is authenticated by the records above:

| Mechanism | Record | Rule |
|---|---|---|
| SPF | apex TXT `v=spf1 include:<provider> -all` | Only the transactional provider sends; ≤ 10 lookups |
| DKIM | `numo9a._domainkey`, `numo9b._domainkey` CNAME → provider | Provider-hosted keys; the spare allows rotation without downtime |
| Return path | `bounce` CNAME → provider | Aligned SPF for the envelope sender |
| DMARC | `_dmarc` TXT `p=quarantine; sp=quarantine; pct=100; adkim=r; aspf=r; fo=1; rua=mailto:dmarc-reports@<domain>` | Quarantine what fails; daily aggregate reports to our own mailbox (no external authorization record needed) |

Checks:

- `python tools/ci/check_dns_plan.py infra/dns/zone.toml` — syntax and rules (CI);
- `python manage.py check_platform_dns --only mail --values values.toml` — what is published
  against the plan, record by record (dnspython; `ok` / `missing` / `wrong` / `skipped`);
- `python manage.py dmarc_probe --platform --to <test mailbox> --imap-host … --imap-user …
  --imap-password …` — a real message from `DEFAULT_FROM_EMAIL`; passes only when the receiver
  reports `dmarc=pass` aligned with the domain (A-07-T07 harness);
- `checkdmarc <domain>` (`pipx run checkdmarc <domain>`) — an independent second opinion on SPF
  lookups, DMARC syntax and report authorization, run from an operator's machine.

Move to `p=reject` after four weeks of aggregate reports without legitimate failures (runbook).
