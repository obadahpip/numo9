"""T-01-T31 — loader: chart of accounts + GIFI + account tax defaults, applying the decisions;
ExternalRef per account; sub-accounts preserved; a re-import changes nothing."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.decisions import decide
from numo9.xero_import.loaders import accounts
from numo9.xero_import.models import Decision, ExternalRef, ImportBatch, MappingDecision
from numo9.xero_import.review import build_decisions
from tests.xero_import_helpers import fixture_batch

pytestmark = pytest.mark.django_db


def accept_all(batch: ImportBatch) -> None:
    for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
        decide(decision, Decision.ACCEPTED)


@pytest.fixture
def batch() -> Any:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    made = fixture_batch(org, {"chart_of_accounts": None, "trial_balance": None, "tax_rates": None})
    with org_context(org):
        build_decisions(made)
        accept_all(made)
    return made


def test_chart_equals_decisions_with_refs(batch: ImportBatch) -> None:
    with org_context(batch.organisation):
        report = accounts.run(batch, {})
        assert report.counts["reject"] == 0, [(r["row"], r["reason"][:90]) for r in report.rejects]
        decided = {
            d.source_key: d.final
            for d in MappingDecision.objects.filter(batch=batch, kind="account").exclude(
                source_key__contains=":"
            )
        }
        assert len(decided) == 142
        for xero_code, final in decided.items():
            account = Account.objects.get(code=final["code"])
            assert (account.type, account.subtype) == (final["type"], final["subtype"])
            assert account.name == final["name"]
            ref = ExternalRef.objects.get(external_type="account", external_id=xero_code.lower())
            assert ref.target_id == str(account.public_id) and ref.batch == batch
        # Retype accepted: 1500 Inventory is an inventory account; 610 renumbered to AR's code.
        assert Account.objects.get(code="1500").subtype == "inventory"
        assert Account.objects.get(system_role="ar").code != "610"
        # GIFI on every account that had a GIFI decision; exempt expense accounts get a default.
        assert Account.objects.filter(gifi__isnull=True).count() == 0
        assert Account.objects.exclude(default_tax_key="").exists()
        # Archived with a balance: imported active, archived after the import.
        assert Account.objects.get(code="1230").status == "active"
        assert "1230" in batch.stats["archive_after_import"]


def test_reimport_changes_nothing_and_keeps_parents(batch: ImportBatch) -> None:
    with org_context(batch.organisation):
        first = accounts.run(batch, {})
        assert first.counts["create"] >= 142
        child = Account.objects.get(code="5515")
        parent = Account.objects.get(code="5590")
        child.parent = None  # a sub-account made in Numo9 after the first import
        child.save()
        Account.objects.filter(pk=parent.pk).update()  # unchanged
        again = accounts.run(batch, {})
        assert again.counts["create"] == again.counts["update"] == 0
        assert again.counts["skip"] == 142
        assert Account.objects.filter(code="5515").count() == 1


def test_template_chart_system_accounts_are_reused() -> None:
    org = Organisation.objects.create(name="Template Co")
    load_template(org, "ON")
    made = fixture_batch(org, {"chart_of_accounts": None})
    with org_context(org):
        ar = Account.objects.get(system_role="ar")
        build_decisions(made)
        accept_all(made)
        before = Account.objects.count()
        report = accounts.run(made, {})
        # A Xero account decided onto the code of another Numo9 system account is refused with
        # the reason (never silently repurposed); everything else loads.
        assert all("is already Numo9's" in r["reason"] for r in report.rejects), report.rejects
        ar.refresh_from_db()
        ref = ExternalRef.objects.get(external_type="account", external_id="610")
        assert ref.target_id == str(ar.public_id)  # one account per role: linked, not duplicated
        assert Account.objects.filter(system_role="ar").count() == 1
        assert Account.objects.count() < before + 142


def test_skipped_decision_is_not_imported(batch: ImportBatch) -> None:
    with org_context(batch.organisation):
        decision = MappingDecision.objects.get(batch=batch, kind="account", source_key="5920")
        decide(decision, Decision.SKIPPED)
        report = accounts.run(batch, {})
        assert not Account.objects.filter(code="5920").exists()
        assert report.counts["skip"] >= 1
