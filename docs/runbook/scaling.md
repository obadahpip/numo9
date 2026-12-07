# Scaling and performance

Targets (S-06 and the S-04 service-level objectives): report p95 < 3 s on 100,000-line ledgers,
directory search < 300 ms over 2,000 organisations, dashboard < 1.5 s, API p95 < 800 ms, queue
lag < 60 s, error rate < 1 %.

## First look { #diagnose }

1. **Which part is slow?** Monitoring dashboards: API latency by endpoint, workers and queues,
   database (connections, slow queries, replica lag), host (CPU, memory, disk).
2. **One organisation or everyone?** Filter the logs and traces by `org_id`. One heavy
   organisation is usually a report over a very long ledger or a big import.
3. **What changed?** The last deploy, a new feature flag, a bulk action or import running now
   (Console › Jobs).

## Levers, in the order to try them { #levers }

| Symptom | Lever |
|---|---|
| Queue lag growing, workers busy | Add worker processes: `docker compose up -d --scale worker=<n>` (each worker has its own concurrency); heavy queues (`io`, imports) can get dedicated workers |
| API latency high, CPU saturated | More web workers (gunicorn `--workers`) up to 2 × cores + 1; then a larger server type (Hetzner resize: ~2 min downtime, schedule it) |
| Database connections exhausted | PgBouncer pool sizes — [Connection pooling](../operations/pgbouncer.md); never raise `max_connections` blindly |
| Slow reports | Confirm reports read the replica; check the query plan (`EXPLAIN (ANALYZE, BUFFERS)`) for missing partition pruning or index; the K-01 report engine caches finished periods |
| One organisation hammering the API | Per-organisation rate limit (public API and app) already applies; lower its package limit or contact the organisation |
| Disk filling | Logs and old exports first; then volume resize (online on Hetzner Volumes, then `resize2fs`) |

## Capacity check before a big client joins { #capacity }

Run the scale fixture and k6 scenarios on staging (`make perf-*` targets,
`make_scale_practice` / `make_fixture_practice`) with the client's expected organisations and
lines; compare p95 with the targets above and record the result in the release notes.

Changes to server size, worker counts or pool sizes are production changes: they need the
project lead's go-ahead and are recorded in the change log.
