"""Merge-field registry and sandboxed rendering of letters (M-05-T03).

A template is plain text with **merge tags** ``{{ group.field }}`` — nothing else is interpreted:
no template language, no attribute access, no filters, no expressions. ``REGISTRY`` is the
whitelist; a tag that isn't in it is refused when the template is saved (``validate``) and can't
be rendered. Values are looked up by resolvers written here, formatted for the letter's language
(``26 Oct 2026`` / ``26 oct. 2026``; ``$65,000.00`` / ``65 000,00 $``) and HTML-escaped; a value
is inserted once and never read again as a template (a name containing ``{{ … }}`` stays text).

Groups (``GROUPS``): ``worker`` (names, address, province of employment, hire / termination
dates), ``position`` and ``manager`` (the primary assignment in force on the effective date,
M-02), ``salary`` (annual, hourly, pay frequency), ``dates`` (today, effective date, last day),
``org`` (organisation settings, A-05) and ``letter`` (signatory). **SIN, bank numbers and date of
birth are never merge fields** (``FORBIDDEN``: refused with their own message).

Salary has no home in the worker master yet: values typed in when generating (``inputs``) win,
else the **compensation provider** registered by payroll (``register_compensation_provider`` —
seam for N-02 / N-03, which own pay rates), else the field is missing (M-05-T06 lists it).

API: ``validate(text)`` → refusals; ``tags_in(text)``; ``MergeContext`` + ``resolve(context,
keys)`` → ``{key: str | None}``; ``missing_fields(texts, context)``; ``render_text`` /
``render_html``.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone, translation
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from numo9.documents.formatting import format_date, format_money

#: ``{{ … }}`` — anything between double braces is a tag (validated against the registry).
TAG = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
KEY = re.compile(r"^[a-z]+\.[a-z_]+$")
#: Template-language syntax that is never allowed in a letter.
BLOCK = re.compile(r"\{%|%\}|\{#|#\}")
GROUPS: tuple[str, ...] = ("worker", "position", "manager", "salary", "dates", "org", "letter")
#: Never merged into a letter (privacy by design, phase plan §3.1 rule 7).
FORBIDDEN: frozenset[str] = frozenset(
    {
        "worker.sin",
        "worker.sin_last3",
        "worker.bank",
        "worker.bank_account",
        "worker.bank_transit",
        "worker.bank_institution",
        "worker.date_of_birth",
    }
)
PAY_FREQUENCIES: dict[str, Promise] = {
    "weekly": _("every week"),
    "biweekly": _("every two weeks"),
    "semi_monthly": _("twice a month"),
    "monthly": _("every month"),
}


class MergeError(ValidationError):
    """A template refused for its tags (codes ``hrdocs.merge.…``)."""


# ---- context and compensation seam --------------------------------------------------------------


@dataclass(frozen=True)
class Compensation:
    """What the payroll side knows of a worker's pay on a day (N-02 / N-03)."""

    annual_salary: Decimal | None = None
    hourly_rate: Decimal | None = None
    pay_frequency: str = ""  # a PAY_FREQUENCIES key


CompensationProvider = Callable[[Any, dt.date], Compensation | None]
_providers: list[CompensationProvider] = []


def register_compensation_provider(provider: CompensationProvider) -> CompensationProvider:
    """Payroll registers how to read a worker's pay (first non-None answer wins)."""
    if provider not in _providers:
        _providers.append(provider)
    return provider


def unregister_compensation_provider(provider: CompensationProvider) -> None:
    if provider in _providers:
        _providers.remove(provider)


def compensation_for(worker: Any, day: dt.date) -> Compensation | None:
    for provider in _providers:
        found = provider(worker, day)
        if found is not None:
            return found
    return None


@dataclass
class MergeContext:
    """Everything a letter can draw from. ``inputs`` are the values typed in when generating
    (``salary.annual``, ``dates.effective``, ``letter.signatory_name`` …: ``INPUT_KEYS``)."""

    organisation: Any
    worker: Any = None
    language: str = "en-ca"
    inputs: dict[str, Any] = field(default_factory=dict)
    user: Any = None
    today: dt.date = field(default_factory=timezone.localdate)
    _cache: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def effective(self) -> dt.date:
        """The day position and pay are read on: the effective date typed in, else today."""
        return _as_date(self.inputs.get("dates.effective")) or self.today

    def memo(self, name: str, make: Callable[[], Any]) -> Any:
        if name not in self._cache:
            self._cache[name] = make()
        return self._cache[name]


def _as_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _as_amount(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value).replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


# ---- resolvers ----------------------------------------------------------------------------------


