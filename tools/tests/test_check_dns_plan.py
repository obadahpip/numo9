"""Tests for the DNS plan checker (Q-04-T01 / T03 / T10) — and the plan itself."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from check_dns_plan import (  # noqa: E402
    Record,
    Zone,
    dmarc_tags,
    load,
    main,
    placeholders,
    problems,
    render_bind,
    served_hosts,
    spf_lookups,
)

PLAN = Path(__file__).resolve().parents[2] / "infra" / "dns" / "zone.toml"


def base(*extra: Record, drop: tuple[str, ...] = ()) -> Zone:
    records = [
        Record("@", "A", "192.0.2.10"),
        *(Record(h, "CNAME", "@") for h in ("www", "app", "api", "pay", "developers", "status")),
        Record("staging", "A", "192.0.2.20"),
        Record("@", "CAA", '0 issue "letsencrypt.org"'),
        Record("@", "TXT", "v=spf1 include:spf.provider.example -all"),
        Record("s1._domainkey", "CNAME", "s1.dkim.provider.example"),
        Record("_dmarc", "TXT", "v=DMARC1; p=quarantine; rua=mailto:dmarc@example.ca"),
    ]
    kept = [r for r in records if f"{r.name} {r.type}" not in drop]
    return Zone("example.ca", 3600, (*kept, *extra))


def test_the_numo9_plan_passes_and_lists_its_placeholders() -> None:
    zone = load(PLAN)
    assert problems(zone) == []
    assert "PROD_IPV4" in placeholders(zone) and "GOOGLE_SITE_VERIFICATION" in placeholders(zone)
    assert main([str(PLAN)]) == 0
    assert main([str(PLAN), "--strict"]) == 1  # go-live gate until the values are known
    hosts = served_hosts(zone)
    for host in (
        "numo9.ca",
        "www.numo9.ca",
        "app.numo9.ca",
        "api.numo9.ca",
        "pay.numo9.ca",
        "developers.numo9.ca",
        "status.numo9.ca",
        "staging.numo9.ca",
    ):
        assert host in hosts
    dmarc = dict(dmarc_tags(zone.at("_dmarc", "TXT")[0].value))
    assert dmarc["p"] == "quarantine" and dmarc["rua"].startswith("mailto:")


def test_a_minimal_valid_zone() -> None:
    assert problems(base()) == []


def test_cname_rules() -> None:
    assert any("apex" in p for p in problems(base(Record("@", "CNAME", "x.example"))))
    found = problems(base(Record("www", "TXT", "hello")))
    assert any("www CNAME: a CNAME cannot share" in p for p in found)


def test_required_hosts() -> None:
    found = problems(base(drop=("status CNAME",)))
    assert found == ["status: no record (every served host needs one)"]


def test_spf_rules() -> None:
    assert spf_lookups("v=spf1 include:a include:b a mx ip4:1.2.3.4 redirect=c -all") == 5
    many = " ".join(f"include:s{i}.example" for i in range(11))
    found = problems(base(Record("@", "TXT", f"v=spf1 {many} -all"), drop=("@ TXT",)))
    assert any("11 DNS lookups" in p for p in found)
    assert any("exactly one" in p for p in problems(base(Record("@", "TXT", "v=spf1 -all"))))
    soft = problems(base(Record("@", "TXT", "v=spf1 include:x +all"), drop=("@ TXT",)))
    assert any("must end with -all" in p for p in soft)


def test_dmarc_rules() -> None:
    none = Record("_dmarc", "TXT", "v=DMARC1; p=none; rua=mailto:d@example.ca")
    assert any("policy p='none'" in p for p in problems(base(none, drop=("_dmarc TXT",))))
    norua = Record("_dmarc", "TXT", "v=DMARC1; p=quarantine")
    assert any("rua=mailto" in p for p in problems(base(norua, drop=("_dmarc TXT",))))
    elsewhere = Record("_dmarc", "TXT", "v=DMARC1; p=reject; rua=mailto:d@reports.example")
    found = problems(base(elsewhere, drop=("_dmarc TXT",)))
    assert any("example.ca._report._dmarc.reports.example" in p for p in found)


def test_caa_and_dkim_required() -> None:
    found = problems(base(drop=("@ CAA", "s1._domainkey CNAME")))
    assert any("CAA" in p for p in found) and any("DKIM" in p for p in found)


def test_bind_rendering_fills_values_and_splits_long_txt() -> None:
    zone = base(
        Record("@", "AAAA", "{PROD_IPV6}"),
        Record("long", "TXT", "x" * 300),
    )
    text = render_bind(zone, {"PROD_IPV6": "2001:db8::10"})
    assert text.startswith("$ORIGIN example.ca.\n$TTL 3600\n")
    assert "IN AAAA  2001:db8::10" in text
    assert "www                    IN CNAME example.ca." in text
    assert f'"{"x" * 255}" "{"x" * 45}"' in text
    assert '"v=spf1 include:spf.provider.example -all"' in text


def test_strict_refuses_placeholders(tmp_path: Path) -> None:
    plan = tmp_path / "zone.toml"
    plan.write_text(PLAN.read_text().replace("{PROD_IPV4}", "203.0.113.5"))
    assert "PROD_IPV4" not in placeholders(load(plan))
