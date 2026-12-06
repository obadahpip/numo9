"""Webhook delivery throughput (W-01-T36): events/s through fan-out + signed delivery.

Run from ``backend/`` with Django settings and a migrated database (it writes a throw-away
organisation and its events there):

    python ../tools/loadtest/webhook_throughput.py --events 2000 --endpoints 10 --workers 4

A local threaded HTTP sink stands in for consumers (it verifies each signature with the
published algorithm and answers 200). The delivery code is the production code
(``numo9.public_api.delivery``: fan_out, deliver_endpoint with the endpoint row lock, HMAC
signing, the requests transport); only the destination address is redirected to the sink (the
endpoints keep their https:// URLs, as the database requires). ``--workers`` processes play the
Celery workers (forked, like a prefork Celery pool), each delivering whole endpoints (one request
in flight per endpoint, ADR-0019); the sink runs in its own process.
Prints events published/s, fan-out deliveries/s and delivered events/s; exit 1 below
``--target`` (100/s).
"""

from __future__ import annotations

import argparse
import http.server
import json
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "numo9.settings.dev")

import django  # noqa: E402

django.setup()

from django.db import connection, transaction  # noqa: E402
from django.test import override_settings  # noqa: E402

from numo9.public_api import delivery  # noqa: E402
from numo9.public_api.events import publish  # noqa: E402
from numo9.public_api.models import WebhookDelivery  # noqa: E402
from numo9.public_api.webhooks import create_endpoint  # noqa: E402
from numo9.tenancy.context import org_context  # noqa: E402
from numo9.tenancy.models import Organisation  # noqa: E402

SECRETS: dict[str, str] = {}
OK = multiprocessing.Value("i", 0)
BAD = multiprocessing.Value("i", 0)
SINK = {"url": ""}


class Sink(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"]))
        secret = SECRETS[self.headers["X-Endpoint"]]
        good = delivery.verify(self.headers["Numo9-Signature"], body, secret)
        counter = OK if good else BAD
        with counter.get_lock():
            counter.value += 1
        self.send_response(200 if good else 400)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args: object) -> None:
        return


def to_sink(url: str, body: bytes, headers: dict[str, str], timeout: float) -> delivery.Outcome:
    return delivery.http_transport(SINK["url"], body, {**headers, "X-Endpoint": url}, timeout)


def work(job: tuple[int, int]) -> int:
    org_pk, endpoint_pk = job
    try:
        organisation = Organisation.objects.get(pk=org_pk)
        with override_settings(NUMO9_WEBHOOKS_ALLOW_PRIVATE=True), org_context(organisation):
            return delivery.deliver_endpoint(endpoint_pk, limit=10**6)
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=2000)
    parser.add_argument("--endpoints", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--target", type=float, default=100)
    args = parser.parse_args()

    org = Organisation.objects.create(name=f"Webhook load {time.time():.0f}")
    endpoints = []
    for n in range(args.endpoints):
        endpoint = create_endpoint(
            org, url=f"https://consumer-{n}.example.com/hook", events=["contact.updated"]
        )
        SECRETS[endpoint.url] = endpoint.secret
        endpoints.append(endpoint)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Sink)
    SINK["url"] = f"http://127.0.0.1:{server.server_address[1]}/hook"
    sink_process = multiprocessing.Process(target=server.serve_forever, daemon=True)
    sink_process.start()
    server.socket.close()  # the sink process owns its copy of the socket
    delivery.TRANSPORT[:] = [to_sink]

    started = time.perf_counter()
    with org_context(org), transaction.atomic():
        for n in range(args.events):
            publish(
                org,
                "contact.updated",
                key=f"load:{org.pk}:{n}",
                aggregate=("contacts.contact", str(n)),
                payload={
                    "contact": str(n),
                    "display_name": f"Load {n}",
                    "external_id": "",
                    "roles": ["customer"],
                    "change": "updated",
                    "changed": ["email"],
                },
            )
    published = time.perf_counter() - started

    started = time.perf_counter()
    created = 0
    while True:
        made = delivery.fan_out(limit=1000)
        created += made
        if not made:
            break
    fanned = time.perf_counter() - started

    connection.close()  # each forked worker opens its own connection
    started = time.perf_counter()
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(args.workers, mp_context=context) as pool:
        sent = sum(pool.map(work, [(org.pk, e.pk) for e in endpoints]))
    delivering = time.perf_counter() - started
    with org_context(org):
        succeeded = WebhookDelivery.objects.filter(
            endpoint__in=endpoints, status="succeeded"
        ).count()
    result = {
        "events": args.events,
        "endpoints": args.endpoints,
        "workers": args.workers,
        "publish_events_per_s": round(args.events / published, 1),
        "fan_out_deliveries_per_s": round(created / fanned, 1) if fanned else None,
        "deliveries": created,
        "attempts": sent,
        "succeeded": succeeded,
        "signatures_verified": OK.value,
        "signatures_bad": BAD.value,
        "delivery_seconds": round(delivering, 2),
        "delivered_per_s": round(succeeded / delivering, 1) if delivering else None,
        # events/s end to end for a consumer subscribed on every endpoint
        "events_per_s_per_endpoint": round(succeeded / args.endpoints / delivering, 1),
    }
    print(json.dumps(result, indent=2))
    sink_process.terminate()
    return 0 if result["delivered_per_s"] and result["delivered_per_s"] >= args.target else 1


if __name__ == "__main__":
    sys.exit(main())
