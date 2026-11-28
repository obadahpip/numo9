"""F-05-T08 — create from line: a bank rule (F-04) or manual coding records the transaction,
matched on creation.

Acceptance (integration): the created transaction is matched immediately. Covered: manual coding
with tax, a review rule (draft posted at once), an auto-apply rule's existing coding, a transfer
to another account, and refusals (totals differ → 422 with nothing written, nothing to create
from, two ways at once, a reconciled line)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.models import (
    BankRuleAllocation,
    BankTransaction,
    BankTransactionStatus,
    StatementLine,
    StatementLineStatus,
)
from numo9.banking.reconciliation.create import Coding, create_from_line
from numo9.banking.rules.apply import code_line
from numo9.banking.transactions import MoneyLine, TaxPortion
from numo9.ledger.models import SystemRole
from numo9.tenancy.context import org_context
from tests.bank_rule_helpers import rule
from tests.reconciliation_helpers import books, line, refused

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _fee_rule(made: dict[str, Any], **fields: Any) -> Any:
    with org_context(made["org"]):
        item = rule(made["org"], "Fees", conditions=[("description", "contains", "fee")], **fields)
        BankRuleAllocation.objects.create(
            organisation=made["org"], rule=item, account=made["fees"], percent=D("100")
        )
    return item


def _stored(made: dict[str, Any], stmt: Any) -> StatementLine:
    with org_context(made["org"]):
        found: StatementLine = StatementLine.objects.get(pk=stmt.pk)
        return found


def test_manual_coding_is_matched_at_once(made: dict[str, Any]) -> None:
    stmt = line(made, "-113.00", "STAPLES 0042")
    coding = Coding(
        [
            MoneyLine(
                made["fees"], D("113.00"), taxes=[TaxPortion(SystemRole.ITC_RECEIVABLE, D("13.00"))]
            )
        ]
    )
    result = create_from_line(stmt, coding=coding, user=made["owner"])
    assert result.transaction is not None
    assert (result.transaction.kind, result.transaction.total, result.transaction.reference) == (
        "spend",
        D("113.00"),
        "STAPLES 0042",
    )
    assert result.match.source == "create" and result.match.kind == "one_to_one"
    stored = _stored(made, stmt)
    assert stored.reconciled and stored.status == StatementLineStatus.MATCHED
    assert stored.bank_transaction_id == result.transaction.pk


def test_review_rule_posts_its_draft_and_matches(made: dict[str, Any]) -> None:
    fees = _fee_rule(made)
    stmt = line(made, "-12.50", "MONTHLY FEE")
    result = create_from_line(stmt, rule=fees, user=made["owner"])
    assert result.transaction is not None
    assert result.transaction.status == BankTransactionStatus.POSTED
    stored = _stored(made, stmt)
    assert stored.reconciled and stored.applied_rule_id == fees.pk


def test_existing_auto_coding_is_matched(made: dict[str, Any]) -> None:
    fees = _fee_rule(made, auto_apply=True)
    stmt = line(made, "-7.00", "WIRE FEE")
    txn = code_line(stmt, fees, user=made["owner"])
    result = create_from_line(_stored(made, stmt), user=made["owner"])
    assert result.transaction is not None and result.transaction.pk == txn.pk
    assert _stored(made, stmt).reconciled


def test_transfer_from_line(made: dict[str, Any]) -> None:
    stmt = line(made, "-500.00", "TFR TO SAVINGS")
    result = create_from_line(stmt, transfer_account=made["savings"], user=made["owner"])
    assert result.transfer is not None
    assert (result.transfer.from_account, result.transfer.to_account) == (
        made["bank"],
        made["savings"],
    )
    assert result.match.total == D("-500.00")
    back = line(made, "200.00", "TFR FROM SAVINGS")
    moved = create_from_line(back, transfer_account=made["savings"], user=made["owner"]).transfer
    assert moved is not None and moved.from_account == made["savings"]


def test_refusals_write_nothing(made: dict[str, Any]) -> None:
    stmt = line(made, "-113.00", "STAPLES")
    with refused("banking.reconcile.difference", 422):
        create_from_line(
            stmt,
            coding=Coding([MoneyLine(made["fees"], D("100.00"))], tax_mode="no_tax"),
            user=made["owner"],
        )
    with org_context(made["org"]):
        assert BankTransaction.objects.count() == 0
    assert _stored(made, stmt).bank_transaction_id is None
    with refused("banking.reconcile.coding_required"):
        create_from_line(stmt, user=made["owner"])
    with refused("banking.reconcile.create_one_way"):
        create_from_line(
            stmt,
            coding=Coding([MoneyLine(made["fees"], D("113.00"))]),
            transfer_account=made["savings"],
            user=made["owner"],
        )
    create_from_line(
        stmt, coding=Coding([MoneyLine(made["fees"], D("113.00"))]), user=made["owner"]
    )
    with refused("banking.reconcile.line_matched", 409):
        create_from_line(
            _stored(made, stmt),
            coding=Coding([MoneyLine(made["fees"], D("113.00"))]),
            user=made["owner"],
        )
