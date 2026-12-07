"""Service catalogue service (O-01-T05): the only way services and their prices change.

- ``create_service(practice, user=…, price=…, **fields)`` — validates and saves a service with its
  first price (from today unless ``price_from`` is given);
- ``update_service(service, user=…, **changes)`` — changes the fields given (never the prices);
- ``archive_service`` / ``unarchive_service`` — archived services can't be bought
  (``ensure_purchasable``) but stay on historical engagements; ``delete_service`` refuses a
  service still referenced (``practice.service.in_use``, naming how many engagements — O-01-T13);
- ``schedule_price(service, amount, effective_from)`` — a price change from a date (today or
  later): the row in force that day is closed the day before and the new row starts open-ended;
  a future row starting the same day just changes its amount; a later future row must be removed
  first (``practice.price.later_exists``); past days are never rewritten (``practice.price.past``);
  ``remove_price(price)`` withdraws a future price and re-opens the one before it;
- ``price_on(service, day)`` — the price row in force on ``day`` (None when none);
- ``check_tax_code(practice, key, day)`` — a **sales** code of the practice's billing
  organisation in force on ``day`` (G-01 resolver), returned with a warning code. A practice whose
  billing organisation has no GST/HST (RT) registration in force — or no billing organisation —
  is not registered: the code is forced to ``sales.out_of_scope`` with the warning
  ``practice.service.not_registered``.

Refusals are ``ValidationError`` with ``{field: [error]}`` and stable codes (``practice.service.*``,
``practice.price.*``). Every change is audited by the models' ``AuditedModel`` diffs (O-01-T08).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Practice

from .models import CAD, Service, ServiceCategory, ServicePrice
from .settings import billing_organisation

OUT_OF_SCOPE = "sales.out_of_scope"
NOT_REGISTERED = "practice.service.not_registered"
EDITABLE = (
    "name",
    "code",
    "description",
    "category",
    "billing_type",
    "unit_label",
    "default_tax_code",
    "portal_visible",
    "deliverables",
    "request_template",  # O-03-T12
)
#: Who still uses a service: callables ``(service) -> int`` registered by the apps that
#: reference services (O-02 engagements). ``delete_service`` refuses while any count is > 0.
USAGE_COUNTERS: list[Any] = []


def register_usage_counter(counter: Any) -> None:
    if counter not in USAGE_COUNTERS:
        USAGE_COUNTERS.append(counter)


def _refuse(field: str, message: str, code: str) -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def today() -> dt.date:
    return timezone.localdate()


# ---- tax code -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class TaxCodeCheck:
    key: str
    warning: str = ""  # NOT_REGISTERED when the code was forced out of scope


def is_registered(practice: Practice, day: dt.date) -> bool:
    """Whether the practice's billing organisation has a GST/HST (RT) registration in force."""
    from numo9.tax.supply_context import registrations

    organisation = billing_organisation(practice)
    if organisation is None:
        return False
    return any(r.type == "rt" and r.active_on(day) for r in registrations(organisation))


def check_tax_code(practice: Practice, key: str, day: dt.date | None = None) -> TaxCodeCheck:
    from numo9.tax.resolver import TaxCodeExpired, TaxCodeUnknown, code_for

    day = day or today()
    key = (key or "").strip()
    if not key.startswith("sales."):
        raise _refuse(
            "default_tax_code",
            _("Choose a sales tax code — purchase codes can't be charged to clients."),
            "practice.service.tax_code_side",
        )
    if not is_registered(practice, day):
        return TaxCodeCheck(OUT_OF_SCOPE, NOT_REGISTERED)
    organisation = billing_organisation(practice)
    try:
        code_for(key, "sales", day, organisation)
    except (TaxCodeUnknown, TaxCodeExpired) as error:
        raise _refuse(
            "default_tax_code",
            _("%(code)s isn't a sales tax code in force on %(date)s in %(organisation)s.")
            % {"code": key, "date": day.isoformat(), "organisation": organisation},
            "practice.service.tax_code",
        ) from error
    return TaxCodeCheck(key)


# ---- prices -------------------------------------------------------------------------------------


def _amount(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value).replace(",", "").replace(" ", "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise _refuse(
            "amount", _("Enter the price as an amount, e.g. 350.00."), "practice.price.amount"
        ) from None
    if amount < 0 or amount >= Decimal("1e16"):
        raise _refuse("amount", _("A price is 0.00 or more."), "practice.price.amount")
    return amount


def _live_prices(service: Service) -> Any:
    return ServicePrice.objects.for_practice(service.practice_id).filter(
        service=service, deleted_at__isnull=True
    )


