# Alert runbook (RB-01 … RB-27)

One entry per alert rule of `infra/monitoring/prometheus/rules/numo9.yml` — the alert catalogue
of [SLOs and alert catalogue](slo.md#3-alert-catalogue). Every notification links here
(`runbook_url`, anchor `#rb-nn`); CI fails when a rule has no entry (S-04-T14,
`tools/ci/check_alert_runbooks.py`).

> **Status:** stub entries written with S-04 so the alert ↔ runbook check passes. They are
> expanded into the full operations runbook by T-04-T12 (deploy/rollback, incident response,
> backup/restore) and after the S-04-T13 drill. Keep the heading anchors stable: alerts link to
> them.

Each entry: **Means** (what fired), **Check** (first look, in order), **Act** (what to do), and
where needed **Escalate**. Tools: Grafana (dashboards `numo9-*`, Explore for Loki and Tempo),
the console's **Operations › Monitoring** page, `docker compose` on the app server, the
[operations runbook](runbook.md) for Stripe and tax-payment incidents.

## RB-01 · NUMO9ApiDown { #rb-01 }

- **Means:** the `/healthz` probe failed for 2 minutes — users can't reach Numo9.
- **Check:** `docker compose ps` (backend healthy?); Caddy logs; backend logs in Loki
  `{service="backend"} | level="error"`; host up (SSH)? Postgres and Redis up (RB-09, RB-14)?
- **Act:** restart the failing container (`docker compose up -d backend`); if a deploy just went
  out, roll back to the previous tag (`infra/deploy/deploy.sh <previous tag>`).
- **Escalate:** not back within 15 minutes → platform owner; post on the status page.

## RB-02 · NUMO9AvailabilityBudgetBurn { #rb-02 }

- **Means:** 5xx ratio over 1 h and 5 min is above 14.4× the 0.5 % budget — at this rate the
  monthly availability budget is gone in about two days.
- **Check:** Grafana `numo9-api` › "Views returning 5xx" and "Unhandled exceptions"; Sentry
  (`release:<current tag>`) for the new error; recent deploys.
- **Act:** roll back a bad release; otherwise fix forward or disable the failing feature flag.
  Error-budget policy (slo.md §1) applies.

## RB-03 · NUMO9ErrorRateHigh { #rb-03 }

- **Means:** more than 1 % of API requests answered 5xx for 10 minutes (SLO-6).
- **Check:** as RB-02: which views, which exception, since which release.
- **Act:** fix, roll back or flag off; open an incident note if it lasts over 30 minutes.

## RB-04 · NUMO9ApiLatencyHigh { #rb-04 }

- **Means:** API p95 above 800 ms for 10 minutes (SLO-2).
- **Check:** `numo9-api` › slowest views; `numo9-database` (connections, TPS); host CPU and memory
  (`node_*`); a heavy job running (`numo9-workers`)?
- **Act:** find the slow view's query (Tempo trace, `EXPLAIN ANALYZE`); scale workers down if they
  starve the API; add the index or cache in a fix release.

## RB-05 · NUMO9ReportLatencyHigh { #rb-05 }

- **Means:** report runs p95 above 3 s for 15 minutes (SLO-3).
- **Check:** Tempo: `{ name = "report.run" }` slowest traces (`numo9.report`,
  `numo9.report.cache_hit`); replica lag (RB-11); one organisation with a very large ledger?
- **Act:** [scale degradation](backup-runbook.md#scale-degradation); warm or fix the report
  cache; tune the query.

## RB-06 · NUMO9DashboardLatencyHigh { #rb-06 }

- **Means:** organisation / practice home p95 above 1.5 s for 15 minutes (SLO-4).
- **Check:** which dashboard view; widget queries in the trace; practice with many organisations?
- **Act:** as RB-04/RB-05.

## RB-07 · NUMO9QueueLagHigh { #rb-07 }

- **Means:** a job has waited more than 60 s to start in a queue (SLO-5).
- **Check:** console **Jobs** (queued per queue); `numo9-workers` (workers up, broker length,
  runtime p95); a long job blocking the queue?
- **Act:** restart a stuck worker; add worker concurrency for that queue; dead-letter a poison job
  from the console (A-08).

## RB-08 · NUMO9CeleryWorkersDown { #rb-08 }

- **Means:** no Celery worker has reported for 3 minutes: imports, exports, emails, webhooks stop.
- **Check:** `docker compose ps worker beat`; worker logs (Loki `{service="worker"}`); Redis up?
- **Act:** `docker compose up -d worker beat`; if it crashes at start, roll back the release.

## RB-09 · NUMO9PostgresDown { #rb-09 }

- **Means:** postgres_exporter can't connect to the primary.
- **Check:** `docker compose ps postgres`; Postgres logs; disk full (RB-13)? Volume attached
  (Hetzner console)?
- **Act:** start Postgres; never delete WAL by hand. Data loss suspected →
  [full restore](backup-runbook.md#full-restore) to a **new** instance, never over production.
- **Escalate:** immediately to the platform owner.

## RB-10 · NUMO9PostgresConnectionsHigh { #rb-10 }

- **Means:** connections above 80 % of `max_connections` for 10 minutes.
- **Check:** `pg_stat_activity` by state (idle in transaction?); PgBouncer pools
  ([PgBouncer](pgbouncer.md)); a job holding connections?
- **Act:** terminate idle-in-transaction sessions older than 10 minutes; fix the leak; raise pool
  sizes only with the PgBouncer runbook.

## RB-11 · NUMO9PostgresReplicaLagHigh { #rb-11 }

- **Means:** the read replica is more than 60 s behind; reports read from it are stale.
- **Check:** replica load and I/O; network; long queries on the replica holding replay.
- **Act:** cancel the long replica queries; if lag keeps growing, point reports at the primary
  (unset `DATABASE_REPLICA_URL` and redeploy) until it catches up.

## RB-12 · NUMO9DiskSpaceLow { #rb-12 }

- **Means:** under 15 % free on a data filesystem for 10 minutes.
- **Check:** `df -h`; `docker system df`; Postgres volume growth; Loki / Prometheus retention.
- **Act:** prune old images (`docker image prune`); check WAL archiving isn't stuck (RB-16, WAL
  piles up when archiving fails); grow the Hetzner volume.

## RB-13 · NUMO9DiskSpaceCritical { #rb-13 }

- **Means:** under 5 % free — Postgres stops when the disk is full.
- **Check:** as RB-12.
- **Act:** free space now (old images, logs), then grow the volume.
- **Escalate:** platform owner if the database volume is the one filling.

## RB-14 · NUMO9RedisMemoryHigh { #rb-14 }

- **Means:** Redis above 85 % of `maxmemory` (broker, cache, rate limits).
- **Check:** `redis-cli info memory`; key counts by prefix; a queue backing up (RB-07)?
- **Act:** clear the cache prefix (`numo9:` cache keys only, never queues); raise `maxmemory`.

## RB-15 · NUMO9BackupTooOld { #rb-15 }

- **Means:** no successful pgBackRest full/differential backup for 26 hours (or none recorded).
- **Check:** backup job logs; `pgbackrest info`; Object Storage reachable and credentials valid;
  the textfile metric written?
- **Act:** run the backup by hand; fix the cause. Details:
  [backup failure](backup-runbook.md#backup-failure).

## RB-16 · NUMO9WalArchiveStale { #rb-16 }

- **Means:** no WAL segment archived for 5 minutes, or archive attempts failing — the RPO of
  5 minutes is at risk.
- **Check:** Postgres log `archive command failed`; `pgbackrest check`; bucket reachable.
- **Act:** fix the archive target; WAL accumulates locally until then (watch RB-12). Details:
  [backup failure](backup-runbook.md#backup-failure) step 3.

## RB-17 · NUMO9BackupVerificationFailed { #rb-17 }

- **Means:** the nightly restore-and-check of the latest backup failed or didn't run.
- **Check:** verification job log (which step: check, restore, row counts, checksums).
- **Act:** rerun; a backup that can't be restored is not a backup — take a new full backup once
  the cause is fixed. Details: [backup failure](backup-runbook.md#backup-failure).

## RB-18 · NUMO9CertificateExpiringSoon { #rb-18 }

- **Means:** a public certificate expires in under 14 days — Caddy's automatic renewal failed.
- **Check:** Caddy logs (ACME errors); DNS still points at the server; port 80 reachable.
- **Act:** fix DNS / firewall; restart Caddy to retry.

## RB-19 · NUMO9StripeWebhookFailures { #rb-19 }

- **Means:** Stripe events failing, or billing / Connect events waiting more than 15 minutes.
- **Act:** follow the [Stripe billing](runbook.md#stripe-billing-incidents-u-04-t17) and
  [online payments](runbook.md#stripe-webhook-failures-online-payments-p-01-t20) sections.

## RB-20 · NUMO9PublicWebhookBacklog { #rb-20 }

- **Means:** outgoing public-API webhook deliveries overdue by more than 30 minutes.
- **Act:** [Webhook backlog runbook](webhook-backlog.md).

## RB-21 · NUMO9TaxPaymentProviderErrors { #rb-21 }

- **Means:** a provider-route tax payment failed or needs review in the last hour.
- **Act:** [tax-payment provider incidents](runbook.md#tax-payment-provider-incidents-p-06);
  check the due date — the assisted route is always available.

## RB-22 · NUMO9ImportFailures { #rb-22 }

- **Means:** an import job failed or was dead-lettered in the last hour.
- **Check:** console **Jobs** (error code); Grafana `numo9-imports` › import job logs; the
  organisation's import run report.
- **Act:** data problem → tell the user what to fix; code problem → fix and retry the job.

## RB-23 · NUMO9TargetDown { #rb-23 }

- **Means:** Prometheus can't scrape a target for 5 minutes — that part of the system is blind.
- **Check:** Prometheus › Status › Targets (error text); the exporter container; the metrics
  token (`/metrics/*` answer 404 with a wrong token).
- **Act:** restart the exporter; fix the token secret.

## RB-24 · NUMO9Watchdog { #rb-24 }

- **Means:** always firing by design (dead-man's switch). It is never routed to people: it pings
  the heartbeat service every minute.
- **If the heartbeat service alerts** (pings stopped): Prometheus, Alertmanager or the whole
  server is down — check them first; until fixed, no other alert can reach you.

## RB-25 · NUMO9SyntheticGoldenPathFailing { #rb-25 }

- **Means:** the scripted journey (sign in → dashboard → trial balance) failed for 10 minutes, or
  stopped running.
- **Check:** the Playwright report and trace of the last run; can you sign in yourself? Timer
  running (`systemctl status numo9-synthetic.timer`)?
- **Act:** treat as RB-01 if users are affected; a smoke-user problem (password, lock) → fix the
  smoke account.

## RB-26 · NUMO9TestAlert { #rb-26 }

- **Means:** raised on purpose from `/ops/test-alert` during an alert drill (S-04-T13).
- **Act:** record the time it was received in the drill report; nothing else. It clears itself
  when the drill switch expires.

## RB-27 · NUMO9IntegrityCheckFailed { #rb-27 }

- **Means:** the nightly integrity run (T-05H-T13) found an organisation where a ledger invariant
  doesn't hold: a book's trial balance isn't 0.00, AR/AP control ≠ the aging sub-ledger, AR ≠ the
  open current invoice revisions, inventory GL ≠ valuation, a loan account ≠ its schedule, Stripe
  Clearing ≠ the Stripe balance, or a tax payment's status ≠ the provider's. `error` means the
  check itself could not run (e.g. Stripe unreachable).
- **Check:** Console › Support › *Nightly integrity* (organisation, check, difference, details);
  the module's own tie-out (`manage.py tieout_books`, `ledger_check`, `tieout_inventory`,
  `tieout_loans`, `reconcile_stripe_clearing`).
- **Act:** treat as **Sev-1** (data integrity) in hypercare: open a ticket, find the journal, and
  correct only with `manage.py data_fix <ticket> --org <id>` (reversal or adjusting journal).
  Re-run `python manage.py integrity_check --org <id>` to confirm.

## RB-28 · NUMO9MobileCrashFreeLow { #rb-28 }

- **Means:** crash-free sessions of the Numo9 app fell below 99 % (the hypercare target, Phase 7
  Y-04) for one release or for all releases, in the last hour or day, with at least 50 sessions —
  or the release-health exporter (`infra/monitoring/mobile/sentry_release_health.py`) cannot read
  Sentry or has not run for 30 minutes. The `release` label names the release
  (`ca.numo9.app@<version>+<build>`, or `all`).
- **Check:** Grafana › *Numo9 — Mobile release health* (crash-free by release, adoption, ANR,
  app start); Sentry › Releases › the release › new issues since it shipped; was an OTA update
  published recently (release log, EAS dashboard)? Exporter: `systemctl status
  numo9-mobile-health.timer`, `journalctl -u numo9-mobile-health` (token expired, Sentry down).
- **Act:** a crash introduced by an **OTA update** → roll it back now
  ([OTA rollback](../mobile/release-runbook.md#ota-updates)); a crash in a **store build** → fix,
  then a JS-only fix ships as an OTA update at 10 %, a native fix as a patch release; on Google
  Play, halt the staged rollout (Play Console › Release › Halt rollout) while the share is below
  100 %. Open a hypercare ticket (Sev-2, or Sev-1 if sign-in or capture is broken). Exporter
  problem → renew `SENTRY_AUTH_TOKEN_FILE` or wait for Sentry's status page.
- **Drill (staging):** stop the timer (`systemctl stop numo9-mobile-health.timer`), then
  `python3 infra/monitoring/mobile/sentry_release_health.py --fixture
  infra/monitoring/mobile/fixtures/crash-spike` writes a 96.2 % crash-free hour; the alert fires
  after 15 minutes. Re-run with `fixtures/healthy` and restart the timer to resolve it.
