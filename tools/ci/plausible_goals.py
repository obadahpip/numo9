"""plausible_goals — create the funnel goals and the language property in Plausible (Q-04-T09,
X-03-T15).

    PLAUSIBLE_API_KEY=… python tools/ci/plausible_goals.py https://stats.numo9.ca \\
        infra/analytics/goals.json [--dry-run]

Reads the goals file (site domain + custom-event goals) and calls the Plausible Sites API —
``PUT /api/v1/sites/goals`` with ``{"site_id", "goal_type": "event", "event_name"}`` for each
goal and funnel step goal (idempotent: Plausible returns the existing goal), and
``PUT /api/v1/sites/custom-props`` with ``{"site_id", "property"}`` for each custom property
(``locale``, the language dimension every event carries — X-03-T15), so the dashboard can filter
and break down by language. The file's ``funnels`` (each split by ``locale``) are built in
Plausible's Funnels screen — the Sites API has no funnel endpoint
(docs/architecture/website-analytics.md § Language). The key needs the Sites API scope (an owner
creates it under Settings → API keys). ``--dry-run`` prints the requests without sending. Exit 1
when a request fails.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

Send = Callable[[str, dict[str, Any], str], int]


def requests_for(config: dict[str, Any]) -> list[dict[str, Any]]:
    """The goal requests: the goals, then the funnel step goals."""
    site = str(config["site_domain"])
    return [
        {"site_id": site, "goal_type": "event", "event_name": str(goal["event_name"])}
        for goal in [*config["goals"], *config.get("funnel_goals", [])]
    ]


def prop_requests_for(config: dict[str, Any]) -> list[dict[str, Any]]:
    """The custom-property requests (X-03-T15: ``locale``)."""
    site = str(config["site_domain"])
    return [
        {"site_id": site, "property": str(p["property"])} for p in config.get("custom_props", [])
    ]


def send(url: str, body: dict[str, Any], key: str) -> int:
    if not url.startswith("https://"):
        raise ValueError("the Plausible URL must be https")
    request = urllib.request.Request(  # noqa: S310 (https checked)
        url,
        data=json.dumps(body).encode(),
        method="PUT",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            return int(response.status)
    except urllib.error.HTTPError as error:
        return int(error.code)


def main(argv: Sequence[str] | None = None, post: Send = send) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("goals", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(args.goals.read_text(encoding="utf-8"))
    url = f"{args.base.rstrip('/')}/api/v1/sites/goals"
    key = os.environ.get("PLAUSIBLE_API_KEY", "")
    if not args.dry_run and not key:
        print("error: set PLAUSIBLE_API_KEY", file=sys.stderr)
        return 1
    props_url = f"{args.base.rstrip('/')}/api/v1/sites/custom-props"
    failed = 0
    calls = [(url, body, str(body["event_name"])) for body in requests_for(config)]
    calls += [(props_url, body, str(body["property"])) for body in prop_requests_for(config)]
    for target, body, name in calls:
        if args.dry_run:
            print(f"PUT {target} {json.dumps(body)}")
            continue
        status = post(target, body, key)
        ok = 200 <= status < 300
        failed += not ok
        print(f"{'ok' if ok else 'FAILED'} {status} {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
