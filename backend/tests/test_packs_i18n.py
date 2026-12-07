"""K-06-T12 / X-02-T38 — i18n of management packs.

Checked: the fr-ca Numo9 versions were seeded as placeholder drafts (K-06-T12). X-02-T38 replaced
them with the French wording (numo9.packs.wording_fr), published and pending client review, so a
French pack prints French wording. The pack's own labels are translated (the PDF's "Contents" and
watermark, long dates "1er janvier 2026"). Every K-06 backend message has a French translation in
fr_CA.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pytest
from django.utils import translation

from numo9.packs.placeholders import long_date
from numo9.packs.rendering import draft_watermark
from numo9.packs.sections import SectionContext, registry
from numo9.packs.template_models import EngagementTemplate
from numo9.packs.wording import NUMO9_V1
from numo9.packs.wording_fr import NUMO9_V1_FR
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.pack_helpers import YEAR, set_legal_name

pytestmark = pytest.mark.django_db
PO = Path(__file__).resolve().parents[1] / "locale" / "fr_CA" / "LC_MESSAGES" / "django.po"


def test_french_wording_is_published_pending_review() -> None:
    rows = {t.type: t for t in EngagementTemplate.objects.filter(scope="numo9", language="fr-ca")}
    assert set(rows) == {kind for kind, _n, _b in NUMO9_V1}
    for kind, name, body in NUMO9_V1_FR:
        row = rows[kind]
        assert (row.status, row.review_status) == ("published", "pending_client_review")
        assert (row.name, row.body, row.version) == (name, body, 1)


def test_french_pack_prints_the_french_wording() -> None:
    org = Organisation.objects.create(name="Refined")
    set_legal_name(org)
    section = registry.get("engagement_report")
    with org_context(org):
        content = section.render(
            SectionContext(org, YEAR, section.clean_options({"type": "review"}), language="fr-ca")
        ).as_dict()
    template = content["body"]["template"]
    assert template["version"] == 1 and template["scope"] == "numo9"
    assert EngagementTemplate.objects.get(public_id=template["id"]).language == "fr-ca"
    text = " ".join(b["text"] for b in content["body"]["blocks"])
    assert "1er janvier 2026" in text
    assert "NCME 2400" in text
    assert "conformément aux Normes comptables canadiennes pour les entreprises" in text


def test_pack_labels_in_french() -> None:
    assert draft_watermark("fr-ca") == "Brouillon — ne pas distribuer"
    assert long_date(dt.date(2026, 12, 31), "fr-ca") == "31 décembre 2026"
    with translation.override("fr-ca"):
        from django.utils.translation import gettext

        assert gettext("Key figures") == "Chiffres clés"
        assert gettext("Contents") == "Table des matières"


GETTEXT_CALLS = {"_", "gettext", "gettext_lazy", "pgettext", "pgettext_lazy", "ngettext"}


def _k06_msgids() -> set[str]:
    """Every literal message of the K-06 code (numo9/packs): gettext calls found with ``ast``."""
    import ast

    found: set[str] = set()
    for path in (Path(__file__).resolve().parents[1] / "numo9" / "packs").rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and node.args):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            arg = (
                node.args[1] if name.startswith("pgettext") and len(node.args) > 1 else node.args[0]
            )
            if (
                name in GETTEXT_CALLS
                and isinstance(arg, ast.Constant)
                and isinstance(arg.value, str)
            ):
                found.add(arg.value)
    return found


def _po_entries(text: str) -> dict[str, str]:
    """msgid → msgstr of the live (not obsolete) singular entries, continuation lines joined."""
    entries: dict[str, str] = {}
    for block in text.split("\n\n"):
        if block.lstrip().startswith("#~") or "msgid_plural" in block:
            continue
        match = re.search(r'^msgid ((?:".*"\n?)+)msgstr ((?:".*"\n?)+)', block + "\n", re.M)
        if match:

            def join(raw: str) -> str:
                return "".join(re.findall(r'"(.*)"', raw)).encode().decode("unicode_escape")

            entries[join(match.group(1))] = join(match.group(2))
    return entries


def test_every_k06_message_translated() -> None:
    # Looks the K-06 messages up by their source (numo9/packs) rather than by their place in the
    # catalogue: makemessages orders the catalogue by source file, so other deliverables' entries
    # (French for Phase 6) can sit between them.
    entries = _po_entries(PO.read_text(encoding="utf-8"))
    msgids = {m for m in _k06_msgids() if m in entries}
    assert len(msgids) >= 70
    missing = sorted(m for m in msgids if not entries[m])
    assert not missing, missing
