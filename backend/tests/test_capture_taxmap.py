"""E-05-T09 — tax mapping to G-01 codes via place of supply (G-02) and amount check.

Acceptance: an Ontario receipt with 13 % maps to the HST purchase code (purchase.ON.standard) —
from the place of supply when it agrees, and from the amounts when the place of supply says
otherwise. Also: Quebec GST + QST, a GST-only province, the supplier's address before the printed
province, a rate that fits no code (Low + note), nothing to check (Medium), and the stored item.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.capture.analysis import analyse
from numo9.capture.models import band
from numo9.contacts.models import Address, AddressKind
from numo9.orgsettings.service import get_settings
from numo9.tax.models import TaxCode
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import result_of
from tests.contact_helpers import contact

pytestmark = pytest.mark.django_db


def organisation(province: str) -> Organisation:
    made = Organisation.objects.create(name=f"Maple & Pine ({province})")
    with org_context(made):
        settings = get_settings(made)
        settings.physical_province = province
        settings.save()
    return made


def read(org: Organisation, *lines: str) -> Any:
    with org_context(org):
        return analyse(result_of(*lines), org)


ON_RECEIPT = (
    "Staples Canada ULC",
    "1 Yonge St, Toronto ON M5E 1E5",
    "Date 2026-11-14",
    "Subtotal $50.00",
    "HST 13 % $6.50",
    "TOTAL $56.50",
)


def test_an_ontario_receipt_with_13_percent_maps_to_the_hst_purchase_code() -> None:
    org = organisation("ON")
    proposal = read(org, *ON_RECEIPT)
    tax = proposal.extra["tax"]
    assert (tax["code"], tax["check"], tax["source"]) == (
        "purchase.ON.standard",
        "ok",
        "place_of_supply",
    )
    with org_context(org):
        code = TaxCode.objects.get(public_id=proposal.value("tax_code"))
    assert code.code == "purchase.ON.standard" and code.is_active_on(code.effective_from)
    assert band(proposal.fields["tax_code"].confidence) == "high"
    assert proposal.fields["tax_code"].raw_text == code.name


def test_the_amounts_win_over_a_place_of_supply_that_disagrees() -> None:
    org = organisation("QC")  # home QC; the receipt prints no address
    proposal = read(
        org, "Tim Hortons", "Date 2026-11-14", "Subtotal $50.00", "HST 13% $6.50", "Total $56.50"
    )
    tax = proposal.extra["tax"]
    assert (tax["code"], tax["check"], tax["source"]) == (
        "purchase.ON.standard",
        "amount",
        "amount",
    )
    assert band(proposal.fields["tax_code"].confidence) == "high"


def test_quebec_gst_and_qst() -> None:
    org = organisation("ON")
    proposal = read(
        org,
        "Bureau en Gros",
        "6173 rue Principale, Montreal QC",
        "Date 2026-11-14",
        "Sous-total 100,00 $",
        "TPS 5 % 5,00 $",
        "TVQ 9,975 % 9,98 $",
        "TOTAL 114,98 $",
    )
    assert proposal.extra["tax"]["code"] == "purchase.QC.standard"
    assert proposal.extra["tax"]["check"] == "ok"


def test_a_gst_only_province_prefers_the_printed_province() -> None:
    org = organisation("ON")
    proposal = read(
        org,
        "Home Depot of Canada Inc.",
        "12 Main St, Calgary AB",
        "Date 2026-11-14",
        "Subtotal 200.00",
        "GST 5% 10.00",
        "Total 210.00",
    )
    assert proposal.extra["tax"]["code"] == "purchase.AB.standard"


def test_the_supplier_address_comes_before_the_printed_province() -> None:
    org = organisation("ON")
    with org_context(org):
        supplier = contact(org, "Rona inc.", ["supplier"])
        Address(
            organisation=org,
            contact=supplier,
            kind=AddressKind.BILLING,
            country="CA",
            province="QC",
            city="Boucherville",
        ).save()
    proposal = read(
        org,
        "Rona inc.",
        "99 Main St, Toronto ON",  # a store address; the supplier is billed from Quebec
        "Date 2026-11-14",
        "Sous-total 100,00",
        "TPS 5 % 5,00",
        "TVQ 9,975 % 9,98",
        "TOTAL 114,98",
    )
    assert proposal.value("supplier") == str(supplier.public_id)
    assert proposal.extra["tax"] == {
        **proposal.extra["tax"],
        "code": "purchase.QC.standard",
        "check": "ok",
        "source": "place_of_supply",
    }


def test_a_rate_that_fits_no_code_is_low() -> None:
    org = organisation("ON")
    proposal = read(
        org,
        "Odd Shop",
        "Toronto ON",
        "Date 2026-11-14",
        "Subtotal 50.00",
        "Tax 7.77",
        "HST 7.77",
        "Total 57.77",
    )
    assert proposal.extra["tax"]["check"] == "mismatch"
    assert band(proposal.fields["tax_code"].confidence) == "low"
    assert "tax_rate_mismatch" in proposal.notes


def test_nothing_to_check_is_medium() -> None:
    org = organisation("ON")
    proposal = read(org, "Corner Store", "Date 2026-11-14", "Total 12.00")
    assert proposal.extra["tax"]["check"] == "unchecked"
    assert proposal.extra["tax"]["code"] == "purchase.ON.standard"  # the home province
    assert band(proposal.fields["tax_code"].confidence) == "medium"
