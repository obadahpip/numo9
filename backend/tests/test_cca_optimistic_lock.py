"""I-03-T18 — optimistic locking on the claim set: a save names the version it was made from; a
second save from the same version is refused (conflict) and the first one's claims are kept."""

from __future__ import annotations

import threading
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from numo9.assets.cca_claims import year_pools
from numo9.assets.cca_posting import (
    CCARefused,
    ClaimsInvalid,
    ensure_claim_set,
    post_claims,
    reopen_claims,
    save_claims,
)
from numo9.assets.models import CCAClaimSet
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .purchase_helpers import member

D = Decimal


def books() -> Any:
    org = org_with_chart()
    ni_500(org)
    full_claim_pools(org)
    return org


def claims_of(org: Any) -> dict[str, Decimal]:
    return {pool.class_no: pool.claim for pool in year_pools(org, 2026)}


@pytest.mark.django_db
def test_second_save_from_the_same_version_is_a_conflict_no_lost_update() -> None:
    org = books()
    alice = member(org, "alice@maple.ca", "owner")
    opened = ensure_claim_set(org, 2026).version
    assert opened == 1
    first = save_claims(org, 2026, {"8": D("500")}, version=opened, user=alice)
    assert first.version == 2 and first.changed_by == alice
    with pytest.raises(CCARefused) as conflict:
        save_claims(org, 2026, {"8": D("1000"), "10": D("0")}, version=opened)
    assert conflict.value.code == "tax.cca.conflict"
    assert "version 2" in conflict.value.messages[0]
    assert "alice@maple.ca" in conflict.value.messages[0] or "Alice" in conflict.value.messages[0]
    assert claims_of(org) == {"8": D("500.00"), "10": D("800.00")}  # the first save kept
    # Reloaded, the second person saves from the new version.
    second = save_claims(org, 2026, {"10": D("0")}, version=2, claim_max_even_if_loss=False)
    assert second.version == 3 and claims_of(org) == {"8": D("500.00"), "10": D("0.00")}


@pytest.mark.django_db
def test_invalid_claims_save_nothing_and_keep_the_version() -> None:
    org = books()
    ensure_claim_set(org, 2026)
    with pytest.raises(ClaimsInvalid) as invalid:
        save_claims(org, 2026, {"8": D("1001"), "10": D("-1"), "53": D("1")}, version=1)
    codes = {key: [e.code for e in errors] for key, errors in invalid.value.error_dict.items()}
    assert codes == {
        "8": ["tax.cca.claim_range"],
        "10": ["tax.cca.claim_range"],
        "53": ["tax.cca.unknown_class"],
    }
    with org_context(org):
        assert CCAClaimSet.objects.get(tax_year=2026).version == 1
    assert claims_of(org) == {"8": D("1000.00"), "10": D("800.00")}


@pytest.mark.django_db
def test_posting_and_reopening_move_the_version_and_posted_claims_are_read_only() -> None:
    org = books()
    posted = post_claims(org, 2026)
    assert posted.version == 2
    with pytest.raises(CCARefused) as read_only:
        save_claims(org, 2026, {"8": D("0")}, version=2)
    assert read_only.value.code == "tax.cca.posted"
    reopened = reopen_claims(org, 2026, reason="Keep UCC for next year")
    assert reopened.version == 3
    with pytest.raises(CCARefused):
        save_claims(org, 2026, {"8": D("0")}, version=2)  # opened before the reopen
    assert save_claims(org, 2026, {"8": D("0")}, version=3).version == 4


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_saves_exactly_one_wins() -> None:
    org = books()
    version = ensure_claim_set(org, 2026).version
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def save(amount: str) -> None:
        try:
            barrier.wait()
            save_claims(org, 2026, {"8": D(amount)}, version=version)
            outcomes.append(f"saved {amount}")
        except CCARefused as error:
            outcomes.append(str(error.code))
        finally:
            connection.close()

    threads = [threading.Thread(target=save, args=(a,)) for a in ("300", "700")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(o.split()[0] for o in outcomes) == ["saved", "tax.cca.conflict"]
    winner = next(o for o in outcomes if o.startswith("saved")).split()[1]
    assert claims_of(org)["8"] == D(winner)
    with org_context(org):
        assert CCAClaimSet.objects.get(tax_year=2026).version == version + 1
