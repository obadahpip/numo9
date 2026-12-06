# Runbook — webhook backlog

Outgoing webhooks of the public API (W-01, [ADR-0019](../adr/0019-public-api-versioning-and-webhooks.md),
[engineering guide](../api/index.md)) are delivered by the Celery beat job
`numo9.public_api.webhooks`, every minute: it **fans out** committed outbox events
(`jobs_outboxevent` rows of the catalogue types with `dispatched_at` empty) into one
`WebhookDelivery` per subscribed endpoint, then **sends** what is due, oldest event first, one
request in flight per endpoint, retrying failures after 1 min, 5 min, 30 min, 2 h, 6 h, 12 h and
then every 12 h until 72 hours after the event. A backlog means events wait longer than that
schedule says.

## 1. See it

```bash
docker compose exec backend python manage.py webhook_backlog            # human-readable
docker compose exec backend python manage.py webhook_backlog --json     # for scripts
docker compose exec backend python manage.py webhook_backlog --org <organisation id>
```

The first line counts events **not fanned out** (and the age of the oldest); then one line per
endpoint with scheduled deliveries: `scheduled`, `overdue` (due now or earlier), the age of the
oldest overdue delivery, `failures` and `failing_since`. Exit code 2 when anything is older than
`--alert-minutes` (default 30) — use it as the monitoring check.

Also look at: the job dashboard (A-08) for `numo9.public_api.webhooks` runs (duration, errors),
Celery worker logs (`public_api` logger), and the organisation's Settings › Developers ›
Webhooks › delivery log (status code, latency, response excerpt per attempt).

## 2. Decide which backlog it is

| What `webhook_backlog` shows | Likely cause | Go to |
|---|---|---|
| `outbox: N events not fanned out`, growing, endpoints mostly empty | beat or worker not running, or the job failing | 3a |
| One endpoint with a large `overdue`, `failures` climbing | that consumer is down, slow (> 10 s) or answering errors | 3b |
| Many endpoints overdue, few failures | workers too few for the event rate (a bulk import, month-end) | 3c |
| Deliveries `abandoned` with "Endpoint disabled." | the endpoint was auto-disabled after 3 days | 3d |

## 3. Act

### 3a. Nothing is fanned out

1. Is beat running and scheduling the job? (`docker compose ps`, beat logs: `numo9.public_api.webhooks`
   every minute). Is a worker consuming the `default` queue?
2. Run one pass by hand and read the error, if any:

        docker compose exec backend python manage.py shell -c \
          "from numo9.public_api.delivery import relay; print(relay())"

3. Fix the cause (database, Redis, a code error in a producer's payload), redeploy. The outbox
   keeps every committed event: nothing is lost, the next passes catch up oldest first.

### 3b. One consumer is failing

- Read its delivery log: `401/403` (their verification rejects us — secret rotated on their side
  but not ours, or clock skew > 5 min), `404/410` (URL changed), `5xx` / timeout (their outage or
  slow handler — they must answer 2xx within 10 s and process asynchronously).
- Tell the organisation's admins (their integration, their data). Retries continue on their own;
  after **3 days** of continuous failures the endpoint is **disabled automatically** and owners /
  admins get the "Webhook endpoint disabled" notification.
- A consumer that floods errors can be disabled early from Settings › Developers (or
  `health.disable(endpoint, reason)` in a shell) — its scheduled deliveries are abandoned, other
  endpoints are unaffected (one request in flight per endpoint isolates them).

### 3c. Throughput, not failures

- Add Celery worker processes on the `default` queue (deliveries are independent per endpoint;
  each worker takes whole endpoints, the row lock keeps one request in flight per endpoint).
- Each attempt costs ≈ 6 queries plus the HTTP round trip; measure with
  `tools/loadtest/webhook_throughput.py` on staging before and after.
- Don't delete deliveries to "catch up": consumers rely on at-least-once delivery.

### 3d. Re-enable a disabled endpoint

When the consumer is fixed: Settings › Developers › Webhooks › **Re-enable (resends the last 72
hours)**, or `health.enable(endpoint)`. Every subscribed event of the last 72 hours the endpoint
never received successfully is scheduled again with its **original event id** — safe for consumers
that deduplicate (the documented contract). Older events are not resent; the organisation can
read the current state through the API.

## 4. Never

- Never mark outbox events dispatched or deliveries succeeded by hand.
- Never send a consumer a new event id for an old event (they would process it twice).
- Never paste a signing secret or an API key into a ticket or a log; rotate it if it leaked
  (Settings › Developers › Rotate secret; revoke the key).

## 5. After the incident

Record the timeline, the oldest delay and the cause; if workers were the bottleneck, raise the
worker count in the deployment and note the event rate that saturated it.
