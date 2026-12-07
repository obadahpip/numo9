# DNS & SEO runbook (Q-04-T13)

Operating the Numo9 domain, its certificates and mail authentication, and the website's search
presence. Reference pages: [DNS plan](dns-plan.md) (records, Caddy hosts, mail authentication)
and [Search engines and indexing](seo.md) (robots, sitemap, canonical, hreflang, JSON-LD, CI
gate, Search Console, status page); analytics: [Website analytics and funnel](../architecture/website-analytics.md).

Throughout, `<domain>` is the Numo9 domain (working assumption `numo9.ca`) and commands run from
the repository root unless they say otherwise.

## 1. Go-live checklist

Do it in this order; each step names its check.

| # | Step | Check |
|---|---|---|
| 1 | Fill `values.toml` (not committed): server IPs (Terraform output), the email provider's SPF include / DKIM / return-path hosts (SP-03), the Google and Bing verification values | `python tools/ci/check_dns_plan.py infra/dns/zone.toml --strict` with the values merged (no placeholder left) |
| 2 | Lower the TTL of any existing records to 300 s a day before | — |
| 3 | Import the zone: `python tools/ci/check_dns_plan.py infra/dns/zone.toml --strict --bind --values values.toml > zone.bind` → DNS provider | `cd backend && python manage.py check_platform_dns --values ../values.toml` — every record `ok` |
| 4 | Start Caddy with `NUMO9_DOMAIN`, `NUMO9_ACME_EMAIL` (production) / staging credentials (`caddy hash-password`) | `curl -I https://www.<domain>/en` → 200, `curl -I https://<domain>/` → 308 to www; Caddy log shows one certificate per host |
| 5 | Website environment: `NUMO9_SITE_ENV=production`, `NUMO9_SITE_URL=https://www.<domain>`, `NUMO9_STATUS_URL`, `NUMO9_ANALYTICS_URL`, `NUMO9_ANALYTICS_DOMAIN` (staging: `NUMO9_SITE_ENV=staging`) | `python tools/ci/check_indexability.py https://www.<domain> --expect index`; staging: `… https://staging.<domain> --expect noindex` |
| 6 | Grades: [SSL Labs](https://www.ssllabs.com/ssltest/) for www, app, api, pay (target **A+**), [securityheaders.com](https://securityheaders.com) for www and app (target **A**) | Also `python tools/ci/check_security_headers.py https://www.<domain>/en https://app.<domain>/login --hsts` |
| 7 | Mail: provider domain set up with the plan's records | `python manage.py dmarc_probe --platform --to <test mailbox> --imap-host … --imap-user … --imap-password …` → "DMARC passes"; `pipx run checkdmarc <domain>` → SPF valid (≤ 10 lookups), DMARC `p=quarantine`, no warnings |
| 8 | Search Console: add the *Domain* property `sc-domain:<domain>` (TXT already published) → Verify; add a service account as owner; Bing Webmaster Tools: add the site, CNAME verification → Verify; store `GOOGLE_SEARCH_CONSOLE_TOKEN` / `BING_WEBMASTER_API_KEY` as production secrets and `PRODUCTION_WEBSITE_URL` as a variable | `python manage.py check_platform_dns --only search --values ../values.toml`; the next production deploy runs `submit_sitemap.py` |
| 9 | Analytics: `docker compose -f infra/analytics/docker-compose.plausible.yml --env-file plausible.env up -d`, create the owner account and site `www.<domain>`, API key → `PLAUSIBLE_API_KEY=… python tools/ci/plausible_goals.py https://stats.<domain> infra/analytics/goals.json`; backend `NUMO9_ANALYTICS_EVENTS_URL` | Visit `/en`, click "Start free trial", see the page view and `cta_click` in the dashboard within a minute |
| 10 | Status page: `docker compose -f infra/status/docker-compose.uptime-kuma.yml up -d`, owner account, monitors from `infra/status/monitors.toml`, status page `numo9` as entry page | `https://status.<domain>` shows every monitor up; the footer and the app's "System status" open it |
| 11 | Structured data: the [Rich Results Test](https://search.google.com/test/rich-results) on `/en`, `/en/pricing`, a product page and an article | Organization, Offers, FAQ, Breadcrumb, Article detected without errors (the software rich result needs genuine ratings — expected "not eligible" until reviews exist) |
| 12 | Raise the TTL back to 3600 s | — |

## 2. After go-live

- **Week 1** — CSP in report-only for a week (S-03), then enforce. Watch the Search Console
  *Pages* report for "Submitted URL marked noindex" (should be none: unpublished legal pages are
  left out of the sitemap) and for hreflang errors.
- **Weeks 1–4** — read the DMARC aggregate reports (`dmarc-reports@<domain>`; a report reader or
  the provider's dashboard). Every legitimate sender must pass aligned SPF or DKIM.
- **After 4 clean weeks** — DMARC `p=reject` (and `sp=reject`): edit `_dmarc` in
  `infra/dns/zone.toml` (the checker accepts quarantine or reject), import, `check_platform_dns
  --only mail`, `dmarc_probe --platform`.
- **HSTS preload** — once every subdomain has served HTTPS for a month without issue: submit
  `<domain>` at [hstspreload.org](https://hstspreload.org) (the header already has `preload`,
  2 years and `includeSubDomains`; the apex redirects to HTTPS www). Removal takes months — only
  when certain no subdomain will ever need plain HTTP.

## 3. Routine checks

| When | Check |
|---|---|
| Every CI run | DNS plan, Caddyfile rules + `caddy validate`, status monitors coverage (infra job); Lighthouse SEO ≥ 90, hreflang, lychee (website SEO job) |
| Every staging deploy | `check_indexability --expect noindex` (deploy-staging) |
| Every production deploy | `check_indexability --expect index`, sitemap submitted (deploy-prod) |
| Monthly | `check_platform_dns` (all groups), `checkdmarc <domain>`, SSL Labs grade, Search Console coverage and Core Web Vitals, Plausible goals still recording |
| Certificate expiry | Uptime Kuma certificate-expiry notifications (14 days); Caddy renews at ~30 days left |

## 4. Changes

- **New subdomain** — add it to `infra/dns/zone.toml` (CNAME `@`), a site in both Caddyfiles, a
  monitor in `infra/status/monitors.toml`; CI fails until all three agree.
- **Email provider chosen / changed** — replace `SPF_INCLUDE` and the DKIM / return-path targets
  in `values.toml`, keep the old DKIM selector published until mail signed with it has stopped
  (48 h), then `check_platform_dns --only mail` and `dmarc_probe --platform`.
- **DKIM rotation** — publish the new key under the spare selector (`numo9b`), switch signing at
  the provider, wait 48 h, retire the old one.
- **New website page** — give its `generateMetadata` `alternates: webAlternates(segment, path)`
  (the hreflang test fails otherwise), add it to `SITEMAP_PATHS` if it should be indexed, and to
  `lighthouserc.seo.json` if it is a main page.

## 5. Troubleshooting

| Symptom | Look at |
|---|---|
| Staging appears in search results | `NUMO9_SITE_ENV` on staging must be `staging`; `check_indexability --expect noindex`; Search Console *Removals* for the staging host (it should not be a verified property) |
| Production pages "Excluded by noindex" | `NUMO9_SITE_ENV` must be exactly `production`; `curl -I` for `X-Robots-Tag`; the page's `<meta name="robots">` |
| Certificate not issued | DNS record present (`dig +short <host>`), CAA allows Let's Encrypt, ports 80/443 open, Caddy log (`docker compose logs caddy`), Let's Encrypt rate limits |
| Mail in spam | `dmarc_probe --platform` verdicts (spf / dkim / dmarc), `check_platform_dns --only mail`, provider bounce dashboard, A-07 suppression list |
| Goals missing in Plausible | Browser: `NUMO9_ANALYTICS_URL`, CSP `connect-src` contains the stats origin, Do Not Track off for the test; server goal: `NUMO9_ANALYTICS_EVENTS_URL` on the backend, backend log `analytics.goal_*` |
| hreflang errors in Search Console | `python tools/ci/check_hreflang.py https://www.<domain> --sitemap` |

## 6. Rollback

- DNS: re-import the previous zone file (keep the last `zone.bind` with the release); TTL 300 s
  makes it quick.
- Caddy: the previous Caddyfile from the last release tag; `caddy reload`.
- Indexing emergency (wrong content public): set `NUMO9_SITE_ENV=staging` on production
  (everything becomes `noindex`, robots.txt disallows all) and request removals in Search Console;
  undo once fixed.
