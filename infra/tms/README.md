# Translation management system — Weblate (X-01-T02)

Decision: [ADR-0021](../../docs/adr/0021-i18n-architecture.md) — self-hosted **Weblate**, Git-native.

| | |
|---|---|
| URL | `https://translate.staging.numo9.ca` (staging host, own Caddy + Let's Encrypt) |
| Stack | `docker-compose.tms.yml`: PostgreSQL 16, Redis 7, Weblate 5, Caddy 2 |
| Source of truth | the Git repository — Weblate pulls `main`, pushes `weblate/<component>` branches and opens PRs |
| Bot account | GitHub machine user (`WEBLATE_GITHUB_USERNAME` / `WEBLATE_GITHUB_TOKEN`): repository write, nothing else |
| Components | `frontend` — ICU JSON `frontend/messages/*.json` (template `en-CA.json`, ICU checks); `backend` — gettext `backend/locale/*/LC_MESSAGES/django.po` |
| API | used by the translator workbench (X-01-T23) and screenshot capture (X-01-T24): `NUMO9_TMS_URL`, `NUMO9_TMS_TOKEN`, `NUMO9_TMS_PROJECT` in the backend settings |

## Deploy (staging host)

1. DNS: `translate.staging.numo9.ca` → the staging host (A/AAAA).
2. GitHub: create the machine user, add it to the repository with *write*, create a fine-grained
   token (contents + pull requests on this repository only).
3. `cp infra/tms/tms.env.template infra/tms/.env` and fill every value (passwords from the
   password manager; pin `WEBLATE_IMAGE` to the exact current 5.x tag).
4. `python scripts/i18n/tms_check.py --compose` — static checks + `docker compose config`.
5. `docker compose -f infra/tms/docker-compose.tms.yml --env-file infra/tms/.env up -d --wait`
6. Sign in as the admin, create an API token for the platform account (*Profile › API access*).
7. `NUMO9_TMS_URL=… NUMO9_TMS_TOKEN=… python scripts/i18n/tms_bootstrap.py --repo https://github.com/<owner>/numo9.git`
   (`--dry-run` prints the API calls first).
8. In Weblate, *Repository maintenance › Push* once: the bot opens the first sync PR
   (`weblate/frontend` → `main`). That PR is the acceptance evidence of X-01-T02.
9. Set `NUMO9_TMS_URL` / `NUMO9_TMS_TOKEN` in the staging backend's `.env` (SOPS).

## Smoke test (manual)

- `curl -fsS https://translate.staging.numo9.ca/healthz/` → 200.
- Signed out, `/projects/numo9/` redirects to the login page (login required).
- Edit one French string in the `frontend` component → after the commit delay (24 h, or
  *Commit* + *Push* by hand) a PR from the bot appears on GitHub.

## Operations

- Backups: the `tms-postgres` and `tms-data` volumes (translation memory, glossary, screenshots);
  Git holds every committed translation, so a lost TMS loses only uncommitted suggestions.
- Upgrades: change `WEBLATE_IMAGE`, `docker compose … pull && up -d` (Weblate migrates itself).
