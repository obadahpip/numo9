# Webhooks — receiving Numo9 events

Numo9 sends **signed HTTPS POST requests** to the endpoints an organisation adds in
Settings › Developers › Webhooks. Delivery is **at least once**: the same event can reach you more
than once (a retry after a timeout, a person pressing *Redeliver*, an endpoint re-enabled). Every
copy of an event carries the **same event id**, so a correct consumer is idempotent.
Decision record: [ADR-0019](../adr/0019-public-api-versioning-and-webhooks.md).

## What a delivery looks like

```http
POST /numo9/webhooks HTTP/1.1
Content-Type: application/json
User-Agent: Numo9-Webhooks/1
Numo9-Event-Id: 3f1c9a52-7d0e-4c43-9b8e-2f6a1e0d5b71
Numo9-Event-Type: invoice.revised
Numo9-Delivery-Attempt: 2
Numo9-Signature: t=1793718000,v1=5d2c…e9

{"api_version":"1","created":"2026-11-02T15:00:00Z","data":{…},"id":"3f1c9a52-…","organisation":{"id":"…"},"type":"invoice.revised"}
```

- `id` (= `Numo9-Event-Id`) — the event's id: **the same on every retry and redelivery**.
- `Numo9-Delivery-Attempt` — 1, 2, 3 … (information only; never deduplicate on it).
- Answer any **2xx within 10 seconds**; do the work afterwards (a queue). Anything else — another
  status, a timeout, a refused connection — is retried after 1 min, 5 min, 30 min, 2 h, 6 h, 12 h
  and then every 12 h, up to 72 hours after the event. An endpoint failing for 3 days is disabled
  and the organisation's owners and admins are notified.

## The consumer contract (do all four)

1. **Verify the signature** on the *raw* body, before parsing it:
   `v1 = hex(HMAC-SHA256(secret, "<t>.<raw body>"))`, compared in constant time with every `v1=`
   value of `Numo9-Signature` (during a secret rotation there are two for 24 hours — accept the
   request if either matches your secret).
2. **Refuse old timestamps**: reject when `|now − t| > 300` seconds (replay protection: a captured
   request can't be replayed later).
3. **Deduplicate on the event id**: store processed ids (at least 72 hours, longer is fine); when
   an id was already processed, answer `200` and do nothing.
4. **Acknowledge fast** (2xx within 10 s), process asynchronously, and tolerate events arriving
   out of order — use the `created` time and the record's own state (e.g. fetch the invoice
   through the API) rather than the order of arrival.

## Reference consumer (Python)

```python
import hashlib, hmac, json, time

SECRET = "whsec_…"          # from Settings › Developers › Webhooks
processed: set[str] = set()  # use a table or Redis with a 72 h+ expiry in production


def verify(header: str, body: bytes, secret: str, tolerance: int = 300) -> bool:
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((int(v) for k, v in parts if k == "t" and v.isdigit()), None)
    signatures = [v for k, v in parts if k == "v1"]
    if stamp is None or not signatures or abs(time.time() - stamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)


def handle(headers: dict[str, str], raw_body: bytes) -> int:
    if not verify(headers.get("Numo9-Signature", ""), raw_body, SECRET):
        return 400
    event = json.loads(raw_body)
    if event["id"] in processed:
        return 200                      # a retry or a redelivery: already done
    processed.add(event["id"])
    enqueue(event)                      # your work, outside the request
    return 200
```

Numo9's own test suite runs this exact pattern against our deliveries and redeliveries
(`backend/tests/test_public_api_webhook_replay.py`): a redelivered event is applied once, and a
captured request replayed an hour later is refused.

## Redelivery from Numo9

*Redeliver* in the delivery log sends the event again **now** with the **same event id** and a
higher attempt number; re-enabling a disabled endpoint resends every event of the last 72 hours it
did not receive, again with their original ids. Both are safe for a consumer that follows the
contract above.
