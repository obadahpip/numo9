"""E-05-T08 — supplier matching (BN / GST number → exact; name fuzzy) + create-supplier suggestion.

Acceptance: fixture suppliers are matched — by the BN printed in the GST/HST number, or by a name
like the contact's (accents, case and company forms ignored). Also: BN beats name, a merged contact
leads to the survivor, suppliers win ties, a failing check digit never matches by BN, other
organisations' contacts are never matched, near names are offered and an unknown supplier gets a
create-supplier suggestion prefilled from the document; the stored item keeps the match.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.capture import pipeline, providers, suppliers
from numo9.capture.analysis import analyse
from numo9.capture.providers.fixture import FixtureProvider
from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document, result_of
from tests.contact_helpers import contact

pytestmark = pytest.mark.django_db

BN = "123456782"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def staples(org: Organisation) -> Contact:
    with org_context(org):
        return contact(org, "Staples Canada", ["supplier"], legal_name="Staples Canada ULC", bn=BN)


@pytest.fixture
def bureau(org: Organisation) -> Contact:
    with org_context(org):
        return contact(org, "Bureau en Gros", ["supplier"])


def read(org: Organisation, *lines: str) -> Any:
    with org_context(org):
        return analyse(result_of(*lines), org)


def test_matched_by_bn(org: Organisation, staples: Contact, bureau: Contact) -> None:
    proposal = read(org, "Some Other Name Inc.", f"GST/HST No: {BN}RT0001", "Total $5.00")
    assert proposal.value("supplier") == str(staples.public_id)
    assert proposal.fields["supplier"].confidence == pytest.approx(0.99)
    assert proposal.extra["supplier"]["match"] == "bn"
    assert proposal.fields["supplier_name"].confidence >= 0.99  # the BN vouches for it


@pytest.mark.parametrize(
    "printed",
    ["BUREAU EN GROS", "Bureau en Gros Ltée", "Bureau-en-Gros inc.", "bureau en gros #2231"],
)
def test_matched_by_name(
    org: Organisation, staples: Contact, bureau: Contact, printed: str
) -> None:
    proposal = read(org, printed, "Facture 4821", "TOTAL 5,00 $")
    assert proposal.value("supplier") == str(bureau.public_id), printed
    assert proposal.extra["supplier"]["match"] == "name"


def test_the_fixture_set_suppliers_are_matched(org: Organisation) -> None:
    import json
    from pathlib import Path

    labels = json.loads(
        (Path(__file__).parent / "fixtures" / "capture" / "labels.json").read_text("utf-8")
    )
    with org_context(org):
        made = {}
        for label in labels.values():
            name = label["supplier_name"]
            if name not in made:
                made[name] = contact(org, name, ["supplier"])
        for label in list(labels.values())[:20]:
            proposal = analyse(
                result_of(label["supplier_name"].upper(), "Invoice # 1", "Total $1.00"), org
            )
            assert proposal.value("supplier") == str(made[label["supplier_name"]].public_id)


def test_bn_beats_name_and_bad_check_digits_never_match(
    org: Organisation, staples: Contact, bureau: Contact
) -> None:
    proposal = read(org, "Bureau en Gros", f"TPS: {BN} RT 0001")
    assert proposal.value("supplier") == str(staples.public_id)
    # 123456789 fails the check digit: matched by name, not by number
    proposal = read(org, "Bureau en Gros", "TPS: 123456789 RT 0001")
    assert proposal.extra["supplier"]["match"] == "name"


def test_a_merged_contact_leads_to_the_survivor(org: Organisation, staples: Contact) -> None:
    with org_context(org):
        old = contact(org, "Staples Old", ["supplier"])
        Contact.objects.filter(pk=old.pk).update(bn="046454286", merged_into=staples)
    proposal = read(org, "Staples Old", "GST No: 046454286 RT0001")
    assert proposal.value("supplier") == str(staples.public_id)


def test_suppliers_win_ties(org: Organisation) -> None:
    with org_context(org):
        customer = contact(org, "Rona inc.", ["customer"])
        supplier = contact(org, "Rona", ["supplier"])
    proposal = read(org, "RONA", "Total 1.00")
    assert proposal.value("supplier") == str(supplier.public_id) != str(customer.public_id)


def test_other_organisations_are_never_matched(org: Organisation) -> None:
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        contact(other, "Staples Canada", ["supplier"], bn=BN)
    proposal = read(org, "Staples Canada", f"GST No: {BN}RT0001")
    assert "supplier" not in proposal.fields
    assert proposal.extra["supplier"]["match"] == ""


def test_near_names_and_the_create_supplier_suggestion(org: Organisation, bureau: Contact) -> None:
    proposal = read(
        org,
        "Bureau Gross Distribution",
        "6173 rue Principale, Montreal QC",
        "No TPS: 897654321 RT0001",
        "TVQ: 1234567890TQ0001",
        "Facture 12",
        "TOTAL 5,00 $",
    )
    data = proposal.extra["supplier"]
    assert data["match"] == "" and "supplier" not in proposal.fields
    assert [c["name"] for c in data["candidates"]] == ["Bureau en Gros"]
    assert data["suggestion"] == {
        "display_name": "Bureau Gross Distribution",
        "bn": "",  # 897654321 fails the check digit: not proposed
        "province": "QC",
        "qst_number": "1234567890TQ0001",
        "roles": "supplier",
    }
    fresh = read(org, "Imprimerie Lemieux", f"TPS {BN} RT0001", "TOTAL 5,00 $")
    assert fresh.extra["supplier"]["suggestion"]["bn"] == BN


def test_similarity_ignores_company_forms_and_accents(org: Organisation) -> None:
    with org_context(org):
        hydro = contact(org, "Hydro-Québec", ["supplier"])
        found = suppliers.similar("HYDRO QUEBEC")
    assert found[0][0].pk == hydro.pk and found[0][1] >= 90


def test_the_item_keeps_the_match(
    org: Organisation, staples: Contact, s3: str, settings: Any
) -> None:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    data = b"%PDF-1.4 staples"
    provider.prepare(data, result_of("STAPLES", f"HST # {BN} RT0001", "TOTAL $5.00"))
    item = document(org, "s.pdf", data, store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
        assert job.field_map()["supplier"].value == str(staples.public_id)
        assert job.field_map()["supplier"].raw_text == "Staples Canada"
    provider.reset()
    assert (job.supplier_id, job.supplier_match) == (staples.pk, "bn")
    assert job.raw_result["supplier"]["contact_name"] == "Staples Canada"
