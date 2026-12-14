"""French texts of manifests (W-02-T28): a manifest lint rule on top of the schema's required
``name.fr`` / ``description.fr`` — every app screen and the consent dialog read these texts, so
the French must be real text, not a placeholder:

- ``name.fr`` / ``description.fr`` blank (spaces only) → ``companion_apps.manifest.french_missing``;
- ``description.fr`` identical to ``description.en`` (an untranslated copy) →
  ``companion_apps.manifest.french_untranslated``. Names may be the same in both languages
  (brand names: "Numo9 Commerce").

Every scope the manifest asks for must also have its consent text in French: the scope labels
and descriptions are gettext messages of the public API catalogue; one without a French
translation in ``backend/locale/fr_CA`` → ``companion_apps.manifest.scope_untranslated``.
"""

from __future__ import annotations

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.public_api.scopes import SCOPES

from .manifest import Manifest, Problem

FRENCH_MISSING = "companion_apps.manifest.french_missing"
FRENCH_UNTRANSLATED = "companion_apps.manifest.french_untranslated"
SCOPE_UNTRANSLATED = "companion_apps.manifest.scope_untranslated"


def check_french(manifest: Manifest) -> list[Problem]:
    problems: list[Problem] = []
    for field in ("name", "description"):
        texts = getattr(manifest, field)
        if not texts.get("fr", "").strip():
            problems.append(
                Problem(f"{field}.fr", FRENCH_MISSING, _("Write the French text of this field."))
            )
    en, fr = manifest.description.get("en", "").strip(), manifest.description.get("fr", "").strip()
    if en and fr and en == fr:
        problems.append(
            Problem(
                "description.fr",
                FRENCH_UNTRANSLATED,
                _("The French description is a copy of the English one: translate it."),
            )
        )
    for n, name in enumerate(manifest.scopes, start=1):
        scope = SCOPES.get(name)
        if scope is None:
            continue  # the scope validator reports it
        english = (str(scope.label), str(scope.description))
        with translation.override("fr-ca"):
            french = (str(scope.label), str(scope.description))
        if french[0] == english[0] or french[1] == english[1]:
            problems.append(
                Problem(
                    f"scopes.{n}",
                    SCOPE_UNTRANSLATED,
                    _("%(scope)s has no French consent text yet: add it to the fr-CA catalogue.")
                    % {"scope": name},
                )
            )
    return problems


def install() -> None:
    from .registry import LINTERS

    if check_french not in LINTERS:
        LINTERS.append(check_french)
