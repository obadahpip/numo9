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

## Metrics — Prometheus and exporters (S-04-T04)

`infra/monitoring/docker-compose.monitoring.yml` runs Prometheus (30-day retention, 20 GB cap)
and the exporters on the app server, joined to the application's Compose network
(`NUMO9_APP_NETWORK`, default `numo9_default`). Scrape configuration:
`infra/monitoring/prometheus/prometheus.yml`.

| Job | Target | What it measures |
|---|---|---|
| `django` | `backend:8000/metrics/django` (bearer token) | django-prometheus: requests, status codes, latency per view (buckets at the SLO bounds 0.8 / 1.5 / 3 s), exceptions — aggregated over gunicorn workers (multiprocess mode, `backend/gunicorn.conf.py`) |
| `numo9-payments` | `backend:8000/metrics/payments` (bearer token) | Stripe Connect webhook lag, failures, backlog (P-01-T18) |
| `celery` | `celery-exporter:9808` | workers up, queue lengths, task outcomes and runtimes |
| `postgres` | `postgres-exporter:9187` | `pg_up`, connections, replication lag, WAL archiving age (`exporters/postgres-queries.yml`) |
| `redis` | `redis-exporter:9121` | memory used / max, clients, evictions |
| `node` | `node-exporter:9100` | CPU, memory, disk space; textfile collector for backup and synthetic-check results |
| `caddy` | `caddy:2019/metrics` | edge requests and durations (`infra/monitoring/caddy/metrics.caddy` in the Caddyfile) |
| `blackbox-http` | `/healthz` probes (`targets/http.yml`) | availability SLI (`probe_success`) |
| `blackbox-tls` | public hosts `:443` (`targets/tls.yml`) | certificate expiry |

Every `/metrics/*` endpoint answers **404** without `Authorization: Bearer <NUMO9_METRICS_TOKEN>`
(Compose secret `metrics_token`). The exporters are not published; Prometheus listens on
`127.0.0.1:9090` only.

At deployment (T-05-T03): create the read-only monitoring role
`CREATE ROLE numo9_monitor LOGIN PASSWORD '…' IN ROLE pg_monitor;` (password
`POSTGRES_EXPORTER_PASSWORD` in the SOPS file), add the public hosts to `targets/*.yml` once DNS
exists (T-05-T05), set Redis `maxmemory` (the memory alert compares against it), import
`metrics.caddy` in the Caddyfile, then check **Status › Targets** shows every job `UP`.

## Business metrics (S-04-T05)

`GET /metrics/business` (bearer token, scraped every 60 s by the `numo9-business` job) —
computed on scrape from indexed aggregates, platform-wide, no tenant names
(`backend/numo9/ops/business.py`):

| Metric | Type | Meaning |
|---|---|---|
| `numo9_journal_entries_posted_total` | counter | entries posted (sum of gap-free journal numbering); `rate()` = posting rate |
| `numo9_import_jobs_total{task,outcome}` | counter | finished import jobs: `succeeded` / `failed` / `dead` (spreadsheet, bank statement, Xero migration) |
| `numo9_import_job_duration_seconds{task}` (`_sum`, `_count`) and `numo9_import_job_duration_quantile_seconds{task,quantile}` | summary / gauge | import job duration over the last 24 h (p50, p95, max) |
| `numo9_import_runs{status}` | gauge | spreadsheet import runs by status |
| `numo9_webhook_processing_lag_seconds{source}` | gauge | age of the oldest waiting work: `billing`, `connect` (Stripe events not processed), `public_api` (overdue deliveries) |
| `numo9_tax_payments{route,status}` | gauge | tax payments by route and status |
| `numo9_dunning_queue` / `numo9_dunning_reminders_sent_total` | gauge / counter | subscriptions past due; dunning steps taken |
| `numo9_jobs{status}` / `numo9_job_queue_lag_seconds{queue}` | gauge | jobs still going; oldest job waiting per queue (SLO-5) |