def _assignment(ctx: MergeContext) -> Any:
    if ctx.worker is None:
        return None

    def find() -> Any:
        from numo9.people.assignments import primary_on

        return primary_on(ctx.worker, ctx.effective)

    return ctx.memo("assignment", find)


def _settings(ctx: MergeContext) -> Any:
    def find() -> Any:
        from numo9.orgsettings.service import get_settings

        return get_settings(ctx.organisation)

    return ctx.memo("settings", find)


def _pay(ctx: MergeContext) -> Compensation | None:
    if ctx.worker is None:
        return None
    return ctx.memo("pay", lambda: compensation_for(ctx.worker, ctx.effective))  # type: ignore[no-any-return]


def _w(name: str) -> Callable[[MergeContext], Any]:
    return lambda ctx: getattr(ctx.worker, name, "") if ctx.worker is not None else None


def _first_name(ctx: MergeContext) -> Any:
    w = ctx.worker
    return (w.preferred_name or w.legal_first_name) if w is not None else None


def _city_line(city: str, province: str, postal: str) -> str:
    left = " ".join(x for x in (city, province) if x)
    return f"{left}  {postal}".strip() if postal else left


def _worker_address(ctx: MergeContext) -> Any:
    w = ctx.worker
    return "\n".join(x for x in (w.address_line1, w.address_line2) if x) if w else None


def _worker_city(ctx: MergeContext) -> Any:
    w = ctx.worker
    return _city_line(w.city, w.province, w.postal_code) if w else None


def _province_name(ctx: MergeContext) -> Any:
    from numo9.orgsettings.validators import Province

    w = ctx.worker
    if w is None or not w.province_of_employment:
        return None
    return str(Province(w.province_of_employment).label)


def _position_title(ctx: MergeContext) -> Any:
    a = _assignment(ctx)
    return a.position.title if a else None


def _department(ctx: MergeContext) -> Any:
    a = _assignment(ctx)
    return a.position.department.name if a else None


def _manager(ctx: MergeContext) -> Any:
    a = _assignment(ctx)
    return a.manager if a and a.manager_id else None


def _manager_name(ctx: MergeContext) -> Any:
    m = _manager(ctx)
    return m.legal_name if m else None


def _manager_title(ctx: MergeContext) -> Any:
    from numo9.people.assignments import primary_on

    def find() -> Any:
        m = _manager(ctx)
        found = primary_on(m, ctx.effective) if m else None
        return found.position.title if found else None

    return ctx.memo("manager_title", find)


def _salary_annual(ctx: MergeContext) -> Any:
    typed = _as_amount(ctx.inputs.get("salary.annual"))
    pay = _pay(ctx)
    return typed if typed is not None else (pay.annual_salary if pay else None)


def _salary_hourly(ctx: MergeContext) -> Any:
    typed = _as_amount(ctx.inputs.get("salary.hourly"))
    pay = _pay(ctx)
    return typed if typed is not None else (pay.hourly_rate if pay else None)


def _pay_frequency(ctx: MergeContext) -> Any:
    pay = _pay(ctx)
    key = str(ctx.inputs.get("salary.pay_frequency") or (pay.pay_frequency if pay else ""))
    return str(PAY_FREQUENCIES[key]) if key in PAY_FREQUENCIES else None


def _last_day(ctx: MergeContext) -> Any:
    typed = _as_date(ctx.inputs.get("dates.last_day"))
    return typed or (ctx.worker.termination_date if ctx.worker is not None else None)


def _signatory(ctx: MergeContext) -> Any:
    typed = str(ctx.inputs.get("letter.signatory_name") or "").strip()
    return typed or (getattr(ctx.user, "name", "") or None)


def _org_phone(ctx: MergeContext) -> Any:
    """Stored in E.164 (A-05); printed the Canadian way: ``(416) 555-0100``."""
    import phonenumbers

    raw = _settings(ctx).phone
    try:
        number = phonenumbers.parse(raw, "CA")
    except phonenumbers.NumberParseException:
        return raw
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.NATIONAL)


def _org_address(ctx: MergeContext) -> Any:
    s = _settings(ctx)
    part = s.address("mailing") if s.mailing_line1 else s.address("physical")
    return "\n".join(x for x in (part["line1"], part["line2"]) if x)


def _org_city(ctx: MergeContext) -> Any:
    s = _settings(ctx)
    part = s.address("mailing") if s.mailing_line1 else s.address("physical")
    return _city_line(part["city"], part["province"], part["postal_code"])


