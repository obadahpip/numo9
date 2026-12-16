# SLOs and alert catalogue (S-04-T01)

What "healthy" means for Numo9 in production, how it is measured, and every alert that fires when
it isn't. The alert rules as code (`infra/monitoring/prometheus/rules/`, S-04-T09) implement this
catalogue one-for-one, and CI fails when a rule and this table disagree or when a rule has no
runbook entry ([alert runbook](alerts.md), S-04-T14).

> **Status:** proposed by GMA, to be approved by the project lead with the Client (S-04-T01
> acceptance "Catalogue approved"). The production server is bought at deployment (ADR-0002):
> until then the numbers below are targets the monitoring stack is configured for, not measured
> results.

## 1. Service level objectives

Measured over a rolling **30-day** window. "Request" means a request to the Django API through
Caddy, excluding `/healthz`, `/metrics/*` and requests answered `429` (rate limit, by design).

| # | SLO | Target | Indicator (SLI) | Source |
|---|---|---|---|---|
| SLO-1 | Availability | **99.5 %** (error budget 3 h 36 min / 30 days) | Successful synthetic `/healthz` probes ÷ all probes, and non-5xx API responses ÷ all API responses | blackbox_exporter `probe_success`; django-prometheus `django_http_responses_total_by_status_view_method_total` |
| SLO-2 | API latency | **p95 < 800 ms** | 95th percentile of API request duration, all views | `django_http_requests_latency_seconds_by_view_method_bucket` |
| SLO-3 | Report latency | **p95 < 3 s** | 95th percentile of `report-run` (P&L, balance sheet, trial balance, 12 months) | same histogram, `view="report-run"` |
| SLO-4 | Dashboard latency | **p95 < 1.5 s** | 95th percentile of organisation and practice home | same histogram, `view=~"org-dashboard\|practice-dashboard"` |
| SLO-5 | Queue lag | **< 60 s** | Age of the oldest job waiting in each Celery queue | `numo9_job_queue_lag_seconds{queue}` (S-04-T05) |
| SLO-6 | Error rate | **< 1 %** | 5xx responses ÷ all API responses over 10 minutes | django-prometheus responses by status |

Error-budget policy: when more than 50 % of the monthly availability budget is spent, feature
deploys pause in favour of reliability fixes until the burn rate is back under 1×; at 100 %, only
fixes ship. The platform owner decides exceptions.

Data-protection SLO (not a latency target, a hard rule): **no SIN, bank account, card number,
password or token in any log line or error report** (S-03-T06 scrubbing, S-04-T02 tests).

## 2. Severities and routing

