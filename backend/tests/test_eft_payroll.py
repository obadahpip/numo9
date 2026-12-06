"""N-06-T08 — run integration: the direct-deposit file of a posted run, stored encrypted, audited.

Acceptance: total = Σ net pay of the direct-deposit lines. Also: only verified direct-deposit
workers are paid — cheque and no-net-pay lines are left out with the reason, unverified or
pending bank details block the file naming the employee; only a posted run; one file per run
(the same one back) unless re-created with a reason (new file creation number, the old one kept
as replaced); the content is ciphertext in the database and validates once decrypted; the audit
events carry no bank number; values the bank format can't carry are listed; preview shows the
summary without bank numbers; a download is counted and audited.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.eft import files, payroll
from numo9.eft.cpa005 import Payment
from numo9.eft.files import EFTRefused
from numo9.eft.models import EFTFile
from numo9.eft.validator import decode
from numo9.people import pii
from numo9.tenancy.context import org_context
from tests.eft_helpers import line_of, originator, posted_run, verified_deposit
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 12, 9)
MAYA_BANK = ("004", "10001", "9876501")
OMAR_BANK = ("003", "20002", "123456789012")


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    run = posted_run(org, team)
    maya, omar = line_of(run, "Maya").worker, line_of(run, "Omar").worker
    with org_context(org):
        maya.employee_number, omar.employee_number = "E0001", "E0002"
        maya.save(update_fields=["employee_number"])
        omar.save(update_fields=["employee_number"])
    return {
        "org": org,
        "run": run,
        "maya_worker": maya,
        "omar_worker": omar,
        "originator": originator(org, team["dana"]),
        **team,
    }


def verify(ctx: dict[str, Any], who: str, bank: tuple[str, str, str]) -> None:
    verified_deposit(ctx[f"{who}_worker"], *bank, ctx["dana"], ctx["omar"])


def generate(ctx: dict[str, Any], **kwargs: Any) -> payroll.Result:
    return payroll.generate(
        ctx["run"], ctx["originator"], ctx["dana"], today=kwargs.pop("today", TODAY), **kwargs
    )


def test_file_total_is_the_net_pay_of_direct_deposit_lines(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)
    verify(ctx, "omar", OMAR_BANK)
    result = generate(ctx)
    made = result.file
    nets = [Decimal(line_of(ctx["run"], n).net) for n in ("Maya", "Omar")]
    assert result.created and made.payment_count == 2
    assert made.total == sum(nets) == Decimal("5037.07")
    assert made.file_creation_number == 1 and made.due_date == ctx["run"].pay_date
    assert made.file_name == "PAYROLL-2026-01-20261211-0001.txt"
    assert made.pay_run == ctx["run"] and made.excluded == []
    decoded = decode(made.content.encode("ascii"))
    assert decoded.valid
    assert decoded.totals["credit_value"] == int(made.total * 100)
    segments = decoded.records[1]["segments"]
    values = [{f["name"]: f["value"].strip() for f in s["fields"]} for s in segments]
    assert [v["payee_name"] for v in values] == ["Maya Chen", "Omar Haddad"]
    assert values[0]["institution_id"] == "000410001" and values[0]["account"] == "9876501"
    assert values[1]["account"] == "123456789012"
    assert values[0]["cross_reference"] == "2026-01-E0001" and values[0]["sundry"] == (
        "PAY 20261211"
    )
    assert {v["transaction_type"] for v in values} == {"200"}
    assert {s["due_date"] for s in segments} == {"2026-12-11"}
    assert [s["amount_cents"] for s in segments] == [int(n * 100) for n in nets]


def test_file_is_stored_encrypted_and_audited_without_bank_numbers(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)
    verify(ctx, "omar", OMAR_BANK)
    made = generate(ctx).file
    with connection.cursor() as cursor:
        cursor.execute("SELECT content FROM eft_eftfile WHERE id = %s", [made.pk])
        stored = cursor.fetchone()[0]
    assert stored.startswith("n9e1:") and "9876501" not in stored and "Maya" not in stored
    import hashlib

    assert hashlib.sha256(made.content.encode("ascii")).hexdigest() == made.sha256
    with org_context(ctx["org"]):
        events = list(AuditEvent.objects.filter(action__startswith="eft.file."))
    assert [e.action for e in events] == ["eft.file.generated"]
    meta = events[0].meta
    assert meta["payments"] == 2 and meta["total"] == "5037.07"
    assert meta["file_creation_number"] == 1 and meta["originator"] == "RBC payroll"
    text = str([(e.changes, e.meta) for e in events])
    for secret in ("9876501", "123456789012", "MPS0012345", "10001"):
        assert secret not in text


def test_cheque_and_no_net_pay_lines_are_left_out(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)  # Omar stays on cheque
    made = generate(ctx).file
    maya_net = Decimal(line_of(ctx["run"], "Maya").net)
    assert made.payment_count == 1 and made.total == maya_net
    assert made.excluded == [
        {
            "worker": str(ctx["omar_worker"].public_id),
            "name": "Omar Haddad",
            "net": f"{Decimal(line_of(ctx['run'], 'Omar').net):.2f}",
            "reason": "cheque",
        }
    ]
    with org_context(ctx["org"]):
        _paid, excluded, _blocking = payroll.sort_lines(ctx["run"])
        line = line_of(ctx["run"], "Omar")
        type(line).objects.filter(pk=line.pk).update(net=Decimal("0.00"))
        _paid, excluded, _blocking = payroll.sort_lines(ctx["run"])
    assert [row["reason"] for row in excluded] == ["no_net_pay"]


def test_unverified_or_pending_bank_details_block_the_file(ctx: dict[str, Any]) -> None:
    from numo9.people import direct_deposit

    verify(ctx, "maya", MAYA_BANK)
    omar = ctx["omar_worker"]
    with org_context(ctx["org"]):
        pii.set_bank(omar, *OMAR_BANK)  # typed on the profile, never verified
        omar.pay_method = "direct_deposit"
        omar.save()
    with pytest.raises(EFTRefused) as caught:
        generate(ctx)
    assert caught.value.code == "eft.payroll.bank_not_verified"
    assert "Omar Haddad" in caught.value.text()
    assert [p["reason"] for p in caught.value.problems] == ["bank_unverified"]
    assert caught.value.problems[0]["reason_label"] == "Bank details not verified"
    with org_context(ctx["org"]):
        direct_deposit.submit(omar, *OMAR_BANK, ctx["dana"], "hr")
    with pytest.raises(EFTRefused) as caught:
        generate(ctx)
    assert caught.value.problems[0]["reason"] == "bank_pending"
    with org_context(ctx["org"]):
        assert not EFTFile.objects.exists()


def test_only_a_posted_run(ctx: dict[str, Any]) -> None:
    org = chart_org("Second Ltd.")
    team = payroll_team_for(org)
    run = approved_run(org, team)
    with pytest.raises(EFTRefused) as caught:
        payroll.generate(run, originator(org), team["dana"], today=TODAY)
    assert caught.value.code == "eft.payroll.not_posted"


def payroll_team_for(org: Any) -> dict[str, Any]:
    from numo9.accounts.models import User
    from numo9.rbac.models import ApprovalLimit
    from numo9.tenancy.models import OrganisationMember

    team: dict[str, Any] = {}
    for key, name, role, limit in (
        ("dana", "Dana Two", "payroll", "30000"),
        ("omar", "Omar Two", "owner", "50000"),
    ):
        user = User.objects.create_user(f"{key}@second.ca", name=name)
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
        with org_context(org):
            ApprovalLimit.objects.create(
                organisation=org, user=user, doc_type="pay_run", max_amount=Decimal(limit)
            )
        team[key] = user
    return team


def test_one_file_per_run_unless_recreated_with_a_reason(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)
    first = generate(ctx).file
    again = generate(ctx)
    assert not again.created and again.file == first
    with pytest.raises(EFTRefused) as caught:
        generate(ctx, regenerate=True)
    assert caught.value.code == "eft.payroll.reason_required"
    remade = generate(ctx, regenerate=True, reason="Bank rejected the file (wrong data centre)")
    assert remade.created and remade.file.file_creation_number == 2
    first.refresh_from_db()
    assert first.status == "superseded" and first.superseded_by == remade.file
    assert first.superseded_reason == "Bank rejected the file (wrong data centre)"
    assert payroll.current_file(ctx["run"]) == remade.file
    with org_context(ctx["org"]):
        actions = list(
            AuditEvent.objects.filter(action__startswith="eft.file.")
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == ["eft.file.generated", "eft.file.generated", "eft.file.superseded"]


def test_originator_must_be_an_active_payroll_one(ctx: dict[str, Any]) -> None:
    from numo9.eft.originators import archive

    verify(ctx, "maya", MAYA_BANK)
    payables = originator(ctx["org"], name="AP", purpose="payables", is_default=False)
    for chosen in (None, payables):
        with pytest.raises(EFTRefused) as caught:
            payroll.generate(ctx["run"], chosen, ctx["dana"], today=TODAY)
        assert caught.value.code == "eft.payroll.originator"
    archive(ctx["originator"])
    with pytest.raises(EFTRefused):
        generate(ctx)


def test_nothing_to_pay(ctx: dict[str, Any]) -> None:
    with pytest.raises(EFTRefused) as caught:
        generate(ctx)  # both on cheque
    assert caught.value.code == "eft.payroll.nothing_to_pay"


def test_values_the_format_cant_carry_are_listed_and_nothing_is_stored(
    ctx: dict[str, Any],
) -> None:
    verify(ctx, "maya", MAYA_BANK)
    too_big = Payment(
        amount=Decimal("123456789.00"),
        due_date=ctx["run"].pay_date,
        institution="004",
        transit="10001",
        account="9876501",
        payee_name="Maya Chen",
    )
    with (
        mock.patch.object(payroll, "payments", return_value=[too_big]),
        pytest.raises(EFTRefused) as caught,
    ):
        generate(ctx)
    assert caught.value.code == "eft.file.invalid_values"
    assert caught.value.problems[0]["code"] == "eft.amount.range"
    assert caught.value.problems[0]["payee"] == "Maya Chen"
    ctx["originator"].refresh_from_db()
    assert ctx["originator"].last_file_number == 0  # the number went back
    with org_context(ctx["org"]):
        assert not EFTFile.objects.exists()


def test_preview_without_bank_numbers(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)
    summary = payroll.preview(ctx["run"])
    assert summary["posted"] and summary["count"] == 1
    assert summary["total"] == f"{Decimal(line_of(ctx['run'], 'Maya').net):.2f}"
    assert summary["due_date"] == "2026-12-11" and summary["file"] is None
    assert [row["reason_label"] for row in summary["excluded"]] == ["Paid by cheque"]
    assert summary["originator"] == str(ctx["originator"].public_id)
    assert summary["originators"][0]["originator_id"] == "•••• 2345"
    assert summary["next_file_number"] == 1 and summary["blocking"] == []
    assert "9876501" not in str(summary) and "MPS0012345" not in str(summary)
    generate(ctx)
    after = payroll.preview(ctx["run"])
    assert after["file"]["file_creation_number"] == 1 and after["next_file_number"] == 2


def test_download_is_counted_and_audited(ctx: dict[str, Any]) -> None:
    verify(ctx, "maya", MAYA_BANK)
    made = generate(ctx).file
    with org_context(ctx["org"]):
        content = files.read(made, ctx["dana"])
        made.refresh_from_db()
        assert content == made.content.encode("ascii") and made.download_count == 1
        assert made.last_downloaded_at is not None
        event = AuditEvent.objects.get(action="eft.file.downloaded")
    assert event.meta["file"] == made.file_name and event.actor_user == ctx["dana"]


def test_audit_viewer_labels_and_scope() -> None:
    from numo9.audit.presenter import ACTION_LABELS
    from numo9.audit.query import SCOPES

    assert str(ACTION_LABELS["eft.file.generated"]) == "Direct-deposit / EFT file created"
    assert {"eft.file.superseded", "eft.file.downloaded"} <= set(ACTION_LABELS)
    assert SCOPES["eft"] == ("eft.EFTOriginator", "eft.EFTFile")