@dataclass(frozen=True)
class MergeField:
    key: str
    label: Promise
    resolver: Callable[[MergeContext], Any]
    kind: str = "text"  # text | date | money | multiline
    #: Can be typed in when generating (``MergeContext.inputs``).
    typed: bool = False

    @property
    def group(self) -> str:
        return self.key.split(".", 1)[0]


FIELDS: tuple[MergeField, ...] = (
    MergeField("worker.first_name", _("First name"), _first_name),
    MergeField("worker.last_name", _("Last name"), _w("legal_last_name")),
    MergeField("worker.full_name", _("Full legal name"), _w("legal_name")),
    MergeField("worker.employee_number", _("Employee number"), _w("employee_number")),
    MergeField("worker.email", _("Email"), _w("email")),
    MergeField("worker.address", _("Street address"), _worker_address, "multiline"),
    MergeField("worker.city_line", _("City, province and postal code"), _worker_city),
    MergeField("worker.province_name", _("Province of employment"), _province_name),
    MergeField("worker.hire_date", _("Hire date"), _w("hire_date"), "date"),
    MergeField("worker.termination_date", _("Termination date"), _w("termination_date"), "date"),
    MergeField("position.title", _("Position title"), _position_title),
    MergeField("position.department", _("Department"), _department),
    MergeField("manager.full_name", _("Manager's name"), _manager_name),
    MergeField("manager.title", _("Manager's position"), _manager_title),
    MergeField("salary.annual", _("Annual salary"), _salary_annual, "money", typed=True),
    MergeField("salary.hourly", _("Hourly rate"), _salary_hourly, "money", typed=True),
    MergeField("salary.pay_frequency", _("Pay frequency"), _pay_frequency, typed=True),
    MergeField("dates.today", _("Today's date"), lambda ctx: ctx.today, "date"),
    MergeField(
        "dates.effective",
        _("Effective date"),
        lambda ctx: _as_date(ctx.inputs.get("dates.effective")),
        "date",
        typed=True,
    ),
    MergeField("dates.last_day", _("Last day of work"), _last_day, "date", typed=True),
    MergeField("org.legal_name", _("Legal name"), lambda ctx: _settings(ctx).printed_name),
    MergeField(
        "org.display_name",
        _("Trading name"),
        lambda ctx: _settings(ctx).display_name or _settings(ctx).legal_name,
    ),
    MergeField("org.address", _("Street address"), _org_address, "multiline"),
    MergeField("org.city_line", _("City, province and postal code"), _org_city),
    MergeField("org.phone", _("Telephone"), _org_phone),
    MergeField("org.email", _("Email"), lambda ctx: _settings(ctx).email),
    MergeField("letter.signatory_name", _("Signatory's name"), _signatory, typed=True),
    MergeField(
        "letter.signatory_title",
        _("Signatory's title"),
        lambda ctx: str(ctx.inputs.get("letter.signatory_title") or "").strip() or None,
        typed=True,
    ),
)
REGISTRY: dict[str, MergeField] = {f.key: f for f in FIELDS}
#: The keys a generate request may type in.
INPUT_KEYS: frozenset[str] = frozenset(f.key for f in FIELDS if f.typed)
GROUP_LABELS: dict[str, Promise] = {
    "worker": _("Employee"),
    "position": _("Position"),
    "manager": _("Manager"),
    "salary": _("Salary"),
    "dates": _("Dates"),
    "org": _("Organisation"),
    "letter": _("Letter"),
}


# ---- validation ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Refusal:
    tag: str
    code: str
    message: str


def tags_in(text: str) -> list[str]:
    """The registry keys used in ``text``, in order of first use (unknown tags left out)."""
    seen: dict[str, None] = {}
    for match in TAG.finditer(text or ""):
        key = match.group(1).strip()
        if key in REGISTRY:
            seen.setdefault(key, None)
    return list(seen)


def validate(text: str) -> list[Refusal]:
    """Every problem with the tags of ``text`` (empty list = renderable)."""
    text = text or ""
    problems: list[Refusal] = []
    for match in BLOCK.finditer(text):
        problems.append(
            Refusal(
                match.group(0),
                "hrdocs.merge.syntax",
                str(_("Only merge tags like {{ worker.first_name }} can be used in a letter.")),
            )
        )
    for match in TAG.finditer(text):
        raw = match.group(1).strip()
        if raw in FORBIDDEN or raw.startswith(("worker.sin", "worker.bank")):
            problems.append(
                Refusal(
                    raw,
                    "hrdocs.merge.forbidden",
                    str(
                        _(
                            "{{ %(tag)s }} can't be used: SIN, bank numbers and date of birth "
                            "are never merged into a letter."
                        )
                        % {"tag": raw}
                    ),
                )
            )
        elif not KEY.match(raw) or raw not in REGISTRY:
            problems.append(
                Refusal(
                    raw,
                    "hrdocs.merge.unknown",
                    str(
                        _("{{ %(tag)s }} isn't a merge field. Pick one from the list.")
                        % {"tag": raw[:60]}
                    ),
                )
            )
    leftover = TAG.sub("", BLOCK.sub("", text))
    if "{{" in leftover or "}}" in leftover:
        problems.append(
            Refusal(
                "{{",
                "hrdocs.merge.unclosed",
                str(_("A merge tag isn't closed: write it as {{ group.field }}.")),
            )
        )
    return problems


