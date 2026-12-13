"""T-05H-T14 — data-fix framework: ``manage.py data_fix <ticket> --org <id> --dry-run/--apply``.
Corrections only by reversal / adjusting journals or audited field updates; the dry run shows the
diff and writes nothing; apply writes audit entries tagged ``ticket=``; a target of another
organisation is refused (nothing written); journals can't be edited; a fix needs its ticket."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import CommandError, call_command

from numo9.audit.models import AuditEvent
from numo9.ledger.models import Account, JournalEntry, JournalStatus
from numo9.ledger.services import post_journal
from numo9.ledger.template import load_template
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.support import datafix
from numo9.support.datafix import DataFix, FixContext, register
from numo9.support.models import Kind, Severity, Source, SupportRequest
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact as make_contact

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 9)


def organisation(name: str) -> Organisation:
    made = Organisation.objects.create(name=name, time_zone="America/Toronto")
    load_template(made, "ON")
    return made


def accounts(org: Organisation) -> tuple[Account, Account, Account]:
    with org_context(org):
        bank = Account.objects.filter(subtype="bank").order_by("code").first()
        expenses = list(
            Account.objects.filter(type="expense", require_contact=False).order_by("code")[:2]
        )
    assert bank is not None
    return bank, expenses[0], expenses[1]


def journal(org: Organisation, amount: str = "120.00") -> JournalEntry:
    bank, expense, _ = accounts(org)
    return post_journal(
        JournalSpec(
            date=DAY,
            narration="Office supplies",
            lines=[
                LineSpec(expense, debit=Decimal(amount)),
                LineSpec(bank, credit=Decimal(amount)),
            ],
        ),
        organisation=org,
        user=None,
    )


def ticket() -> SupportRequest:
    return SupportRequest.objects.create(
        source=Source.GITHUB,
        kind=Kind.DEFECT,
        severity=Severity.SEV_1,
        title="Supplies posted to the wrong expense account",
        reported_at=dt.datetime(2026, 11, 10, 15, tzinfo=dt.UTC),
    )


@pytest.fixture
def two_orgs() -> tuple[Organisation, Organisation]:
    return organisation("Maple Bakery Inc."), organisation("Birch Garage Ltd")


@pytest.fixture(autouse=True)
def _registry() -> Any:
    saved = dict(datafix.REGISTRY)
    yield
    datafix.REGISTRY.clear()
    datafix.REGISTRY.update(saved)


def reclass_fix(item: SupportRequest, target: JournalEntry) -> None:
    @register(str(item.pk))
    class Reclass(DataFix):
        title = "Move the supplies to the right expense account"

        def run(self, ctx: FixContext) -> None:
            bank, wrong, right = accounts(ctx.organisation)
            ctx.reverse(JournalEntry._base_manager.get(pk=target.pk), "posted to the wrong account")
            ctx.adjust(
                DAY,
                [
                    LineSpec(right, debit=Decimal("120.00")),
                    LineSpec(bank, credit=Decimal("120.00")),
                ],
                "supplies on the right account",
            )


def run(item: SupportRequest, org: Organisation, *flags: str) -> str:
    out = StringIO()
    call_command("data_fix", str(item.pk), "--org", str(org.public_id), *flags, stdout=out)
    return out.getvalue()


def test_dry_run_shows_the_diff_and_writes_nothing(two_orgs: Any) -> None:
    org, _ = two_orgs
    target = journal(org)
    item = ticket()
    reclass_fix(item, target)
    before_entries = JournalEntry._base_manager.filter(organisation=org).count()
    before_events = AuditEvent.objects.unscoped(reason="test").count()

    shown = run(item, org, "--dry-run")

    assert "DRY RUN" in shown and "Nothing was written" in shown
    assert f"Reverse journal {target.number}" in shown
    assert "Post adjusting journal" in shown and "debit 120.00" in shown
    assert JournalEntry._base_manager.filter(organisation=org).count() == before_entries
    assert AuditEvent.objects.unscoped(reason="test").count() == before_events
    target.refresh_from_db()
    assert target.status == JournalStatus.POSTED


def test_apply_reverses_and_adjusts_with_ticket_on_every_audit_entry(two_orgs: Any) -> None:
    org, _ = two_orgs
    target = journal(org)
    item = ticket()
    reclass_fix(item, target)
    since = AuditEvent.objects.unscoped(reason="test").order_by("-id").first()
    assert since is not None

    shown = run(item, org, "--apply")

    assert "APPLIED" in shown
    target.refresh_from_db()
    assert target.status == JournalStatus.REVERSED
    with org_context(org):
        adjusting = JournalEntry.objects.get(source_type="support.datafix", source_id=str(item.pk))
        assert adjusting.journal_type == "adjusting" and adjusting.type == "adjustment"
        assert JournalEntry.objects.filter(reversal_of=target).count() == 1
    events = list(AuditEvent.objects.unscoped(reason="test").filter(id__gt=since.id))
    assert len(events) >= 3  # reversal, adjusting journal, the fix itself
    assert all(event.meta.get("ticket") == str(item.pk) for event in events), [
        (e.action, e.meta) for e in events
    ]
    assert {e.actor_label for e in events} == {f"Data fix #{item.pk}"}
    assert "support.data_fix.applied" in {e.action for e in events}


def test_cross_org_target_is_refused(two_orgs: Any) -> None:
    org, other = two_orgs
    theirs = journal(other, "55.00")
    item = ticket()

    @register(str(item.pk))
    class Wrong(DataFix):
        title = "Reverse a journal of the wrong organisation"

        def run(self, ctx: FixContext) -> None:
            ctx.reverse(JournalEntry._base_manager.get(pk=theirs.pk), "oops")

    with pytest.raises(CommandError, match="belongs to another organisation"):
        run(item, org, "--apply")
    theirs.refresh_from_db()
    assert theirs.status == JournalStatus.POSTED
    assert not JournalEntry._base_manager.filter(reversal_of=theirs).exists()


def test_cross_org_account_in_an_adjustment_is_refused(two_orgs: Any) -> None:
    org, other = two_orgs
    item = ticket()

    @register(str(item.pk))
    class Mixed(DataFix):
        title = "Adjust with another organisation's account"

        def run(self, ctx: FixContext) -> None:
            bank, expense, _ = accounts(ctx.organisation)
            _, foreign, _ = accounts(other)
            ctx.adjust(
                DAY,
                [LineSpec(foreign, debit=Decimal("1.00")), LineSpec(bank, credit=Decimal("1.00"))],
                "x",
            )

    with pytest.raises(CommandError, match="another organisation"):
        run(item, org, "--apply")


def test_audited_field_update_and_journals_never_edited(two_orgs: Any) -> None:
    org, _ = two_orgs
    target = journal(org)
    with org_context(org):
        contact = make_contact(org, "Acme Supply", roles=["supplier"])
    item = ticket()

    @register(str(item.pk))
    class Rename(DataFix):
        title = "Correct the supplier's name"

        def run(self, ctx: FixContext) -> None:
            ctx.update(contact, display_name="Acme Supply Ltd", reason="legal name")

    shown = run(item, org, "--apply")
    assert "display_name: 'Acme Supply' → 'Acme Supply Ltd'" in shown
    contact.refresh_from_db()
    assert contact.display_name == "Acme Supply Ltd"
    event = AuditEvent.objects.unscoped(reason="test").get(action="support.data_fix.field_updated")
    assert event.meta["ticket"] == str(item.pk) and event.changes["display_name"] == [
        "Acme Supply",
        "Acme Supply Ltd",
    ]

    second = ticket()

    @register(str(second.pk))
    class EditJournal(DataFix):
        title = "Edit history (not allowed)"

        def run(self, ctx: FixContext) -> None:
            ctx.update(JournalEntry._base_manager.get(pk=target.pk), narration="x", reason="no")

    with pytest.raises(CommandError, match="never edited"):
        run(second, org, "--apply")


def test_a_fix_needs_its_ticket(two_orgs: Any) -> None:
    org, _ = two_orgs
    with pytest.raises(CommandError, match="no support ticket #999999"):
        call_command("data_fix", "999999", "--org", str(org.public_id))
    item = ticket()
    with pytest.raises(CommandError, match="No data fix is registered"):
        call_command("data_fix", str(item.pk), "--org", str(org.public_id))
