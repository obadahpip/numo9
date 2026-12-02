"""Billable expenses on purchase lines (J-03-T03): a bill line or an expense claim line flagged
**billable** is re-invoiced to a customer (``billable_customer``) for the line's project — both
required while the flag is on (model check and the API's refusal per line). When the line's
project has a customer and none is given, the project's customer is used.

``billable_row(line)`` — the API fields of a line (``billable``, ``billable_customer``
``{id, name}``); ``resolve_billable(lines, errors)`` — the payload's ``billable`` /
``billable_customer`` (public id) resolved on lines whose ``project`` is already a record, the
refusals added to ``errors["lines"][n]``. Billed lines (``numo9.timesheets`` links) keep the
flag: J-03 pulls them into invoices.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _


def billable_row(line: Any) -> dict[str, Any]:
    customer = line.billable_customer if getattr(line, "billable_customer_id", None) else None
    return {
        "billable": bool(getattr(line, "billable", False)),
        "billable_customer": None
        if customer is None
        else {"id": str(customer.public_id), "name": customer.display_name},
    }


def resolve_billable(lines: list[dict[str, Any]], errors: dict[str, Any]) -> None:
    """Resolve ``billable_customer`` on each line (in place) and refuse incomplete billable
    lines (module docstring)."""
    from numo9.contacts.models import Contact

    wanted = {x.get("billable_customer") for x in lines if x.get("billable_customer")}
    customers = {
        c.public_id: c
        for c in Contact.objects.filter(public_id__in=wanted, deleted_at__isnull=True)
    }
    for number, line in enumerate(lines):
        line.setdefault("billable", False)
        given = line.get("billable_customer")
        customer = customers.get(given) if given else None
        problems: dict[str, list[str]] = {}
        if given and customer is None:
            problems["billable_customer"] = [_("That customer doesn't exist.")]
        if line["billable"]:
            project = line.get("project")
            if customer is None and not given and project is not None:
                customer = project.contact if project.contact_id else None
            if project is None:
                problems["project"] = [_("A billable expense needs the project it is for.")]
            if customer is None and "billable_customer" not in problems:
                problems["billable_customer"] = [
                    _("A billable expense needs the customer it is billed to.")
                ]
        else:
            customer = None
        line["billable_customer"] = customer
        if problems:
            errors.setdefault("lines", {}).setdefault(str(number), {}).update(problems)
