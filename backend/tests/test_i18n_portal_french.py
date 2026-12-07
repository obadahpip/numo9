"""X-03-T12 — the client portal in French: ``i18n_report --area portal`` counts the frontend
``portal*`` messages and the gettext msgids of ``numo9/portal`` — **0 missing, 0 to review**; a
French text the same as the English is accepted only when it has no words of its own or is in
the reviewed ``i18n/same-in-french.json`` list; the portal's French strings render (compiled,
not fuzzy): feed titles, approvals, the revision badge.
"""

from __future__ import annotations

import json

import pytest
from django.utils import translation

from tools import i18n_report, i18n_sync
from tools.i18n_catalogs import FRONTEND_MESSAGES_DIR


def test_portal_area_has_no_missing_french() -> None:
    report = i18n_report.area_report("portal")
    assert report.total > 400  # frontend portal* ids + backend numo9/portal msgids
    assert (report.missing, report.needs_review) == (0, 0), report.examples
    assert i18n_report.main(["--area", "portal", "--fail-on-missing"]) == 0


def test_backend_portal_strings_are_compiled_french() -> None:
    with translation.override("fr-ca"):
        assert translation.gettext("Sign the engagement letter: %(title)s") == (
            "Signez la lettre de mission : %(title)s"
        )
        assert translation.gettext("Approve the tax payment: %(label)s").startswith("Approuvez")
        assert translation.gettext("Draft invoice") == "Facture brouillon"
        assert translation.gettext("Client portal") == "Portail client"
        assert (
            translation.gettext("Period %(start)s to %(end)s") == "Période du %(start)s au %(end)s"
        )


def test_same_as_english_only_by_design() -> None:
    same = json.loads(i18n_sync.SAME_IN_FRENCH_FILE.read_text(encoding="utf-8"))
    assert all(reason.strip() for surface in same.values() for reason in surface.values())
    entries = [
        i18n_sync.Entry("portalChat.title", "Messages", "Messages"),  # listed: a French word
        i18n_sync.Entry("portalHome.amountOnly", "{amount}", "{amount}"),  # no words
        i18n_sync.Entry("portalHome.unlisted", "Payments", "Payments"),  # English left in place
    ]
    state = i18n_sync.merge_state(entries, {})
    assert [state[e.key]["status"] for e in entries] == ["translated", "translated", "missing"]
    assert not i18n_sync.has_words("{label} ({count})") and i18n_sync.has_words("version {n}")


@pytest.mark.parametrize(
    ("key", "french"),
    [
        ("sales.revision.revised", "Révisée"),
        ("portalMoney.revisedTo", "Révisée → {number}"),
    ],
)
def test_revision_badges_in_french(key: str, french: str) -> None:
    catalogue = json.loads((FRONTEND_MESSAGES_DIR / "fr-CA.json").read_text(encoding="utf-8"))
    node = catalogue
    for part in key.split("."):
        node = node[part]
    assert node == french
