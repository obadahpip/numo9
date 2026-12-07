"""check_dns_plan — validate the Numo9 DNS plan (infra/dns/zone.toml) and render it (Q-04-T01, T03,
T10).

    python tools/ci/check_dns_plan.py infra/dns/zone.toml            # check (CI)
    python tools/ci/check_dns_plan.py infra/dns/zone.toml --strict   # go-live gate: no placeholder
    python tools/ci/check_dns_plan.py infra/dns/zone.toml --bind [--values values.toml]

Checks (offline — no DNS lookups; the live checks are in the runbook):

- record types known (A, AAAA, CNAME, MX, TXT, CAA); names are ``@``, labels or ``*.label``;
- a CNAME is never at the apex and never shares its name with another record (RFC 1034);
- every host the platform serves has a record: www, app, api, pay, developers, status, staging;
- **SPF**: exactly one ``v=spf1`` TXT at the apex; at most 10 DNS-querying terms (RFC 7208
  §4.6.4: include, a, mx, ptr, exists, redirect — each include counted once here, the provider's
  own lookups are checked live with checkdmarc); ends with ``-all`` or ``~all``;
- **DMARC**: exactly one TXT at ``_dmarc``, ``v=DMARC1`` first, ``p=quarantine`` or
  ``p=reject``, an aggregate report address (``rua=mailto:``) in the zone's own domain (another
  domain must publish an authorization record — RFC 7489 §7.1);
- **CAA**: Let's Encrypt may issue (Caddy's automatic TLS);
- **DKIM**: at least one ``<selector>._domainkey`` record;
- ``--strict``: no ``{PLACEHOLDER}`` left.

``--bind`` prints a BIND zone file (values filled from ``--values``, a TOML table of placeholder
→ value) for import into the DNS provider. Exit 1 on any problem.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

TYPES = frozenset({"A", "AAAA", "CNAME", "MX", "TXT", "CAA"})
REQUIRED_HOSTS = ("www", "app", "api", "pay", "developers", "status", "staging")
NAME = re.compile(r"^(@|\*\.[a-z0-9-]+(\.[a-z0-9-]+)*|[a-z0-9_-]+(\.[a-z0-9_-]+)*|\{[A-Z0-9_]+\})$")
PLACEHOLDER = re.compile(r"\{([A-Z0-9_]+)\}")
SPF_LOOKUP_TERMS = re.compile(r"^[+~?-]?(include:|a\b|a:|a/|mx\b|mx:|mx/|ptr\b|ptr:|exists:)", re.I)
MAX_SPF_LOOKUPS = 10


@dataclass(frozen=True)
class Record:
    name: str
    type: str
    value: str
    purpose: str = ""
    ttl: int | None = None


@dataclass(frozen=True)
class Zone:
    origin: str
    default_ttl: int
    records: tuple[Record, ...]
    dmarc_rua: str = ""

    def at(self, name: str, kind: str | None = None) -> list[Record]:
        return [r for r in self.records if r.name == name and (kind is None or r.type == kind)]

    def fqdn(self, name: str) -> str:
        return self.origin if name == "@" else f"{name}.{self.origin}"


def load(path: Path) -> Zone:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    zone = data.get("zone", {})
    records = tuple(
        Record(
            name=str(r["name"]),
            type=str(r["type"]).upper(),
            value=str(r["value"]),
            purpose=str(r.get("purpose", "")),
            ttl=int(r["ttl"]) if "ttl" in r else None,
        )
        for r in data.get("record", [])
    )
    return Zone(
        origin=str(zone.get("origin", "")).rstrip("."),
        default_ttl=int(zone.get("default_ttl", 3600)),
        records=records,
        dmarc_rua=str(zone.get("dmarc_rua", "")),
    )


def placeholders(zone: Zone) -> list[str]:
    found: dict[str, None] = {}
    for record in zone.records:
        for text in (record.name, record.value):
            for match in PLACEHOLDER.findall(text):
                found[match] = None
    return list(found)


def spf_lookups(value: str) -> int:
    terms = value.split()[1:]
    return sum(1 for t in terms if SPF_LOOKUP_TERMS.match(t) or t.lower().startswith("redirect="))


def dmarc_tags(value: str) -> list[tuple[str, str]]:
    tags = []
    for part in value.split(";"):
        if "=" in part:
            key, _, val = part.strip().partition("=")
            tags.append((key.strip().lower(), val.strip()))
    return tags


def _problems_spf(zone: Zone) -> list[str]:
    spf = [r for r in zone.at("@", "TXT") if r.value.lower().startswith("v=spf1")]
    if len(spf) != 1:
        return [f"SPF: expected exactly one v=spf1 TXT at the apex, found {len(spf)}"]
    value = spf[0].value
    problems = []
    if spf_lookups(value) > MAX_SPF_LOOKUPS:
        problems.append(f"SPF: {spf_lookups(value)} DNS lookups (max {MAX_SPF_LOOKUPS})")
    if value.split()[-1] not in ("-all", "~all"):
        problems.append("SPF: must end with -all (or ~all while testing)")
    return problems


def _problems_dmarc(zone: Zone) -> list[str]:
    dmarc = [r for r in zone.at("_dmarc", "TXT") if r.value.startswith("v=DMARC1")]
    if len(dmarc) != 1:
        return [f"DMARC: expected exactly one v=DMARC1 TXT at _dmarc, found {len(dmarc)}"]
    tags = dmarc_tags(dmarc[0].value)
    problems = []
    if not tags or tags[0] != ("v", "DMARC1"):
        problems.append("DMARC: v=DMARC1 must come first")
    values = dict(tags)
    if values.get("p") not in ("quarantine", "reject"):
        problems.append(f"DMARC: policy p={values.get('p')!r}; use quarantine (or reject)")
    rua = values.get("rua", "")
    if not rua.startswith("mailto:"):
        problems.append("DMARC: aggregate reports need rua=mailto:<address>")
    else:
        for address in rua.split(","):
            domain = address.removeprefix("mailto:").partition("@")[2].split("!")[0]
            if domain != zone.origin and not domain.endswith(f".{zone.origin}"):
                problems.append(
                    f"DMARC: rua domain {domain} is not {zone.origin}; it must publish "
                    f"{zone.origin}._report._dmarc.{domain} TXT v=DMARC1"
                )
    return problems


def problems(zone: Zone, *, strict: bool = False) -> list[str]:
    found: list[str] = []
    if not zone.origin or "." not in zone.origin:
        found.append(f"zone origin {zone.origin!r} is not a domain")
    for record in zone.records:
        label = f"{record.name} {record.type}"
        if record.type not in TYPES:
            found.append(f"{label}: unknown type")
        if not NAME.match(record.name):
            found.append(f"{label}: bad name")
        if record.type == "CNAME":
            if record.name == "@":
                found.append(f"{label}: a CNAME cannot be at the apex")
            elif len(zone.at(record.name)) > 1:
                found.append(f"{label}: a CNAME cannot share its name with other records")
        if record.type in ("A", "AAAA") and not PLACEHOLDER.fullmatch(record.value):
            ok = re.fullmatch(r"\d+\.\d+\.\d+\.\d+", record.value) if record.type == "A" else ":"
            if not ok or (record.type == "AAAA" and ":" not in record.value):
                found.append(f"{label}: {record.value!r} is not an address")
    for host in REQUIRED_HOSTS:
        if not zone.at(host):
            found.append(f"{host}: no record (every served host needs one)")
    found += _problems_spf(zone)
    found += _problems_dmarc(zone)
    caa = [r.value for r in zone.at("@", "CAA")]
    if not any('issue "letsencrypt.org"' in v for v in caa):
        found.append('CAA: add 0 issue "letsencrypt.org" (Caddy automatic TLS)')
    if not [r for r in zone.records if r.name.endswith("._domainkey")]:
        found.append("DKIM: no <selector>._domainkey record")
    if strict:
        for name in placeholders(zone):
            found.append(f"placeholder {{{name}}} still in the plan")
    return found


def _fill(text: str, values: Mapping[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def _bind_value(record: Record, origin: str) -> str:
    if record.type == "TXT":
        chunks = [record.value[i : i + 255] for i in range(0, len(record.value), 255)] or [""]
        return " ".join('"' + c.replace('"', '\\"') + '"' for c in chunks)
    if record.type == "CNAME":
        return f"{origin}." if record.value == "@" else record.value
    return record.value


def render_bind(zone: Zone, values: Mapping[str, str] | None = None) -> str:
    values = values or {}
    lines = [f"$ORIGIN {zone.origin}.", f"$TTL {zone.default_ttl}"]
    for record in zone.records:
        filled = Record(
            _fill(record.name, values), record.type, _fill(record.value, values), record.purpose
        )
        ttl = f"{record.ttl} " if record.ttl else ""
        comment = f" ; {record.purpose}" if record.purpose else ""
        lines.append(
            f"{filled.name:<22} {ttl}IN {filled.type:<5} {_bind_value(filled, zone.origin)}"
            f"{comment}"
        )
    return "\n".join(lines) + "\n"


def served_hosts(zone: Zone) -> list[str]:
    """Fully qualified hosts the web server must answer (A / AAAA / CNAME to the apex)."""
    hosts: dict[str, None] = {}
    for record in zone.records:
        if record.type in ("A", "AAAA") or (record.type == "CNAME" and record.value == "@"):
            hosts[zone.fqdn(record.name)] = None
    return list(hosts)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plan", type=Path)
    parser.add_argument("--strict", action="store_true", help="refuse placeholders (go-live)")
    parser.add_argument("--bind", action="store_true", help="print a BIND zone file")
    parser.add_argument("--values", type=Path, help="TOML table placeholder → value")
    args = parser.parse_args(argv)
    zone = load(args.plan)
    if args.bind:
        values = tomllib.loads(args.values.read_text()) if args.values else {}
        sys.stdout.write(render_bind(zone, {k: str(v) for k, v in values.items()}))
    found = problems(zone, strict=args.strict)
    for problem in found:
        print(f"error: {problem}", file=sys.stderr)
    left = placeholders(zone)
    if left and not args.strict:
        print(f"note: placeholders to fill at go-live: {', '.join(left)}", file=sys.stderr)
    print(
        f"check_dns_plan: {zone.origin}, {len(zone.records)} records, {len(found)} problem(s)",
        file=sys.stderr,
    )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
