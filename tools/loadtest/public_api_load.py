"""Load test of the public API (W-01-T36): mixed reads for one organisation at a fixed rate.

    python tools/loadtest/public_api_load.py --base http://127.0.0.1:8000 --key n9_live_… \
        --rps 50 --duration 60 --json result.json

An open-model load generator (requests are started on schedule whatever the latency, like k6's
constant-arrival-rate executor): ``--rps`` requests per second spread over a thread pool, each
picking the next operation of the mix (credential, organisation, contacts, invoices, accounts,
tax codes, items, bills, payments — list pages and details). Prints and optionally writes the
achieved rate, error count by status, and latency percentiles (p50 / p95 / p99 / max). Exit code 1
when p95 ≥ ``--p95-ms`` (default 300) or more than 1 % errors — the plan's target.

k6 is the tool the plan names (``tools/loadtest/public_api.k6.js`` is the equivalent script for
staging); this Python generator runs where k6 isn't installed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

MIX = [
    "/api/public/v1/credential",
    "/api/public/v1/organisation",
    "/api/public/v1/contacts?limit=50",
    "/api/public/v1/invoices?limit=50",
    "/api/public/v1/accounts?limit=100",
    "/api/public/v1/tax-codes",
    "/api/public/v1/items?limit=50",
    "/api/public/v1/bills?limit=50",
    "/api/public/v1/payments?limit=50",
    "detail:/api/public/v1/contacts",
    "detail:/api/public/v1/invoices",
]


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * len(ordered) + 0.5) - 1))
    return ordered[index]


def first_ids(session: requests.Session, base: str) -> dict[str, str]:
    ids = {}
    for collection in ("/api/public/v1/contacts", "/api/public/v1/invoices"):
        page = session.get(f"{base}{collection}?limit=1", timeout=10).json()
        if page.get("data"):
            ids[collection] = page["data"][0]["id"]
    return ids


def run(base: str, key: str, rps: float, duration: float, workers: int) -> dict[str, Any]:
    local = threading.local()

    def session() -> requests.Session:
        if not hasattr(local, "s"):
            local.s = requests.Session()
            local.s.headers["Authorization"] = f"Bearer {key}"
        return local.s

    warm = requests.Session()
    warm.headers["Authorization"] = f"Bearer {key}"
    ids = first_ids(warm, base)
    mix = [m for m in MIX if not m.startswith("detail:") or m[7:] in ids]
    latencies: list[float] = []
    statuses: Counter[str] = Counter()
    lock = threading.Lock()

    def call(path: str) -> None:
        url = f"{base}{path}"
        if path.startswith("detail:"):
            url = f"{base}{path[7:]}/{ids[path[7:]]}"
        started = time.perf_counter()
        try:
            status = str(session().get(url, timeout=10).status_code)
        except requests.RequestException as error:
            status = type(error).__name__
        elapsed = (time.perf_counter() - started) * 1000
        with lock:
            latencies.append(elapsed)
            statuses[status] += 1

    total = int(rps * duration)
    began = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for n in range(total):
            due = began + n / rps
            delay = due - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            pool.submit(call, mix[n % len(mix)])
    wall = time.perf_counter() - began
    ok = sum(c for s, c in statuses.items() if s.startswith("2"))
    return {
        "target_rps": rps,
        "achieved_rps": round(len(latencies) / wall, 1),
        "requests": len(latencies),
        "statuses": dict(statuses),
        "error_rate": round(1 - ok / max(1, len(latencies)), 4),
        "p50_ms": round(percentile(latencies, 50), 1),
        "p95_ms": round(percentile(latencies, 95), 1),
        "p99_ms": round(percentile(latencies, 99), 1),
        "max_ms": round(max(latencies, default=0), 1),
        "mean_ms": round(statistics.fmean(latencies), 1) if latencies else 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--rps", type=float, default=50)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--workers", type=int, default=64)
    parser.add_argument("--p95-ms", type=float, default=300)
    parser.add_argument("--json")
    args = parser.parse_args()
    result = run(args.base.rstrip("/"), args.key, args.rps, args.duration, args.workers)
    text = json.dumps(result, indent=2)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return 0 if result["p95_ms"] < args.p95_ms and result["error_rate"] <= 0.01 else 1


if __name__ == "__main__":
    sys.exit(main())
