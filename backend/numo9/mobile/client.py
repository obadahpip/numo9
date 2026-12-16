"""The app's ``X-Client`` header and version numbers (Y-01-T15, T33).

The app sends ``X-Client: numo9-mobile/<version> (<ios|android>)`` on every call, e.g.
``numo9-mobile/1.0.0 (ios)``. ``parse_client`` reads it; ``version_key`` orders versions
numerically (``1.10.0`` > ``1.9.3``; a pre-release suffix such as ``-beta.1`` is ignored).
"""

from __future__ import annotations

import re

HEADER = "X-Client"
VERSION_RE = re.compile(r"^\d{1,4}(\.\d{1,4}){0,3}([-+][0-9A-Za-z.-]{1,32})?$")
CLIENT_RE = re.compile(
    r"^numo9-mobile/(?P<version>\d{1,4}(?:\.\d{1,4}){0,3}(?:[-+][0-9A-Za-z.-]{1,32})?)"
    r"\s+\((?P<platform>ios|android)\)$",
    re.IGNORECASE,
)


def parse_client(value: str | None) -> dict[str, str] | None:
    """``{"platform", "app_version"}`` of a well-formed ``X-Client`` value, else None."""
    match = CLIENT_RE.match((value or "").strip())
    if match is None:
        return None
    return {"platform": match["platform"].lower(), "app_version": match["version"]}


def version_key(version: str) -> tuple[int, int, int, int]:
    numbers = re.split(r"[-+]", version.strip(), maxsplit=1)[0].split(".")
    parts = [int(n) for n in numbers if n.isdigit()][:4]
    padded = (parts + [0, 0, 0, 0])[:4]
    return padded[0], padded[1], padded[2], padded[3]


def is_older(version: str, than: str) -> bool:
    return bool(than) and version_key(version) < version_key(than)
