"""Practice payroll access (N-10-T02): what a practice **Payroll specialist** may do in each
organisation they are assigned to.

A practice payroll specialist reaches an organisation through an active ``PracticeAssignment``
(A-01: assigned staff, or a practice group holding the organisation, V-02). Their permissions
there come from the system practice role ``payroll_specialist`` (A-03: the payroll and HR modules,
reports / documents / contacts read-only) — **passed through this organisation's own setting**
(``PracticePayrollAccess``) by the policy registered with the permission resolver
(``rbac.resolver.register_practice_role_policy``):

- ``GRANT_ONLY`` permissions — approving pay runs (the owner remains the approver unless the
  organisation delegates it) and revealing the full SIN (``payroll.sin.view``) — are **off**
  until the organisation grants them (``granted``);
- any other permission of the role's default set can be **withheld** by the organisation
  (``withheld``);
- with no setting the specialist gets the default set (the role's set minus ``GRANT_ONLY``).

Only that role is affected: the specialist's own organisation membership, organisation roles
given to them, practice admins and other practice roles keep their permissions. A delegated
approval still needs a pay-run **approval limit** (A-03-T07): limits set on the payroll
specialist role, or on the person, apply in the organisation like for anyone.

Permissions are resolved per request and never cached across requests, so a changed setting, a
revoked assignment or a suspended member takes effect on the next request (the A-01 sweep; risk
"leak via cached permissions").

``access_rows(organisation)`` lists every configurable permission with its default and whether it
is allowed now (the setting's screen, wireframe 512); ``set_access(organisation, granted,
withheld)`` validates and saves (audited).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.rbac.catalogue import Scope, catalogue
from numo9.rbac.system_roles import PROFILE_VIEW, system_role
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, PracticeRole

from .permissions import RUNS_APPROVE

ROLE = PracticeRole.PAYROLL_SPECIALIST.value
SIN_VIEW = "payroll.sin.view"
#: Off for practice payroll specialists until the organisation grants them (N-10 card).
GRANT_ONLY: frozenset[str] = frozenset({RUNS_APPROVE.key, SIN_VIEW})
#: Modules whose permissions the setting governs (the others in the role are read-only basics).
MODULES: frozenset[str] = frozenset({"payroll", "hr"})


class PracticeAccessError(ValidationError):
    """A refused setting: ``{field: [error]}`` with codes ``payroll.practice_access.*``."""


def role_keys() -> frozenset[str]:
    """The payroll specialist role's organisation permissions (its system rule, A-03)."""
    keys = system_role(Scope.PRACTICE, ROLE).permission_keys()
    return frozenset(k for k in keys if catalogue.get(k).scope == Scope.ORGANISATION)


def configurable() -> list[str]:
    """Permissions the organisation can grant or withhold: the role's payroll / HR ones."""
    return sorted(
        k for k in role_keys() if catalogue.get(k).module in MODULES and k != PROFILE_VIEW
    )


@dataclass(frozen=True)
class Setting:
    granted: frozenset[str]
    withheld: frozenset[str]


DEFAULT = Setting(frozenset(), frozenset())


def setting_of(organisation: Organisation) -> Setting:
    """The organisation's setting (defaults when it has none); always read from the database."""
    from .models import PracticePayrollAccess

    with org_context(organisation):
        row = PracticePayrollAccess.objects.filter(organisation=organisation).first()
    if row is None:
        return DEFAULT
    return Setting(frozenset(row.granted or ()), frozenset(row.withheld or ()))


def effective(keys: frozenset[str], setting: Setting) -> frozenset[str]:
    """``keys`` (the role's set) as the organisation allows them: grant-only ones only when
    granted, withheld ones never."""
    return frozenset(
        k
        for k in keys
        if (k not in GRANT_ONLY or k in setting.granted) and k not in setting.withheld
    )


def policy(organisation: Organisation, keys: frozenset[str]) -> frozenset[str]:
    """The resolver policy of the payroll specialist role (``register_practice_role_policy``)."""
    return effective(keys, setting_of(organisation))


def allowed_keys(organisation: Organisation) -> frozenset[str]:
    """What a practice payroll specialist may do in the organisation (organisation scope)."""
    return policy(organisation, role_keys())


def access_rows(organisation: Organisation) -> list[dict[str, Any]]:
    """Every configurable permission: label, module, default, allowed now, grant-only."""
    setting = setting_of(organisation)
    allowed = effective(role_keys(), setting)
    rows = []
    for key in configurable():
        permission = catalogue.get(key)
        rows.append(
            {
                "key": key,
                "label": str(permission.label),
                "module": permission.module,
                "grant_only": key in GRANT_ONLY,
                "default": key not in GRANT_ONLY,
                "allowed": key in allowed,
            }
        )
    rows.sort(key=lambda row: (row["grant_only"], row["module"], row["key"]))
    return rows


def _clean(values: Iterable[Any], allowed: set[str], field: str) -> list[str]:
    keys = sorted({str(v) for v in values})
    unknown = [k for k in keys if k not in allowed]
    if unknown:
        raise PracticeAccessError(
            {
                field: ValidationError(
                    _(
                        "%(keys)s can't be set here. Choose among the payroll specialist's "
                        "payroll and HR permissions."
                    )
                    % {"keys": ", ".join(unknown)},
                    code="payroll.practice_access.unknown_permission",
                )
            }
        )
    return keys


def set_access(
    organisation: Organisation, *, granted: Iterable[Any], withheld: Iterable[Any]
) -> Setting:
    """Save the organisation's setting (validated, audited); returns it."""
    from .models import PracticePayrollAccess

    options = set(configurable())
    clean_granted = _clean(granted, options & GRANT_ONLY, "granted")
    clean_withheld = _clean(withheld, options - GRANT_ONLY, "withheld")
    with org_context(organisation), transaction.atomic():
        row = (
            PracticePayrollAccess.objects.select_for_update()
            .filter(organisation=organisation)
            .first()
        )
        if row is None:
            row = PracticePayrollAccess(organisation=organisation)
        row.granted, row.withheld = clean_granted, clean_withheld
        row.save()
    return Setting(frozenset(clean_granted), frozenset(clean_withheld))


def register() -> None:
    """Hook the policy into the permission resolver (``PayrollConfig.ready``)."""
    from numo9.rbac.resolver import register_practice_role_policy

    register_practice_role_policy(ROLE, policy)
