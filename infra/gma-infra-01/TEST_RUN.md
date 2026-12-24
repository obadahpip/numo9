# Numo9 client test run — gma-infra-01 → https://numo9.pydusk.ca

## Before running (once)

1. Cloudflare DNS for pydusk.ca, both **A → 89.167.10.1, proxied**:
   - `numo9.pydusk.ca` — the app, website, console, portal, Mailpit (`/mailpit/`)
   - `numo9-files.pydusk.ca` — document uploads/downloads (MinIO)
2. Optional `numo9/.env.gmail` (git-ignored) — real email through Gmail:
   ```
   EMAIL_HOST_USER=graymatterai2003@gmail.com
   EMAIL_HOST_PASSWORD=<16-character Gmail app password>
   ```
   Missing → every email is caught in Mailpit (`https://numo9.pydusk.ca/mailpit/`, login printed at the end).
3. Optional `numo9/.env.stripe` (git-ignored) — Stripe **test mode** (subscriptions, invoice pay links, PAD):
   ```
   STRIPE_SECRET_KEY=sk_test_...
   STRIPE_PUBLISHABLE_KEY=pk_test_...
   STRIPE_WEBHOOK_SECRET=whsec_...           # endpoint https://numo9.pydusk.ca/webhooks/stripe/
   STRIPE_CONNECT_WEBHOOK_SECRET=whsec_...   # endpoint https://numo9.pydusk.ca/webhooks/stripe/connect/
   ```
   Missing → payment screens show as unavailable (checkout 503). Live keys are refused.

## Run (Git Bash, repository root, Docker Desktop running, VPN on if SSH to gma-infra-01 needs it)

```bash
bash infra/gma-infra-01/deploy.sh
```

Order: commit → PR → merge (`--admin`) → build images locally → upload → on the server: `.env`,
swap, Caddy sites, migrations (~15 min first time), ClamAV signatures (~10 min first time),
`seed_test_run`. Ends by printing `infra/gma-infra-01/test-accounts.txt` (git-ignored).

Re-running is safe: the stack is updated, the data and accounts are kept; passwords are reissued.

## What the client gets

| Account | Sees |
|---|---|
| platform_owner | `/console` — packages/prices, trials, founding counter, demo manager, impersonation, flags (2FA set-up at first sign-in) |
| practice_admin, accountant, payroll_specialist, reviewer | Profitex practice workspace serving all 4 organisations |
| org_owner | owner of all 4 organisations; also UAT decision maker |
| employee | self-service in the demo and scenario organisations |

| Organisation | Content |
|---|---|
| Maple Leaf Demo Co. (test run) | U-07 seeded Canadian demo (resettable from the console) |
| Northern Trail Outfitters Ltd. (test run) | scenario: 2 filed GST/HST quarters, invoice 101 → 101-1, fixed assets, vehicle loan, approved pay run |
| Refined Imports Inc. (Xero import test) | synthetic Xero exports imported, tie-out 0.00 |
| Blank Slate Consulting Inc. (empty test org) | chart of accounts only |

Packages are created with **test prices** (Accounting, Tax, Payroll, Inventory, Finance, Complete);
every organisation is on Complete. Tax payments run against the sandbox provider stub.

## Changes of 24 Dec 2026 (issue-list fixes)

- **Django admin** is no longer at `/admin/`: `remote.sh` generates `NUMO9_ADMIN_PATH` in `.env`
  once and prints the URL at the end of every run (`https://numo9.pydusk.ca/manage-…/`).
- **CSP is enforced.** If a page breaks, add `NUMO9_CSP_MODE=report-only` to `~/numo9-test/.env`
  and run `docker compose up -d frontend`.
- **Client IP** comes from Cloudflare's `CF-Connecting-IP` (sessions, audit log, rate limits).
- **Demo seed v3**: `seed_test_run` resets the demo organisation to it and rebuilds the scenario
  organisation (the old one is retired, so the scenario organisation gets a **new id**).
  Receivables and payables are real invoices and bills; dates are relative to the day of the reset.
- **Translations page**: `deploy.sh` uploads `frontend/messages`, `i18n/`, `docs/i18n` and
  `backend/locale` to `~/numo9-test/repo` (mounted in the backend at `/srv/numo9-repo`).
- The numo9 block of the server's Caddyfile is rewritten on every run (a backup is kept).

## Server commands (ssh deploy@89.167.10.1, `cd ~/numo9-test`)

```bash
docker compose ps
docker compose logs -f backend worker
docker compose exec backend python manage.py seed_test_run --reset-passwords --out /tmp/a.txt
docker compose down            # stop (data kept)
```