def check(field_name: str, text: str) -> None:
    """Raise ``MergeError`` on the first refusal of ``text`` (model ``clean``)."""
    problems = validate(text)
    if problems:
        first = problems[0]
        raise MergeError(
            {field_name: ValidationError(first.message, code=first.code, params={"tag": first.tag})}
        )


# ---- values and rendering -----------------------------------------------------------------------


def _format(value: Any, kind: str, language: str) -> str | None:
    if value is None or value == "":
        return None
    if kind == "date" and isinstance(value, dt.date):
        return format_date(value, language)
    if kind == "money":
        amount = _as_amount(value)
        return None if amount is None else format_money(amount, language, code="")
    return str(value)


def resolve(context: MergeContext, keys: Iterable[str]) -> dict[str, str | None]:
    """Formatted values of ``keys`` in the context's language (None = missing)."""
    from numo9.tenancy.context import org_context

    values: dict[str, str | None] = {}
    with org_context(context.organisation), translation.override(context.language):
        for key in keys:
            merge_field = REGISTRY.get(key)
            if merge_field is None:
                raise KeyError(key)
            values[key] = _format(merge_field.resolver(context), merge_field.kind, context.language)
    return values


def render_text(text: str, values: Mapping[str, str | None]) -> str:
    """Plain-text rendering (email subject): one pass, values never re-read."""
    return TAG.sub(lambda m: values.get(m.group(1).strip()) or "", text or "")


def render_html(text: str, values: Mapping[str, str | None]) -> str:
    """The body as HTML paragraphs: the template text and every value are escaped; a blank
    line starts a paragraph, a newline (in the text or a multi-line value) is a line break."""

    def piece(chunk: str) -> str:
        out: list[str] = []
        last = 0
        for match in TAG.finditer(chunk):
            out.append(html.escape(chunk[last : match.start()]))
            out.append(html.escape(values.get(match.group(1).strip()) or ""))
            last = match.end()
        out.append(html.escape(chunk[last:]))
        return "".join(out).replace("\n", "<br>")

    paragraphs = re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n").strip())
    return "\n".join(f"<p>{piece(p)}</p>" for p in paragraphs if p.strip())


# ---- missing fields (M-05-T06) ------------------------------------------------------------------


@dataclass(frozen=True)
class MissingField:
    """A merge field the letter uses that has no value, with where to fix it."""

    key: str
    label: str
    group: str
    group_label: str
    typed: bool
    hint: str


def _hint(key: str, context: MergeContext) -> str:
    group = key.split(".", 1)[0]
    if group in ("position", "manager") and _assignment(context) is None:
        return str(
            _("%(name)s has no primary position on %(date)s.")
            % {
                "name": getattr(context.worker, "display_name", ""),
                "date": format_date(context.effective, context.language),
            }
        )
    if group == "manager":
        return str(_("Their position has no manager: set one on the Job & pay tab."))
    if key in INPUT_KEYS:
        return str(_("Type it in for this letter."))
    if group == "worker":
        return str(_("Add it on the employee's profile."))
    if group == "org":
        return str(_("Add it in the organisation settings."))
    return ""


def missing_fields(texts: Iterable[str], context: MergeContext) -> list[MissingField]:
    """The merge fields used in ``texts`` (subject and body) with no value, in order of use."""
    keys: dict[str, None] = {}
    for text in texts:
        for key in tags_in(text):
            keys.setdefault(key, None)
    values = resolve(context, keys)
    out: list[MissingField] = []
    with translation.override(context.language):
        for key in keys:
            if values[key]:
                continue
            merge_field = REGISTRY[key]
            out.append(
                MissingField(
                    key=key,
                    label=str(merge_field.label),
                    group=merge_field.group,
                    group_label=str(GROUP_LABELS[merge_field.group]),
                    typed=merge_field.typed,
                    hint=_hint(key, context),
                )
            )
    return out
