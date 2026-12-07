# Responding to alerts

Every alert names its metric, threshold, duration and a runbook entry (RB-NN). The per-rule
entries are maintained with the alert rules (S-04 alert catalogue); this chapter gives the
procedure common to all alerts and the first steps per **alert class**, so an alert without a
detailed entry still has a starting point. CI (`tools/docs/check_runbook_links.py`) fails when an
alert rule has no runbook link or links to a page or anchor that does not exist.

## Common procedure { #procedure }

1. Acknowledge the alert (so the team knows someone has it).
2. Open the dashboard panel in the alert; confirm it is real (not a scrape gap or the monitoring
   itself — the dead-man's-switch alert means the monitoring is down).
3. Decide severity ([Incident response](incident-response.md#severity)); SEV-1/2 → open an incident.
4. Follow the first steps below, then the rule's RB entry.
5. When resolved, note cause and action in the alert's thread; tune the rule if it was noise.

## First steps per alert class { #classes }

| Class | First steps |
|---|---|
| Availability (health check, synthetic golden path) | `docker compose ps` on the host; Caddy and backend logs; last deploy? → roll back; host down → Hetzner console |
| Error rate | Sentry: top new issue and release tag; one endpoint or all? Last deploy or flag change → revert it |
| Latency | Slow endpoint in traces; database slow queries; [Scaling](scaling.md) levers |
| Queue lag / workers | Worker containers up? A stuck long job (Console › Jobs)? Scale workers; never purge a queue holding payments or emails without the lead |
| Database (connections, replica lag, disk) | PgBouncer pools ([PgBouncer](../operations/pgbouncer.md)); long transactions (`pg_stat_activity`); disk: WAL archiving stuck? → [Backups and restore](backup-restore.md) |
| Redis memory | Eviction or a flood of cache keys; restart only after checking Celery queues are not in Redis memory pressure |
| Backup age / verification | [Backups and restore](backup-restore.md#backup-failed) |
| Certificate expiry | Caddy renews automatically; check Caddy logs for ACME errors and DNS (CAA, A records) |
| Stripe webhook failures | [Stripe webhook replay](stripe-webhook-replay.md) |
| Tax-payment provider errors | [Tax-payment provider outage](tax-provider-outage.md) |
| Import failures | The batch in Settings › Data › Import history; job error in Console › Jobs; an import can be undone until finalised — never edit imported rows in the database |
| Public API webhooks backlog | [Webhook backlog](../operations/webhook-backlog.md) |
