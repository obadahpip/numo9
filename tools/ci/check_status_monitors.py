"""check_status_monitors — the status page watches every public host (Q-04-T12).

    python tools/ci/check_status_monitors.py infra/status/monitors.toml infra/dns/zone.toml

Every host the DNS plan serves (staging and the status page itself excepted) has a monitor with
a path starting with ``/`` and an expected HTTP status; monitor names are unique. Exit 1 on a gap.
"""

from __future__ import annotations

import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_dns_plan import load  # noqa: E402

EXCEPT = {"status", "staging"}


def problems(monitors: list[dict[str, object]], zone_path: Path) -> list[str]:
    zone = load(zone_path)
    hosts = {
        r.name
        for r in zone.records
        if (r.type in ("A", "AAAA") or (r.type == "CNAME" and r.value == "@"))
        and r.name not in EXCEPT
        and not r.name.startswith("*")
    }
    found: list[str] = []
    watched = {str(m.get("host")) for m in monitors}
    for host in sorted(hosts - watched):
        found.append(f"no monitor for {host}")
    names = [str(m.get("name")) for m in monitors]
    for name in {n for n in names if names.count(n) > 1}:
        found.append(f"monitor name {name!r} used twice")
    for monitor in monitors:
        if not str(monitor.get("path", "")).startswith("/"):
            found.append(f"{monitor.get('name')}: path must start with /")
        if not isinstance(monitor.get("expect"), int):
            found.append(f"{monitor.get('name')}: expected HTTP status missing")
    return found


def main(argv: Sequence[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    monitors = tomllib.loads(Path(args[0]).read_text(encoding="utf-8")).get("monitor", [])
    found = problems(monitors, Path(args[1]))
    for problem in found:
        print(f"error: {problem}", file=sys.stderr)
    print(f"check_status_monitors: {len(monitors)} monitors, {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
