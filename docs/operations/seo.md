# Search engines and indexing (Q-04)

How the public website is made discoverable in production and invisible everywhere else. The
DNS side is in the [DNS plan](dns-plan.md).

## Environments and robots (Q-04-T04)

| | Production (`NUMO9_SITE_ENV=production`) | Staging / anything else |
|---|---|---|
| Access | Public | Basic auth in Caddy (`Caddyfile.staging`), except `/healthz` and `/webhooks/*` |
| `robots.txt` (`frontend/src/app/robots.ts`) | `Allow: /`; `Disallow:` the app (`/o/`, `/p/`, `/console`, `/account`, `/login`, `/signup`, …), `/api/`, `/pay/`, quotes / invoices links, `/cms/`; `Sitemap: https://www.<domain>/sitemap.xml` | `Disallow: /` — no sitemap |
| `X-Robots-Tag` (middleware) | None on the website (`/en`, `/fr`) and the developer portal; `noindex` on every app page | `noindex, nofollow` on every page (and `noindex, nofollow, noarchive` from Caddy) |
| `<meta name="robots">` | `index, follow` | `noindex, nofollow` |

`NUMO9_SITE_ENV` must be exactly `production` to open the site to crawlers: an unset or mistyped
value keeps it closed. `NUMO9_SITE_URL` is the canonical origin (`https://www.<domain>`).

Automated checks: `frontend/src/web/seo/robots.test.ts` (unit, every environment) and, after each
staging deploy, `tools/ci/check_indexability.py "$STAGING_WEBSITE_URL" --expect noindex`
(`deploy-staging.yml`; repository variable `STAGING_WEBSITE_URL`). In production:
`python tools/ci/check_indexability.py https://www.<domain> --expect index`.