Job counters cover job runs still kept (A-08 retention, 30 days): use `increase()` over hours,
not months.

## Logs — Loki and Alloy (S-04-T06)

- **Collection:** Grafana Alloy (`infra/monitoring/alloy/config.alloy`; Promtail reached end of
  life in 2026) reads the Docker logs of the application project (`numo9` / `numo9-staging`) and
  pushes them to Loki. Labels: `service`, `level`, `environment`. The ids `org_id`,
  `request_id`, `user_id`, `job_id` from the JSON lines (S-04-T02) are **structured metadata**:
  searchable, but not labels (thousands of organisations must not become thousands of streams).
- **Search by organisation:** Grafana › Explore › Loki:
  `{service="backend"} | org_id="<organisation public id>"`; one request:
  `{service=~"backend|worker"} | request_id="<X-Request-ID>"`.
- **PII:** the application scrubs every line (S-03-T06); Alloy masks SIN and card-number shapes
  again before storage (defence in depth; it can also mask other 13–19 digit numbers).
- **Retention:** 90 days hot (`retention_period: 2160h`, compactor deletes older chunks). Logs are
  not an archive of records: the CRA six-year archive is the database backups (S-05).

At deployment: start the monitoring Compose file, open Explore, and run the org_id query above
for the smoke organisation (S-04-T06 acceptance "logs searchable by org_id").

## Traces — OpenTelemetry and Tempo (S-04-T07)

`backend/numo9/ops/tracing.py`. With `OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318` the backend
and workers send spans over OTLP/HTTP to Grafana Tempo (7-day retention,
`infra/monitoring/tempo/tempo.yml`); without it tracing is a no-op. Sampling:
`NUMO9_OTEL_SAMPLE_RATIO` (default 1.0). Resource: `service.name=numo9-<service>`,
`service.version=<release>`, `deployment.environment`.

| Span | Where | Attributes |
|---|---|---|
| `report.run` | every report run (screen, export, API) | `numo9.report`, `numo9.org_id`, `numo9.report.date_from` / `date_to` / `book`, `numo9.report.cache_hit`, `numo9.report.layout` |
| `report.compute` (child) | the engine's work (absent on a cache hit) | `numo9.report` |
| `job <task>` | every background job delivery — imports (`numo9.imports.apply`, bank statement imports, Xero migration), exports, … | `numo9.job_id`, `numo9.job_task`, `numo9.job_queue`, `numo9.job_attempt`, `numo9.org_id`; error status + exception event on failure |

Attributes hold public ids only — never names, emails or amounts. To see a 12-month report's
trace: Grafana › Explore › Tempo, search `{ name = "report.run" && span.numo9.report = "profit_and_loss" }`.

## Dashboards — Grafana (S-04-T08)

Provisioned as code: datasources (`grafana/provisioning/datasources/`: Prometheus, Loki, Tempo
with trace → log links by `org_id`) and dashboards (`grafana/provisioning/dashboards/`, folder
**Numo9**, UI edits not saved). The six S-04 dashboards are generated by
`infra/monitoring/grafana/build_dashboards.py` (run it after a change; CI fails when the JSON is
out of date):

| Dashboard | uid | Shows |
|---|---|---|
| Platform overview | `numo9-overview` | SLO tiles (availability 30 d, error rate, API / report / dashboard p95, queue lag), alerts firing, workers, database, last backup, synthetic check, posting rate |
| API | `numo9-api` | requests by method and status, 5xx ratio, p50/p95/p99, reports and dashboards p95, slowest views, 5xx by view, exceptions, Caddy |
| Workers & queues | `numo9-workers` | workers up, queue lag per queue, jobs by status, broker queue length, task outcomes and runtimes |
| Database | `numo9-database` | Postgres up, connections, replica lag, WAL archive age, backup age and verification, size, TPS, Redis memory, disk free |
| Billing & payments | `numo9-billing` | billing / Connect / public-API webhook lag, Stripe failures, dunning, tax payments by route and status, gateways |
| Imports | `numo9-imports` | import outcomes and duration (24 h), import runs by status, import job warnings and errors from Loki |
| Online payments (P-01-T18) | `numo9-payments` | Stripe Connect detail, hand-written |