def price_on(service: Service, day: dt.date) -> ServicePrice | None:
    """The price row of ``service`` in force on ``day``, or None."""
    from django.db.models import Q

    found: ServicePrice | None = (
        _live_prices(service)
        .filter(effective_from__lte=day)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=day))
        .first()
    )
    return found


def next_price(service: Service, day: dt.date | None = None) -> ServicePrice | None:
    """The first price starting after ``day`` (the list's "next price" column)."""
    found: ServicePrice | None = (
        _live_prices(service)
        .filter(effective_from__gt=day or today())
        .order_by("effective_from")
        .first()
    )
    return found


def _save_price(row: ServicePrice) -> ServicePrice:
    try:
        with transaction.atomic():
            row.save()
    except IntegrityError:
        raise _refuse(
            "effective_from",
            _("Another price of this service is already in force on some of these days."),
            "practice.price.overlap",
        ) from None
    return row


@transaction.atomic
def schedule_price(
    service: Service,
    amount: Any,
    effective_from: dt.date | None = None,
    *,
    user: Any = None,
    first: bool = False,
) -> ServicePrice:
    """A price of ``service`` from ``effective_from`` (default today) — module docstring.
    ``first``: the first price of a new service, which may start on a past day (nothing is
    rewritten: the service had no price before)."""
    start = effective_from or today()
    value = _amount(amount)
    if start < today() and not (first and not _live_prices(service).exists()):
        raise _refuse(
            "effective_from",
            _("A price change starts today or later — past prices are never rewritten."),
            "practice.price.past",
        )
    Service.objects.for_practice(service.practice_id).select_for_update().get(pk=service.pk)
    later = _live_prices(service).filter(effective_from__gt=start).order_by("effective_from")
    if later.exists():
        raise _refuse(
            "effective_from",
            _("A later price starts on %(date)s: remove it first.")
            % {"date": later[0].effective_from.isoformat()},
            "practice.price.later_exists",
        )
    current = price_on(service, start)
    if current is not None and current.effective_from == start:
        if current.amount != value:
            current.amount = value
            current.save(update_fields=["amount", "updated_at"])
        return current
    if current is not None:
        current.effective_to = start - dt.timedelta(days=1)
        current.save(update_fields=["effective_to", "updated_at"])
    return _save_price(
        ServicePrice(
            practice_id=service.practice_id,
            service=service,
            amount=value,
            currency=CAD,
            effective_from=start,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
    )


@transaction.atomic
def remove_price(price: ServicePrice) -> None:
    """Withdraw a price that hasn't started yet; the price before it runs on again."""
    if price.effective_from <= today():
        raise _refuse(
            "effective_from",
            _("Only a price that hasn't started yet can be removed."),
            "practice.price.started",
        )
    if _live_prices(price.service).filter(effective_from__gt=price.effective_from).exists():
        raise _refuse(
            "effective_from",
            _("Remove the later prices first."),
            "practice.price.later_exists",
        )
    previous = (
        _live_prices(price.service)
        .filter(effective_to=price.effective_from - dt.timedelta(days=1))
        .first()
    )
    price.soft_delete()
    if previous is not None:
        previous.effective_to = None
        previous.save(update_fields=["effective_to", "updated_at"])


# ---- services -----------------------------------------------------------------------------------


def _category(practice: Practice, value: Any) -> ServiceCategory | None:
    if value in (None, ""):
        return None
    if isinstance(value, ServiceCategory):
        if value.practice_id != practice.pk:
            raise _refuse(
                "category", _("Choose one of the practice's categories."), "practice.category"
            )
        return value
    raise _refuse("category", _("Choose one of the practice's categories."), "practice.category")


def _validate(service: Service) -> list[str]:
    """Model rules + the tax code; returns warning codes."""
    warnings: list[str] = []
    errors: dict[str, list[ValidationError]] = {}
    try:
        with practice_context(service.practice):
            # Constraints are the database's (a taken code: practice.service.code_taken on save).
            service.full_clean(
                exclude=["practice", "created_by", "default_tax_code"],
                validate_constraints=False,
            )
    except ValidationError as error:
        errors.update(error.error_dict)
    try:
        checked = check_tax_code(service.practice, service.default_tax_code)
        service.default_tax_code = checked.key
        if checked.warning:
            warnings.append(checked.warning)
    except ValidationError as error:
        errors.update(error.error_dict)
    if errors:
        raise ValidationError(errors)
    return warnings


def suggest_code(practice: Practice) -> str:
    """The next free ``SVC-###`` code of the practice."""
    existing = set(
        Service.objects.for_practice(practice)
        .filter(deleted_at__isnull=True)
        .values_list("code", flat=True)
    )
    number = len(existing) + 1
    while f"SVC-{number:03d}" in existing:
        number += 1
    return f"SVC-{number:03d}"


def duplicate_names(service: Service) -> int:
    """Live services of the practice with the same name (warned, never refused)."""
    return (
        Service.objects.for_practice(service.practice_id)
        .filter(deleted_at__isnull=True, name__iexact=service.name)
        .exclude(pk=service.pk)
        .count()
    )


@dataclass
class Saved:
    service: Service
    warnings: list[str]


def _save_service(service: Service) -> None:
    try:
        with transaction.atomic():
            service.save()
    except IntegrityError:
        raise _refuse(
            "code",
            _("Another service already uses the code %(code)s.") % {"code": service.code},
            "practice.service.code_taken",
        ) from None


@transaction.atomic
def request_template_of(practice: Practice, value: Any) -> Any:
    """The practice's live document request template named by ``value`` (instance or public
    id), or None; another practice's or a removed one is refused (O-03-T12)."""
    from .models import DocumentRequestTemplate

    if value in (None, ""):
        return None
    if isinstance(value, DocumentRequestTemplate):
        found = value if value.practice_id == practice.pk and not value.deleted_at else None
    else:
        found = DocumentRequestTemplate._base_manager.filter(
            practice=practice, public_id=value, deleted_at__isnull=True
        ).first()
    if found is None:
        raise _refuse(
            "request_template",
            _("Choose one of the practice's document request templates."),
            "practice.template",
        )
    return found


def create_service(
    practice: Practice,
    *,
    user: Any = None,
    price: Any = None,
    price_from: dt.date | None = None,
    **fields: Any,
) -> Saved:
    unknown = set(fields) - set(EDITABLE) - {"seed_key"}
    if unknown:
        raise TypeError(f"Unknown service fields: {sorted(unknown)}")
    fields["category"] = _category(practice, fields.get("category"))
    if "request_template" in fields:
        fields["request_template"] = request_template_of(practice, fields["request_template"])
    service = Service(
        practice=practice,
        created_by=user if getattr(user, "is_authenticated", False) else None,
        **fields,
    )
    warnings = _validate(service)
    if price is None:
        message = _("Give the service a price (0.00 for free).")
        raise _refuse("amount", message, "practice.price.amount")
    amount = _amount(price)
    _save_service(service)
    schedule_price(service, amount, price_from or today(), user=user, first=True)
    if duplicate_names(service):
        warnings.append("practice.service.duplicate_name")
    return Saved(service, warnings)


@transaction.atomic
def update_service(service: Service, *, user: Any = None, **changes: Any) -> Saved:
    unknown = set(changes) - set(EDITABLE)
    if unknown:
        raise TypeError(f"Unknown service fields: {sorted(unknown)}")
    if "category" in changes:
        changes["category"] = _category(service.practice, changes["category"])
    if "request_template" in changes:
        changes["request_template"] = request_template_of(
            service.practice, changes["request_template"]
        )
    for name, value in changes.items():
        setattr(service, name, value)
    warnings = _validate(service)
    _save_service(service)
    if duplicate_names(service):
        warnings.append("practice.service.duplicate_name")
    return Saved(service, warnings)


def archive_service(service: Service) -> Service:
    if service.archived_at is None:
        service.archived_at = timezone.now()
        service.save(update_fields=["archived_at", "updated_at"])
    return service


def unarchive_service(service: Service) -> Service:
    if service.archived_at is not None:
        service.archived_at = None
        service.save(update_fields=["archived_at", "updated_at"])
    return service


def usage_count(service: Service) -> int:
    return sum(int(counter(service)) for counter in USAGE_COUNTERS)


def delete_service(service: Service) -> None:
    """Soft-delete an unused service; a used one is refused (archive it instead)."""
    used = usage_count(service)
    if used:
        raise ValidationError(
            _(
                "%(name)s is on %(count)d engagements, so it can't be deleted. Archive it instead:"
                " it stays on those engagements and can't be bought."
            )
            % {"name": service.name, "count": used},
            code="practice.service.in_use",
            params={"count": used},
        )
    with transaction.atomic():
        for price in _live_prices(service):
            price.soft_delete()
        service.soft_delete()


def ensure_purchasable(service: Service, day: dt.date | None = None) -> ServicePrice:
    """The price a purchase of ``service`` uses on ``day``; refused when archived or unpriced."""
    if service.deleted_at is not None or service.archived_at is not None:
        raise ValidationError(
            _("%(name)s is archived and can't be bought.") % {"name": service.name},
            code="practice.service.archived",
        )
    price = price_on(service, day or today())
    if price is None:
        raise ValidationError(
            _("%(name)s has no price on that day.") % {"name": service.name},
            code="practice.service.no_price",
        )
    return price


def is_purchasable(service: Service, day: dt.date | None = None) -> bool:
    try:
        ensure_purchasable(service, day)
    except ValidationError:
        return False
    return True