| Severity | Meaning | Who is told | How fast |
|---|---|---|---|
| `critical` | Users can't work, data is at risk, or an SLO is burning fast | On-call engineer + platform owner (email + SMS/push via the client-provided recipients) | Immediately, repeated every 1 h while firing |
| `warning` | Degraded or trending to an outage | On-call engineer (email / chat) | Grouped, within 5 min; repeated every 4 h |
| `info` | Drill and test signals | Ops channel only | Grouped |
| `none` | Watchdog heartbeat (dead-man's switch) | The external heartbeat service only | Continuously |

Every alert message names the **metric, threshold, duration and runbook link** (S-04 UI/UX
rule). Grouping by `alertname` + `service`, and inhibition (a `critical` silences the matching
`warning`; "API down" silences latency and error-rate alerts) are configured in Alertmanager
(S-04-T10).

## 3. Alert catalogue

`RB-nn` is the runbook entry in the [alert runbook](alerts.md#rb-01) (anchors `rb-01` … `rb-28`).

| Runbook | Alert | Severity | Signal | Threshold | For |
|---|---|---|---|---|---|
| RB-01 | NUMO9ApiDown | critical | `probe_success` of `/healthz` | = 0 | 2m |
| RB-02 | NUMO9AvailabilityBudgetBurn | critical | 5xx ratio, 1 h and 5 min windows | > 14.4 × the 0.5 % budget (2 % of the monthly budget in 1 h) | 2m |
| RB-03 | NUMO9ErrorRateHigh | warning | 5xx responses ÷ all API responses | > 1 % | 10m |
| RB-04 | NUMO9ApiLatencyHigh | warning | API p95 | > 0.8 s | 10m |
| RB-05 | NUMO9ReportLatencyHigh | warning | `report-run` p95 | > 3 s | 15m |
| RB-06 | NUMO9DashboardLatencyHigh | warning | home dashboards p95 | > 1.5 s | 15m |
| RB-07 | NUMO9QueueLagHigh | warning | `numo9_job_queue_lag_seconds` | > 60 s | 5m |
| RB-08 | NUMO9CeleryWorkersDown | critical | `celery_worker_up` summed | = 0 | 3m |
| RB-09 | NUMO9PostgresDown | critical | `pg_up` | = 0 | 1m |
| RB-10 | NUMO9PostgresConnectionsHigh | warning | connections ÷ `max_connections` | > 80 % | 10m |
| RB-11 | NUMO9PostgresReplicaLagHigh | warning | `pg_replication_lag_seconds` | > 60 s | 5m |
| RB-12 | NUMO9DiskSpaceLow | warning | free space on any data filesystem | < 15 % | 10m |
| RB-13 | NUMO9DiskSpaceCritical | critical | free space on any data filesystem | < 5 % | 5m |
| RB-14 | NUMO9RedisMemoryHigh | warning | `redis_memory_used_bytes` ÷ max | > 85 % | 10m |
| RB-15 | NUMO9BackupTooOld | critical | age of the last successful pgBackRest full/diff backup | > 26 h | 10m |
| RB-16 | NUMO9WalArchiveStale | critical | `numo9_pg_archiver_last_archive_age_seconds` (postgres_exporter query) | > 300 s (RPO 5 min) | 5m |
| RB-17 | NUMO9BackupVerificationFailed | critical | nightly verification result / age | result = 0, or last run > 26 h | 10m |
| RB-18 | NUMO9CertificateExpiringSoon | warning | `probe_ssl_earliest_cert_expiry` | < 14 days | 1h |
| RB-19 | NUMO9StripeWebhookFailures | warning | Stripe event failures; oldest unprocessed billing/Connect event | > 3 failures in 15 min, or > 900 s | 5m |
| RB-20 | NUMO9PublicWebhookBacklog | warning | oldest overdue public-API webhook delivery | > 1800 s | 10m |
| RB-21 | NUMO9TaxPaymentProviderErrors | warning | provider-route tax payments in `failed` / `needs_review` | increase > 0 in 1 h | 0m |
| RB-22 | NUMO9ImportFailures | warning | import jobs failed or dead | increase > 0 in 1 h | 0m |
| RB-23 | NUMO9TargetDown | warning | any scrape target `up` | = 0 | 5m |
| RB-24 | NUMO9Watchdog | none | always firing (`vector(1)`) | — (absence = monitoring down) | 0m |
| RB-25 | NUMO9SyntheticGoldenPathFailing | critical | `numo9_synthetic_success` of the golden path | = 0, or no result for 15 min | 10m |
| RB-26 | NUMO9TestAlert | info | `numo9_test_alert_active` (drill switch) | > 0 | 0m |
| RB-27 | NUMO9IntegrityCheckFailed | critical | `numo9_integrity_failures` (nightly integrity run, T-05H-T13) | > 0 | 0m |
| RB-28 | NUMO9MobileCrashFreeLow | warning | `numo9_mobile_crash_free_sessions_ratio` (Sentry release health of the mobile app, Y-04-T24) per release and overall, 1 h and 24 h windows | < 99 % with ≥ 50 sessions, or exporter down / no result for 30 min | 15m |

Thresholds are reviewed after the first 30 days of production traffic and after every incident
post-mortem; a change edits this table, the rule file and the runbook entry in one commit.