Grafana listens on `127.0.0.1:3000` (SSH tunnel or the protected ops host), no anonymous access,
admin password `GRAFANA_ADMIN_PASSWORD` in the SOPS file.

## Alert rules (S-04-T09)

`infra/monitoring/prometheus/rules/numo9.yml` — one rule per row of the
[alert catalogue](slo.md#3-alert-catalogue) (26 rules in groups api, workers, database, backups,
payments, monitoring). Each rule has the labels `severity`, `service`, `runbook` (`RB-nn`) and
`runbook_url`, and annotations `summary`, `description`, `metric`, `threshold`, `duration`,
`runbook_url`, so every notification names the metric, threshold, duration and runbook link.

CI (`monitoring` job): `tools/ci/check_alert_rules.py` (structure, durations, balanced
expressions, labels/annotations, runbook URL ↔ id, and the rules equal the catalogue: same
alerts, runbook ids, severities and durations) and `promtool check rules` from the pinned
Prometheus image. Change a threshold in the catalogue, the rule and the runbook entry together.

## Alert routing — Alertmanager (S-04-T10)

`infra/monitoring/alertmanager/alertmanager.yml.tmpl`, rendered by `render.sh` (fills only the
`ALERT_*` recipients from the SOPS `.env`, refuses when one is missing; the rendered file is
git-ignored) before `docker compose up`. Message templates: `alertmanager/templates/numo9.tmpl`
(subject with status, severity, alert and service; body lists metric, threshold, duration, start
time, description and the runbook link of every alert).

| Route | Receiver | Channels | Timing |
|---|---|---|---|
| `alertname="NUMO9Watchdog"` | `heartbeat` | webhook to the external heartbeat service (`ALERT_HEARTBEAT_URL`) | every 1 min |
| `severity="critical"` | `critical` | email `ALERT_EMAIL_CRITICAL` (on-call + platform owner) **and** chat/SMS webhook `ALERT_WEBHOOK_URL` | wait 10 s, repeat 1 h |
| `severity="warning"` (and default) | `oncall-email` | email `ALERT_EMAIL_ONCALL` | wait 30 s, group 5 min, repeat 4 h |
| `severity="info"` | `drill` | email `ALERT_EMAIL_ONCALL` | wait 5 s |

- **Grouping:** by `alertname` + `service` (an alert storm on one service is one message).
- **Inhibition:** a critical silences warnings of the same service; API down silences latency,
  error-rate, burn-rate and synthetic alerts; Postgres down silences connections, replica lag,
  WAL archive and the latency/error consequences; disk critical silences disk low on the same
  filesystem. The watchdog is never inhibited.
- **Dead-man's switch:** `NUMO9Watchdog` always fires; Alertmanager pings the heartbeat URL every
  minute. Configure the external check (for example a Healthchecks-style service) to alert the
  same critical recipients when no ping arrives for 5 minutes — that covers Prometheus,
  Alertmanager or the whole server being down.
- **Muted channel:** critical alerts go to two independent channels.

At deployment: the Client provides the recipients and the webhook/heartbeat accounts; put them in
the SOPS file, run `render.sh`, start the stack, then stop Alertmanager for 6 minutes and confirm
the heartbeat service's alert arrives (S-04-T10 acceptance, repeated in the S-04-T13 drill).

## Synthetic golden path (S-04-T11)

