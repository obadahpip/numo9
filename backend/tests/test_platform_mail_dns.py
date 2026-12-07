"""Q-04-T03 — mail DNS of the platform domain: SPF, DKIM, DMARC p=quarantine with rua.

Acceptance "DMARC pass in harness": ``dmarc_probe --platform`` sends a real message from Numo9's
own address (DEFAULT_FROM_EMAIL) and passes only when the receiver reports ``dmarc=pass``
aligned with that domain (the receiver is faked here as in A-07-T07's harness tests); and
``check_platform_dns`` compares what is published with the DNS plan, record by record.
"""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import override_settings

from numo9.notifications import dmarc, dnscheck, platform_dns
from tests.test_notifications_dmarc import FakeMailbox, _arrived

PLAN = Path(settings.BASE_DIR).parent / "infra" / "dns" / "zone.toml"
VALUES = {
    "SPF_INCLUDE": "spf.mailer.example",
    "DKIM_SELECTOR_A_TARGET": "numo9a.dkim.mailer.example",
    "DKIM_SELECTOR_B_TARGET": "numo9b.dkim.mailer.example",
    "DKIM_RETURN_PATH_TARGET": "bounces.mailer.example",
}
PASSING = (
    "mx.google.com; dkim=pass header.i=@numo9.ca header.s=numo9a; "
    "spf=pass smtp.mailfrom=bounce.numo9.ca; dmarc=pass (p=QUARANTINE) header.from=numo9.ca"
)
FAILING = "mx.google.com; dkim=none; spf=softfail; dmarc=fail (p=QUARANTINE) header.from=numo9.ca"


def published() -> dict[tuple[str, str], list[str]]:
    zone: dict[tuple[str, str], list[str]] = {
        ("numo9.ca", "TXT"): [
            "v=spf1 include:spf.mailer.example -all",
            "google-site-verification=abc",
        ],
        ("numo9.ca", "MX"): ["0 ."],
        ("numo9a._domainkey.numo9.ca", "CNAME"): ["numo9a.dkim.mailer.example."],
        ("numo9b._domainkey.numo9.ca", "CNAME"): ["numo9b.dkim.mailer.example."],
        ("bounce.numo9.ca", "CNAME"): ["bounces.mailer.example."],
        ("_dmarc.numo9.ca", "TXT"): [
            # tags in another order and spacing: compared tag by tag
            "v=DMARC1; p=quarantine; rua=mailto:dmarc-reports@numo9.ca; sp=quarantine; "
            "pct=100;adkim=r; aspf=r; fo=1"
        ],
    }
    return zone


def resolver(zone: dict[tuple[str, str], list[str]]) -> Any:
    return lambda name, kind: zone.get((name, kind), [])


def test_mail_records_as_planned() -> None:
    results = platform_dns.check(PLAN, values=VALUES, kinds=["mail"], resolve=resolver(published()))
    assert {(r.name, r.type): r.status for r in results} == {
        ("@", "MX"): "ok",
        ("@", "TXT"): "ok",  # SPF (the Google token is in the "search" group)
        ("numo9a._domainkey", "CNAME"): "ok",
        ("numo9b._domainkey", "CNAME"): "ok",
        ("bounce", "CNAME"): "ok",
        ("_dmarc", "TXT"): "ok",
    }


def test_wrong_missing_and_unknown_records() -> None:
    zone = published()
    zone[("_dmarc.numo9.ca", "TXT")] = ['"v=DMARC1; p=none; rua=mailto:dmarc-reports@numo9.ca"']
    del zone[("numo9b._domainkey.numo9.ca", "CNAME")]
    results = {(r.name, r.type): r for r in platform_dns.check(
        PLAN, values=VALUES, kinds=["mail"], resolve=resolver(zone)
    )}  # fmt: skip
    assert results[("_dmarc", "TXT")].status == "wrong"
    assert "p=none" in results[("_dmarc", "TXT")].found[0]
    assert results[("numo9b._domainkey", "CNAME")].status == "missing"
    unknown = platform_dns.check(PLAN, kinds=["mail"], resolve=resolver(zone))
    assert {r.status for r in unknown if r.name == "numo9a._domainkey"} == {"skipped"}


def test_command_fails_until_everything_is_published(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dnscheck, "resolve", resolver(published()))
    values = Path(settings.BASE_DIR) / ".pytest-dns-values.toml"
    values.write_text("\n".join(f'{k} = "{v}"' for k, v in VALUES.items()))
    try:
        out = StringIO()
        call_command("check_platform_dns", only=["mail"], values=values, stdout=out)
        assert "6 record(s) as planned." in out.getvalue()
        monkeypatch.setattr(dnscheck, "resolve", resolver({}))
        with pytest.raises(CommandError, match="not as planned"):
            call_command("check_platform_dns", only=["mail"], values=values, stdout=StringIO())
    finally:
        values.unlink()


def _probe(verdict: str, monkeypatch: pytest.MonkeyPatch) -> str:
    inbox: list[bytes] = []
    FakeMailbox.polls = 0
    original = dmarc.wait_for_probe

    def wait(token: str, **kwargs: Any) -> Any:
        inbox.append(_arrived(str(mail.outbox[-1].subject), verdict))
        kwargs["imap_factory"] = FakeMailbox(inbox)
        kwargs["interval"] = 0
        return original(token, **kwargs)

    monkeypatch.setattr(dmarc, "wait_for_probe", wait)
    out = StringIO()
    call_command(
        "dmarc_probe", platform=True, to="probe@test.example", imap_host="imap.test.example",
        imap_user="probe@test.example", imap_password="secret", timeout=5,  # noqa: S106
        stdout=out,
    )  # fmt: skip
    return out.getvalue()


@override_settings(DEFAULT_FROM_EMAIL="Numo9 <no-reply@numo9.ca>")
def test_platform_probe_passes_when_dmarc_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    out = _probe(PASSING, monkeypatch)
    [probe] = mail.outbox
    assert probe.from_email == "Numo9 <no-reply@numo9.ca>"
    assert "DMARC probe for numo9.ca" in probe.body
    assert "DMARC passes for numo9.ca." in out


@override_settings(DEFAULT_FROM_EMAIL="Numo9 <no-reply@numo9.ca>")
def test_platform_probe_fails_when_the_receiver_says_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(CommandError, match="DMARC did not pass for numo9.ca"):
        _probe(FAILING, monkeypatch)


def test_probe_needs_a_target() -> None:
    with pytest.raises(CommandError):
        call_command("dmarc_probe", to="p@test.example")


def test_search_verification_group() -> None:
    zone = {
        ("numo9.ca", "TXT"): ["v=spf1 -all", "google-site-verification=tok123"],
        ("abc123.numo9.ca", "CNAME"): ["verify.bing.com."],
    }
    results = platform_dns.check(
        PLAN,
        values={"GOOGLE_SITE_VERIFICATION": "tok123", "BING_VERIFICATION_NAME": "abc123"},
        kinds=["search"],
        resolve=resolver(zone),
    )
    assert [(r.name, r.type, r.status) for r in results] == [
        ("@", "TXT", "ok"),
        ("abc123", "CNAME", "ok"),
    ]
    assert platform_dns._txt('"v=DMARC1; p=quar" "antine"') == "v=DMARC1; p=quarantine"
