"""``manage.py dmarc_probe`` — DMARC pass test harness (A-07-T07); see numo9.notifications.dmarc.

``--org <id>`` probes an organisation's verified sending domain; ``--platform`` (Q-04-T03) probes
Numo9's own sending domain — the address of ``DEFAULT_FROM_EMAIL``, authenticated by the SPF,
DKIM and DMARC records of the DNS plan (infra/dns/zone.toml).
"""

from __future__ import annotations

import os
from email.utils import parseaddr
from typing import Any

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.notifications import dmarc
from numo9.notifications.domains import sender_for
from numo9.notifications.models import DomainStatus, SendingDomain
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


class Command(BaseCommand):
    help = "Send a probe from the organisation's verified domain and check DMARC passes."

    def add_arguments(self, parser: CommandParser) -> None:
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument("--org", help="Organisation public id")
        target.add_argument(
            "--platform",
            action="store_true",
            help="Numo9's own sending domain (DEFAULT_FROM_EMAIL)",
        )
        parser.add_argument("--to", required=True, help="Test mailbox address")
        parser.add_argument("--imap-host", default=os.environ.get("NUMO9_DMARC_IMAP_HOST", ""))
        parser.add_argument("--imap-user", default=os.environ.get("NUMO9_DMARC_IMAP_USER", ""))
        parser.add_argument(
            "--imap-password", default=os.environ.get("NUMO9_DMARC_IMAP_PASSWORD", "")
        )
        parser.add_argument("--timeout", type=float, default=180.0)
        parser.add_argument("--interval", type=float, default=10.0)

    def _organisation_sender(self, public_id: str) -> tuple[str, str, str]:
        organisation = Organisation.objects.filter(public_id=public_id).first()
        if organisation is None:
            raise CommandError("No such organisation.")
        with org_context(organisation):
            domain = SendingDomain.objects.filter(
                status=DomainStatus.VERIFIED, deleted_at__isnull=True
            ).first()
        if domain is None:
            raise CommandError("The organisation has no verified sending domain.")
        from_email, reply_to = sender_for(organisation)
        return domain.domain, from_email, reply_to

    @staticmethod
    def _platform_sender() -> tuple[str, str, str]:
        address = parseaddr(str(settings.DEFAULT_FROM_EMAIL))[1]
        if "@" not in address:
            raise CommandError("DEFAULT_FROM_EMAIL has no address.")
        return address.rpartition("@")[2].lower(), str(settings.DEFAULT_FROM_EMAIL), ""

    def handle(self, *args: Any, **options: Any) -> None:
        if options["platform"]:
            domain_name, from_email, reply_to = self._platform_sender()
        else:
            domain_name, from_email, reply_to = self._organisation_sender(options["org"])
        if not (options["imap_host"] and options["imap_user"] and options["imap_password"]):
            raise CommandError("Give the test mailbox's IMAP host, user and password.")
        token = dmarc.probe_token()
        EmailMessage(
            subject=f"Numo9 DMARC probe {token}",
            body=f"DMARC probe for {domain_name}. Token: {token}",
            from_email=from_email,
            to=[options["to"]],
            reply_to=[reply_to] if reply_to else None,
        ).send()
        self.stdout.write(f"Probe sent from {from_email}; waiting for {options['to']}…")
        message = dmarc.wait_for_probe(
            token,
            host=options["imap_host"],
            user=options["imap_user"],
            password=options["imap_password"],
            timeout=options["timeout"],
            interval=options["interval"],
        )
        if message is None:
            raise CommandError("The probe did not arrive in time.")
        verdicts = dmarc.results_of(message)
        if not verdicts:
            raise CommandError("The message has no Authentication-Results header.")
        verdict = verdicts[0]
        self.stdout.write(
            f"{verdict.authserv_id}: dmarc={verdict.result('dmarc')} "
            f"spf={verdict.result('spf')} dkim={verdict.result('dkim')}"
        )
        if not verdict.dmarc_passes(domain_name):
            raise CommandError(f"DMARC did not pass for {domain_name}.")
        self.stdout.write(self.style.SUCCESS(f"DMARC passes for {domain_name}."))
