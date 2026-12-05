"""The organisation's corporate tax profile (G-08-T03).

``profile_of(organisation)`` — the saved profile or an unsaved default (CCPC, 100 % of the
business limit, no reduction); ``allocations_of(organisation)`` — ``(province, percent)`` pairs,
the saved allocations or 100 % to the organisation's province (A-05 ``physical_province``,
Ontario when unknown); ``save_profile(organisation, values, allocations, user)`` writes the profile
and replaces its allocations in one transaction. Refused (``CorptaxError``, nothing saved):

- allocations that don't total exactly 100 % (``tax.corporate.allocation_total``, naming the
  total), a province twice (``tax.corporate.allocation_duplicate``), a jurisdiction that isn't a
  province or territory (``tax.corporate.allocation_province``), an allocation ≤ 0 or > 100;
- a share or reduction outside 0 … 100 (``tax.corporate.percent_range``);
- a provision account of the wrong kind: the expense account must be an expense account, the
  payable a liability (``tax.corporate.account_kind``).

Every change is audited (AuditedModel); call it inside or outside the organisation's context.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import PROVINCES, CorptaxError, ProvinceAllocation, TaxProfile

HUNDRED = Decimal("100.00")


def profile_of(organisation: Any) -> TaxProfile:
    """The saved profile, or an unsaved default."""
    with org_context(organisation):
        found: TaxProfile | None = (
            TaxProfile.objects.select_related("expense_account", "payable_account").filter().first()
        )
    return found if found is not None else TaxProfile(organisation=organisation)


def home_province(organisation: Any) -> str:
    from numo9.orgsettings.service import get_settings

    with org_context(organisation):
        province = str(get_settings(organisation).physical_province or "ON").upper()
    return province if province in PROVINCES else "ON"


def allocations_of(organisation: Any) -> list[tuple[str, Decimal]]:
    """The provinces of permanent establishment and their allocation % (module docstring)."""
    profile = profile_of(organisation)
    if profile.pk is not None:
        with org_context(organisation):
            rows = list(
                ProvinceAllocation.objects.filter(
                    profile=profile, deleted_at__isnull=True
                ).values_list("province", "percent")
            )
        if rows:
            return [(province, Decimal(percent)) for province, percent in rows]
    return [(home_province(organisation), HUNDRED)]


def check_allocations(allocations: list[tuple[str, Decimal]]) -> None:
    """Refuse allocations that aren't provinces, repeat one or don't total 100 %."""
    seen: set[str] = set()
    for province, percent in allocations:
        if province not in PROVINCES:
            raise CorptaxError.on(
                "allocations",
                _("%(code)s isn't a province or territory.") % {"code": province},
                "tax.corporate.allocation_province",
            )
        if province in seen:
            raise CorptaxError.on(
                "allocations",
                _("%(code)s is listed twice.") % {"code": province},
                "tax.corporate.allocation_duplicate",
            )
        seen.add(province)
        if not Decimal(0) < Decimal(percent) <= HUNDRED:
            raise CorptaxError.on(
                "allocations",
                _("Each allocation must be more than 0 % and at most 100 %."),
                "tax.corporate.percent_range",
            )
    total = sum((Decimal(percent) for _p, percent in allocations), Decimal(0))
    if allocations and total != HUNDRED:
        raise CorptaxError.on(
            "allocations",
            _("Allocation must total 100 %% (now %(total)s %%).") % {"total": f"{total:.2f}"},
            "tax.corporate.allocation_total",
        )


def check_account(account: Any, field: str) -> None:
    from numo9.ledger.models import AccountType

    if account is None:
        return
    wanted = AccountType.EXPENSE if field == "expense_account" else AccountType.LIABILITY
    if account.type != wanted:
        raise CorptaxError.on(
            field,
            _("Choose an account of type %(type)s.") % {"type": str(wanted.label).lower()},
            "tax.corporate.account_kind",
        )


FIELDS = (
    "ccpc",
    "business_limit_share",
    "business_limit_reduction",
    "associated_group_note",
    "first_tax_year_start",
    "expense_account",
    "payable_account",
)


def save_profile(
    organisation: Any,
    values: dict[str, Any],
    allocations: list[tuple[str, Decimal]] | None = None,
    *,
    user: Any = None,
) -> TaxProfile:
    """Write the profile and (when given) replace its allocations (module docstring)."""
    from django.db import transaction

    for name in ("business_limit_share", "business_limit_reduction"):
        if name in values and not Decimal(0) <= Decimal(values[name]) <= HUNDRED:
            raise CorptaxError.on(
                name, _("Enter a percentage from 0 to 100."), "tax.corporate.percent_range"
            )
    for name in ("expense_account", "payable_account"):
        if name in values:
            check_account(values[name], name)
    if allocations is not None:
        check_allocations(allocations)
    with org_context(organisation), transaction.atomic():
        profile = profile_of(organisation)
        if profile.pk is not None:
            profile = TaxProfile._base_manager.select_for_update().get(pk=profile.pk)
        for name in FIELDS:
            if name in values:
                setattr(profile, name, values[name])
        if profile.pk is None and getattr(user, "is_authenticated", False):
            profile.created_by = user
        profile.save()
        if allocations is not None:
            existing = {
                row.province: row for row in ProvinceAllocation.objects.filter(profile=profile)
            }
            wanted = dict(allocations)
            for province, row in existing.items():
                if province not in wanted:
                    row.soft_delete()
            for province, percent in allocations:
                row = existing.get(province) or ProvinceAllocation(
                    organisation=organisation, profile=profile, province=province
                )
                if row.pk is None or Decimal(row.percent) != Decimal(percent):
                    row.percent = Decimal(percent)
                    row.save()
        from .versions import mark_stale

        mark_stale(organisation, None, "profile")
        return profile


__all__ = ["allocations_of", "check_allocations", "home_province", "profile_of", "save_profile"]
