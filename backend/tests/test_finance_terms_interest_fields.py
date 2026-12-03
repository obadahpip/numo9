"""FN-04-T02 — late-interest terms on the payment term (B-01): rate per month or per year, simple
or compound, grace days, minimum charge.

Acceptance: the migration applies and existing terms are unaffected — a term saved before the
migration (with 18 % late interest) keeps its rate as % a year, simple, no grace, no minimum, and
D-07 charges it exactly as before. Also: the annual equivalent (a monthly rate × 12); the range
checks in clean() and in the database (a monthly rate above 8.333 %, a negative minimum, a grace
period over 365 days, unknown period or method); changes are audited.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.audit.models import AuditEvent
from numo9.contacts.models import InterestMethod, InterestPeriod, PaymentTerm
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
D = Decimal
BEFORE = ("contacts", "0020_paymentterm_discount_tax_adjust")
NEW_COLUMNS = {
    "late_interest_period",
    "late_interest_method",
    "late_interest_grace_days",
    "late_interest_minimum",
}


def _columns() -> set[str]:
    with connection.cursor() as cursor:
        return {
            c.name
            for c in connection.introspection.get_table_description(cursor, "contacts_paymentterm")
        }


@pytest.mark.django_db(transaction=True)
def test_migration_applies_and_existing_terms_are_unaffected() -> None:
    org = Organisation.objects.create(name="Maple Leaf Supply Ltd.")
    with org_context(org):
        net_30 = PaymentTerm.objects.get(code="net_30")
        net_30.late_interest_pct = D("18")
        net_30.save()
        before = {
            row["code"]: row
            for row in PaymentTerm.objects.values(
                "code", "terms_type", "days", "discount_pct", "discount_days", "late_interest_pct"
            )
        }
    executor = MigrationExecutor(connection)
    executor.migrate([BEFORE])
    assert not NEW_COLUMNS & _columns()
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    assert _columns() >= NEW_COLUMNS
    with org_context(org):
        after = {
            row["code"]: row
            for row in PaymentTerm.objects.values(
                "code", "terms_type", "days", "discount_pct", "discount_days", "late_interest_pct"
            )
        }
        assert after == before  # nothing an existing term said has changed
        for term in PaymentTerm.objects.all():
            assert (
                term.late_interest_period,
                term.late_interest_method,
                term.late_interest_grace_days,
                term.late_interest_minimum,
            ) == (InterestPeriod.YEAR, InterestMethod.SIMPLE, 0, D("0.00"))
        net_30 = PaymentTerm.objects.get(code="net_30")
    assert net_30.late_interest_annual_pct == D("18")  # still 18 % a year for D-07


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Leaf Supply Ltd.")


def _term(org: Organisation, **fields: object) -> PaymentTerm:
    with org_context(org):
        fields.setdefault("name_i18n", {"en-ca": "Net 30 + interest"})
        item = PaymentTerm(organisation=org, **fields)
        item.save()
        return item


def test_monthly_rate_is_twelve_times_a_year(org: Organisation) -> None:
    term = _term(
        org,
        days=30,
        late_interest_pct=D("1.5"),
        late_interest_period=InterestPeriod.MONTH,
        late_interest_grace_days=15,
        late_interest_minimum=D("5.00"),
    )
    assert term.has_late_interest and term.late_interest_annual_pct == D("18.0")
    yearly = _term(org, days=45, late_interest_pct=D("24"), name_i18n={"en-ca": "Net 45 24"})
    assert yearly.late_interest_annual_pct == D("24")
    assert not _term(org, days=60, name_i18n={"en-ca": "Net 60 plain"}).has_late_interest


@pytest.mark.parametrize(
    ("fields", "field", "code"),
    [
        (
            {"late_interest_pct": D("9"), "late_interest_period": InterestPeriod.MONTH},
            "late_interest_pct",
            "contacts.payment_term.interest_range",
        ),
        (
            {"late_interest_minimum": D("-1")},
            "late_interest_minimum",
            "contacts.payment_term.interest_minimum",
        ),
        (
            {"late_interest_grace_days": 400},
            "late_interest_grace_days",
            "contacts.payment_term.interest_grace",
        ),
        ({"late_interest_period": "week"}, "late_interest_period", "invalid_choice"),
        ({"late_interest_method": "daily"}, "late_interest_method", "invalid_choice"),
    ],
)
def test_out_of_range_values_are_field_errors(
    org: Organisation, fields: dict[str, object], field: str, code: str
) -> None:
    with pytest.raises(ValidationError) as excinfo:
        _term(org, **fields)
    assert code in [e.code for e in excinfo.value.error_dict[field]]


@pytest.mark.parametrize(
    "update",
    [
        {"late_interest_pct": D("8.334"), "late_interest_period": "month"},
        {"late_interest_minimum": D("-0.01")},
        {"late_interest_grace_days": 366},
        {"late_interest_period": "week"},
        {"late_interest_method": "daily"},
    ],
)
def test_the_database_holds_the_ranges_too(org: Organisation, update: dict[str, object]) -> None:
    term = _term(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        PaymentTerm.objects.filter(pk=term.pk).update(**update)


def test_changes_are_audited(org: Organisation) -> None:
    term = _term(org)
    with org_context(org):
        term.late_interest_pct = D("1.5")
        term.late_interest_period = InterestPeriod.MONTH
        term.late_interest_grace_days = 15
        term.save()
        event = AuditEvent.objects.filter(object_type="contacts.PaymentTerm").latest("pk")
    assert event.action == "contacts.paymentterm.updated"
    assert event.changes["late_interest_period"] == ["year", "month"]
    assert event.changes["late_interest_grace_days"] == [0, 15]