`frontend/synthetic/golden-path.spec.ts` (Playwright, config `playwright.synthetic.config.ts`):
the smoke user signs in → the smoke organisation's dashboard loads → the trial balance runs and
shows its table. Read-only. `infra/monitoring/synthetic/run-golden-path.sh` runs it (pinned
Playwright image, 240 s timeout, one retry inside Playwright) and writes
`numo9_synthetic_success`, `numo9_synthetic_duration_seconds` and
`numo9_synthetic_last_run_timestamp_seconds` (`check="golden-path"`) to node_exporter's textfile
directory; `numo9-synthetic.timer` starts it every 5 minutes. Alert
`NUMO9SyntheticGoldenPathFailing` (RB-25) fires after 10 minutes of failures, or when no run is
recorded for 15 minutes.

At deployment (after T-05-T13/T-05-T19): create the smoke user (read-only role, smoke
organisation only, no 2FA requirement), put `SYNTHETIC_BASE_URL`, `SYNTHETIC_EMAIL`,
`SYNTHETIC_PASSWORD`, `SYNTHETIC_ORG` in `/opt/numo9/.env.synthetic` (from SOPS), install the
units, and break the smoke user's password once to see the alert arrive. **Status page:** not
built yet (a public status page on the `status` host of T-05-T05 is still to be chosen).

## Console — Operations › Monitoring (S-04-T12)

`/console/operations/monitoring` (permission `platform.ops.view`: platform owner and platform
support), backed by `GET /api/v1/platform/ops/monitoring` (`backend/numo9/ops/monitoring.py`):

- **Status tiles** — the six SLOs from Prometheus' HTTP API (`NUMO9_PROMETHEUS_URL`, e.g.
  `http://prometheus:9090` on the monitoring network): value, target and a worded traffic light
  (on target / off target / unknown). Prometheus not configured or unreachable → every tile is
  *Unknown* and the page says why; nothing else fails.
- **Open alerts and incidents** — Alertmanager sends every notification (route `numo9-console`,
  `continue: true`, watchdog excluded) to `POST /webhooks/alertmanager` with
  `Authorization: Bearer <NUMO9_ALERT_WEBHOOK_TOKEN>`; each alert fingerprint is one `Incident`
  (firing → resolved, notification count). Each open alert shows metric, threshold, duration and
  its runbook link.
- **Top errors** — the endpoints answering 5xx in the last hour; **latency** — API p95 every
  15 minutes over 24 hours.

## Alert drill (S-04-T13)

Proves that every alert class fires **and is received**. Run before go-live (T-05-T12 needs
"S-04 alerts tested") and after any change to routing or recipients, in a maintenance window
(the database class pauses Postgres).

- **Test alert switch** (`/ops/test-alert`): `POST /api/v1/platform/ops/test-alert`
  `{"minutes": 15}` (permission `platform.ops.drill`, platform owner; audited) or on the server
  `python manage.py ops_test_alert --minutes 15` / `--clear` / `--status`. While raised,
  `numo9_test_alert_active{raised_by}` is 1 and `NUMO9TestAlert` (info) travels the full path:
  metric → rule → Alertmanager → drill recipients and the console's incident list.
- **Script:** `infra/monitoring/drill/alert_drill.sh` triggers, waits for Alertmanager to list
  the alert, asks the operator when each recipient received it, restores, and writes
  `docs/operations/drills/<date>-alert-drill.md`:

| Class | How it is triggered | Alert |
|---|---|---|
| test-alert | `ops_test_alert --minutes 15` | NUMO9TestAlert |
| worker | `docker compose stop worker` | NUMO9CeleryWorkersDown |
| database | `docker compose pause postgres` | NUMO9PostgresDown |
| certificate | an already-expired host in `targets/tls.yml` | NUMO9CertificateExpiringSoon |
| heartbeat | `stop alertmanager` for 6 minutes | the external heartbeat service's alert |

`--dry-run` prints the plan; `--only <class>` runs one class. A class without both times
(active in Alertmanager, received by recipients) is a finding: fix it and drill that class again.
