# Monitoring and logging stack (S-04)

How production is observed: error tracking, logs, metrics, traces, dashboards and alerts. What
"healthy" means is in [SLOs and alert catalogue](slo.md). The production server is bought at
deployment (ADR-0002); everything here is configuration in the repository, validated in CI, and
switched on by the deploy of the monitoring Compose file.

## Error tracking — Sentry (S-04-T03)

| Project | Process | DSN variable | Notes |
|---|---|---|---|
| `numo9-backend` | Django API (gunicorn) | `SENTRY_DSN` | `service=backend` tag |
| `numo9-celery` | Celery worker and beat | `SENTRY_DSN_CELERY` (falls back to `SENTRY_DSN`) | Celery integration: failing task name, retries; `service=celery-worker` / `celery-beat` |
| `numo9-frontend` | Next.js | `NEXT_PUBLIC_SENTRY_DSN` (build time) | Not wired yet (see status below) |
| `numo9-mobile` | Mobile app | — | Later (mobile phase) |

- **Organisation and region:** a Sentry organisation in the **EU region** (data-residency
  register), owned by the Client's account once handed over.
- **Release tagging:** `NUMO9_RELEASE` = the deployed image tag (`deploy.sh` exports
  `NUMO9_TAG`), so every event names its release and a regression maps to a deploy.
- **Service:** `NUMO9_SERVICE` (`backend`, `celery-worker`, `celery-beat`) is set per container
  in the Compose file; it picks the project and becomes the `service` tag.
- **PII scrubbing:** no user identity, request bodies, local variables or SQL parameters are
  sent; `before_send` / `before_breadcrumb` scrub SIN, bank and card numbers, tokens and
  passwords from everything else (S-03-T06).
- **Check after a DSN change:** `docker compose exec backend python manage.py sentry_test`
  (and the same in the worker container) prints the event id and release; find it in Sentry with
  `release:<tag>`.

**Status:** backend and Celery configuration done and tested with a capturing transport. Still
to do at deployment: create the four projects in the Client's Sentry organisation, put the DSNs
in the SOPS files, run `sentry_test` in each container. The frontend SDK
(`@sentry/nextjs`, release + source-map upload in the image build) is not added yet.
