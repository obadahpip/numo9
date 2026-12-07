"""Live check of the platform domain's DNS against the plan (Q-04-T03, T10; plan Q-04-T01).

``check(plan_path, values=…, kinds=…)`` reads ``infra/dns/zone.toml`` (the DNS plan as code), fills
its ``{PLACEHOLDERS}`` from ``values`` and looks every record up with the same resolver as the
sending-domain checks (``dnscheck.resolve``, dnspython). Each record is:

- ``ok`` — published as planned (TXT compared without quote splits and extra spaces; SPF / DMARC
  tag by tag; host names without the trailing dot, case ignored);
- ``missing`` — nothing published at that name and type;
- ``wrong`` — something else is published (``found`` says what);
- ``skipped`` — a placeholder is still unknown (fill it in ``--values``).

``manage.py check_platform_dns`` runs it (``--only mail`` for SPF / DKIM / DMARC / MX, the T03
check after the provider's records go in; ``--only search`` for the verification records). The
deliverability end-to-end check stays ``manage.py dmarc_probe --platform`` (a real message, the
receiver's ``Authentication-Results``).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import dnscheck

PLACEHOLDER = re.compile(r"\{([A-Z0-9_]+)\}")

#: Which records each ``--only`` group covers: (name, type, value) → bool.
GROUPS: dict[str, Callable[[str, str, str], bool]] = {
    "mail": lambda name, kind, value: (
        kind == "MX"
        or name in ("_dmarc", "bounce")
        or name.endswith("._domainkey")
        or (kind == "TXT" and value.startswith("v=spf1"))
    ),
    "search": lambda name, kind, value: (
        value.startswith("google-site-verification=") or value == "verify.bing.com"
    ),
    "web": lambda name, kind, value: (
        kind in ("A", "AAAA", "CAA") or (kind == "CNAME" and value in ("@", "staging"))
    ),
}


@dataclass(frozen=True)
class Result:
    name: str
    type: str
    expected: str
    status: str  # ok / missing / wrong / skipped
    found: tuple[str, ...] = ()


def _fill(text: str, values: Mapping[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def _host(value: str) -> str:
    return value.strip().strip('"').rstrip(".").lower()


def _txt(value: str) -> str:
    """TXT text without the quotes of its character strings (``"a" "b"`` → ``ab``)."""
    return " ".join(re.sub(r'"\s*"', "", value).strip('"').split())


def _tags(value: str) -> dict[str, str]:
    out = {}
    for part in value.split(";"):
        key, _, val = part.strip().partition("=")
        if key:
            out[key.strip().lower()] = val.strip()
    return out


def _same(kind: str, expected: str, found: str, origin: str) -> bool:
    if kind == "TXT":
        want, got = _txt(expected), _txt(found)
        if want.startswith("v=DMARC1"):
            return _tags(want) == _tags(got)
        if want.startswith("v=spf1"):
            return want.split() == got.split()
        return want == got
    if kind == "CNAME":
        want = origin if expected == "@" else expected
        if "." not in want:
            want = f"{want}.{origin}"
        return _host(want) == _host(found)
    if kind == "MX":
        return " ".join(_host(p) for p in expected.split()) == " ".join(
            _host(p) for p in found.split()
        )
    if kind == "CAA":
        return " ".join(expected.split()).lower() == " ".join(found.split()).lower()
    return _host(expected) == _host(found)


def load_plan(path: Path) -> tuple[str, list[dict[str, str]]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    origin = str(data["zone"]["origin"]).rstrip(".")
    return origin, [{k: str(v) for k, v in r.items()} for r in data.get("record", [])]


def check(
    plan: Path,
    *,
    values: Mapping[str, str] | None = None,
    kinds: Iterable[str] = (),
    resolve: dnscheck.Resolve | None = None,
) -> list[Result]:
    origin, records = load_plan(plan)
    values = values or {}
    lookup = resolve or dnscheck.resolve
    groups = [GROUPS[k] for k in kinds]
    results: list[Result] = []
    for record in records:
        name, kind = record["name"], record["type"].upper()
        if groups and not any(group(name, kind, record["value"]) for group in groups):
            continue
        filled_name, expected = _fill(name, values), _fill(record["value"], values)
        if PLACEHOLDER.search(filled_name) or PLACEHOLDER.search(expected):
            results.append(Result(filled_name, kind, expected, "skipped"))
            continue
        fqdn = origin if filled_name == "@" else f"{filled_name}.{origin}"
        found = lookup(fqdn, kind)
        if kind == "TXT":  # several TXT records share a name: match the one of the same kind
            prefix = _txt(expected).split(" ", 1)[0].split("=", 1)[0]
            found = [f for f in found if _txt(f).startswith(prefix)] or found
        if not found:
            results.append(Result(filled_name, kind, expected, "missing"))
        elif any(_same(kind, expected, f, origin) for f in found):
            results.append(Result(filled_name, kind, expected, "ok", tuple(found)))
        else:
            results.append(Result(filled_name, kind, expected, "wrong", tuple(found)))
    return results
