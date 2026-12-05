"""Formula Registry services (H-11-T04, ADR-0014) — the public API other deliverables call.

Reading (figures):

- ``resolve(key, organisation=None, on=None)`` → the approved ``Formula`` that applies to the
  organisation on date ``on`` (default: today), or None: **organisation version → versions of the
  practices serving it (oldest assignment first) → platform version**; at each level the approved
  version with the latest ``effective_from`` not after ``on`` (then the highest version);
  drafts and retired versions are never used. Without an organisation: the platform only.
- ``require(key, …)`` — the same, ``FormulaNotFound`` when nothing applies.
- ``evaluate_version(formula, inputs)`` → ``FormulaResult`` (value, formula, inputs used): inputs
  checked against the declared ranges, then the safe evaluator.
- ``evaluate_formula(key, inputs, organisation=None, on=None)`` → ``require`` then
  ``evaluate_version``.

Writing (the admin, H-11-T06 / T11):

- ``create_draft(…)`` — a new draft, numbered after the owner's last version of the key;
  validated (``validation.validate``: schema, unknown variables, dry run); audited
  ``formulas.formula.created``;
- ``update_draft(formula, user, **fields)`` — drafts only (``formulas.not_draft``); validated;
  audited ``formulas.formula.updated`` with the changed fields;
- ``approve(formula, user)`` — drafts only, validated again, **approver ≠ author**
  (``formulas.self_approval``); in one transaction an approved version of the same key, owner and
  effective date is retired (``formulas.formula.retired``, ``superseded_by``) and the draft
  approved (``formulas.formula.approved``). ``system=True`` approves Numo9's seeded defaults
  without a person (data migrations only);
- ``retire(formula, user)`` — approved only; audited.

Audit events carry the owner's organisation or practice (platform versions: neither).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from .evaluator import evaluate
from .models import Formula, FormulaScope, FormulaStatus
from .validation import check_inputs, validate

#: Fields a draft may change through ``update_draft``.
DRAFT_FIELDS = (
    "name",
    "description",
    "expression",
    "inputs",
    "output_unit",
    "effective_from",
    "source_note",
)


class FormulaRefused(ValidationError):
    """A refused registry action: ``code`` is stable (``formulas.…``)."""


class FormulaNotFound(LookupError):
    """No approved version of the key applies (``key``, ``on``)."""

    def __init__(self, key: str, on: dt.date) -> None:
        super().__init__(f"No approved formula {key} applies on {on.isoformat()}.")
        self.key = key
        self.on = on


@dataclass(frozen=True)
class FormulaResult:
    value: Decimal
    formula: Formula
    inputs: dict[str, str] = field(default_factory=dict)

    @property
    def version_ref(self) -> dict[str, Any]:
        """What a consumer stores next to a figure (key, version, owner level, id)."""
        return version_ref(self.formula)


def version_ref(formula: Formula) -> dict[str, Any]:
    """What a consumer stores next to a figure and shows in a version banner ("Using EOQ formula
    v2 — Profitex, approved 12 Nov 2026"): id, key, version, name, level, owner's name (None for
    Numo9's), whether it is Numo9's default, approval time."""
    owner = formula.owner
    return {
        "id": str(formula.public_id),
        "key": formula.key,
        "version": formula.version,
        "name": formula.name,
        "scope": formula.scope,
        "owner": (str(getattr(owner, "name", "")) or None) if owner is not None else None,
        "is_default": formula.is_default,
        "approved_at": formula.approved_at.isoformat() if formula.approved_at else None,
    }


# ---- reading -------------------------------------------------------------------------------


def _today(organisation: Any) -> dt.date:
    if organisation is not None:
        from numo9.orgsettings.locks import local_date

        return local_date(organisation, timezone.now())
    return timezone.localdate()


def serving_practice_ids(organisation: Any) -> list[int]:
    """Practices actively assigned to the organisation, oldest assignment first."""
    from numo9.tenancy.models import PracticeAssignment

    return [
        int(pk)
        for pk in PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .order_by("created_at", "pk")
        .values_list("practice_id", flat=True)
    ]


def visible(organisation: Any) -> QuerySet[Formula]:
    """Every version an organisation may see: its own, its practices' and the platform's."""
    owners = Q(scope=FormulaScope.PLATFORM)
    if organisation is not None:
        owners |= Q(organisation=organisation)
        practices = serving_practice_ids(organisation)
        if practices:
            owners |= Q(practice_id__in=practices)
    return Formula.objects.filter(owners)


def _latest(rows: QuerySet[Formula], on: dt.date) -> Formula | None:
    return (
        rows.filter(status=FormulaStatus.APPROVED, effective_from__lte=on)
        .order_by("-effective_from", "-version")
        .first()
    )


def resolve(key: str, *, organisation: Any = None, on: dt.date | None = None) -> Formula | None:
    """See the module docstring."""
    day = on or _today(organisation)
    rows = Formula.objects.filter(key=key)
    if organisation is not None:
        found = _latest(rows.filter(organisation=organisation), day)
        if found is not None:
            return found
        for practice_id in serving_practice_ids(organisation):
            found = _latest(rows.filter(practice_id=practice_id), day)
            if found is not None:
                return found
    return _latest(rows.filter(scope=FormulaScope.PLATFORM), day)


def require(key: str, *, organisation: Any = None, on: dt.date | None = None) -> Formula:
    day = on or _today(organisation)
    found = resolve(key, organisation=organisation, on=day)
    if found is None:
        raise FormulaNotFound(key, day)
    return found


def evaluate_version(formula: Formula, inputs: Mapping[str, Any]) -> FormulaResult:
    """``formula`` on ``inputs``: ranges checked, then the safe evaluator (``FormulaError``)."""
    check_inputs(formula.inputs or [], inputs)
    used = {name: inputs[name] for name in formula.variables if name in inputs}
    value = evaluate(formula.expression, used)
    return FormulaResult(value, formula, {name: str(v) for name, v in used.items()})


def evaluate_formula(
    key: str, inputs: Mapping[str, Any], *, organisation: Any = None, on: dt.date | None = None
) -> FormulaResult:
    """The approved version of ``key`` for the organisation on ``on``, evaluated on ``inputs``."""
    return evaluate_version(require(key, organisation=organisation, on=on), inputs)


# ---- writing -------------------------------------------------------------------------------


def _refuse(message: str, code: str) -> FormulaRefused:
    return FormulaRefused(message, code=code)


def _audit(action: str, formula: Formula, user: Any, **meta: Any) -> None:
    from numo9.audit.service import record

    record(
        f"formulas.formula.{action}",
        obj=formula,
        organisation=formula.organisation,
        practice=formula.practice,
        object_label=f"{formula.label} — {formula.name}",
        meta={"key": formula.key, "version": formula.version, "scope": formula.scope, **meta},
        actor=user,
    )


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def owner_filter(*, organisation: Any = None, practice: Any = None) -> dict[str, Any]:
    if organisation is not None and practice is not None:
        raise ValueError("A formula belongs to one owner.")
    if organisation is not None:
        return {"organisation": organisation, "practice__isnull": True}
    if practice is not None:
        return {"practice": practice, "organisation__isnull": True}
    return {"scope": FormulaScope.PLATFORM}


def _lock_key(key: str) -> None:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"formulas:{key}"])


def next_version(key: str, *, organisation: Any = None, practice: Any = None) -> int:
    found = Formula.objects.filter(
        key=key, **owner_filter(organisation=organisation, practice=practice)
    ).aggregate(top=Max("version"))["top"]
    return int(found or 0) + 1


def create_draft(
    *,
    key: str,
    name: str,
    expression: str,
    inputs: Any,
    effective_from: dt.date,
    output_unit: str = "",
    description: str = "",
    source_note: str = "",
    organisation: Any = None,
    practice: Any = None,
    user: Any = None,
    is_default: bool = False,
) -> Formula:
    """A new draft version (module docstring)."""
    checked = validate(expression, inputs, key=key)
    scope = (
        FormulaScope.ORGANISATION
        if organisation is not None
        else FormulaScope.PRACTICE
        if practice is not None
        else FormulaScope.PLATFORM
    )
    with transaction.atomic():
        # One writer per key at a time: the version number is computed under a lock.
        _lock_key(key)
        formula = Formula(
            key=key,
            scope=scope,
            organisation=organisation,
            practice=practice,
            version=next_version(key, organisation=organisation, practice=practice),
            name=name.strip()[:200] or key,
            description=description,
            expression=expression.strip(),
            inputs=checked.inputs,
            output_unit=output_unit[:40],
            effective_from=effective_from,
            source_note=source_note,
            is_default=is_default,
            created_by=_person(user),
        )
        formula.save()
        _audit("created", formula, user, expression=formula.expression, unused=list(checked.unused))
    return formula


def new_version_from(formula: Formula, user: Any, **changes: Any) -> Formula:
    """A new draft of the same key and owner, starting from ``formula`` with ``changes``."""
    values = {name: getattr(formula, name) for name in DRAFT_FIELDS}
    values.update({k: v for k, v in changes.items() if k in DRAFT_FIELDS})
    return create_draft(
        key=formula.key,
        organisation=formula.organisation,
        practice=formula.practice,
        user=user,
        **values,
    )


def update_draft(formula: Formula, user: Any, **changes: Any) -> Formula:
    """Change a draft (module docstring)."""
    if formula.status != FormulaStatus.DRAFT:
        raise _refuse(
            _("Only a draft can be edited: create a new version instead."), "formulas.not_draft"
        )
    unknown = set(changes) - set(DRAFT_FIELDS)
    if unknown:
        raise ValueError(f"Not editable: {sorted(unknown)}")
    merged = {name: changes.get(name, getattr(formula, name)) for name in DRAFT_FIELDS}
    checked = validate(merged["expression"], merged["inputs"])
    merged["inputs"] = checked.inputs
    merged["expression"] = str(merged["expression"]).strip()
    diff = {
        name: [getattr(formula, name), value]
        for name, value in merged.items()
        if getattr(formula, name) != value
    }
    if not diff:
        return formula
    with transaction.atomic():
        for name, value in merged.items():
            setattr(formula, name, value)
        formula.save()
        from numo9.audit.service import record

        record(
            "formulas.formula.updated",
            obj=formula,
            organisation=formula.organisation,
            practice=formula.practice,
            object_label=f"{formula.label} — {formula.name}",
            changes=diff,
            meta={"key": formula.key, "version": formula.version},
            actor=user,
        )
    return formula


def approve(formula: Formula, user: Any = None, *, system: bool = False) -> Formula:
    """Approve a draft (module docstring)."""
    person = _person(user)
    if formula.status != FormulaStatus.DRAFT:
        raise _refuse(_("Only a draft can be approved."), "formulas.not_draft")
    if person is None and not system:
        raise _refuse(_("Sign in to approve a formula."), "formulas.approver")
    if person is not None and formula.created_by_id == person.pk:
        raise _refuse(
            _("You wrote this version: another person must approve it."),
            "formulas.self_approval",
        )
    validate(formula.expression, formula.inputs, key=formula.key)  # FormulaInvalid
    with transaction.atomic():
        locked = Formula.objects.select_for_update().get(pk=formula.pk)
        if locked.status != FormulaStatus.DRAFT:
            raise _refuse(_("Only a draft can be approved."), "formulas.not_draft")
        now = timezone.now()
        same_day = Formula.objects.select_for_update().filter(
            key=formula.key,
            status=FormulaStatus.APPROVED,
            effective_from=formula.effective_from,
            **owner_filter(organisation=formula.organisation, practice=formula.practice),
        )
        for previous in same_day:
            previous.status, previous.retired_at = FormulaStatus.RETIRED, now
            previous.save(update_fields=["status", "retired_at", "updated_at"])
            _audit("retired", previous, user, superseded_by=formula.version)
        formula.status = FormulaStatus.APPROVED
        formula.approved_by = person
        formula.approved_at = now
        formula.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
        _audit("approved", formula, user, effective_from=formula.effective_from)
    return formula


def retire(formula: Formula, user: Any) -> Formula:
    """Retire an approved version (kept for history; never used for figures again)."""
    if formula.status != FormulaStatus.APPROVED:
        raise _refuse(_("Only an approved version can be retired."), "formulas.not_approved")
    with transaction.atomic():
        formula.status, formula.retired_at = FormulaStatus.RETIRED, timezone.now()
        formula.save(update_fields=["status", "retired_at", "updated_at"])
        _audit("retired", formula, user)
    return formula


def history(formula: Formula) -> QuerySet[Formula]:
    """Every version of the formula's key for the same owner, newest first."""
    return Formula.objects.filter(
        key=formula.key,
        **owner_filter(organisation=formula.organisation, practice=formula.practice),
    ).order_by("-version")


__all__ = [
    "FormulaNotFound",
    "FormulaRefused",
    "FormulaResult",
    "approve",
    "create_draft",
    "evaluate_formula",
    "evaluate_version",
    "history",
    "new_version_from",
    "require",
    "resolve",
    "retire",
    "update_draft",
    "version_ref",
    "visible",
]
