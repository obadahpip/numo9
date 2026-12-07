"""Loader — contacts, through the B-03 contact import service (T-01-T32).

Each Xero contact is written with B-03's diff engine (``numo9.contacts.import_diff``): ``diff``
works out what the row changes — **a blank cell never clears a field** (gap-21) — and ``apply``
writes exactly that (the contact's own rules run on save). Which contact it is:

1. the contact linked to the ContactID (``ExternalRef`` ``contact``; a re-import updates in place,
   a renamed contact is renamed — never matched by name);
2. the contact the decision chose (``target``: "looks like … already in Numo9");
3. a contact without a ContactID: the one linked to its name key (``name:<key>``);
4. else a new contact with the decided roles.

**Duplicates** — a ``duplicate:<a>:<b>`` decision accepted as a merge links the second
ContactID to the first one's contact (one contact, both Xero IDs); skipped keeps both. The
contact decision's roles (confirmed on the review) are set; people beyond the primary one
(Person1…, unlimited) are added once each (matched on email, else name). Archived in Xero →
archived in Numo9. Unchanged → skip, so a re-import creates 0 and updates 0.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError

from numo9.contacts.import_diff import apply as apply_changes
from numo9.contacts.import_diff import diff
from numo9.contacts.import_normalise import normalise_row
from numo9.contacts.models import Contact, ContactPerson
from numo9.ledger.renumber import acting_as
from numo9.orgsettings.validators import normalise_phone

from .. import refs
from ..dryrun import LoaderReport
from ..models import DecisionKind, ExportType, ImportBatch
from . import common
from .common import LoadError, SourceRow

NAME = "contacts"
ORDER = 20
EXTERNAL_TYPE = "contact"


def key_of(row: SourceRow) -> str:
    contact_id = row.text("contact_id").lower()
    return contact_id or f"name:{common.name_key(row.text('name'))}"


def merges(batch: ImportBatch) -> dict[str, str]:
    """merged ContactID → survivor ContactID, for accepted merge decisions."""
    found: dict[str, str] = {}
    for key, decision in common.decisions(batch, DecisionKind.CONTACT).items():
        if not key.startswith("duplicate:") or decision.decision == "pending":
            continue
        chosen = common.answer_of(decision) or {}
        if chosen.get("action") == "merge":
            found[str(chosen["merged"]).lower()] = str(chosen["survivor"]).lower()
    return found


def b03_values(chosen: dict[str, Any]) -> dict[str, Any]:
    """The decision's values in B-03's field names (only what the row has)."""
    values = {
        k: v
        for k, v in (chosen.get("values") or {}).items()
        if k in ("display_name", "number", "currency", "bn", "tax_id") and v
    }
    people = chosen.get("people") or []
    primary = next((p for p in people if p.get("primary")), None)
    if primary:
        for field in ("email", "phone"):
            if primary.get(field):
                values[field] = primary[field]
    for part, value in (chosen.get("address") or {}).items():
        if part in ("line1", "line2", "city", "province", "postal_code", "country") and value:
            values[f"billing_{part}"] = value
    roles = chosen.get("roles")
    if roles:
        values["roles"] = ", ".join(sorted(roles))
    # B-03's normaliser: the same typed values (E.164 phones, postal codes, province codes…) a
    # contacts file gives, so a re-import compares like with like. A value it refuses is left out
    # (the parser already warned about it on the row); a missing name rejects the contact.
    normalised = normalise_row({k: str(v) for k, v in values.items()})
    for error in normalised.errors:
        if error.field == "display_name":
            raise LoadError(error.message)
    found = dict(normalised.values)
    if isinstance(found.get("phone"), str):
        try:
            found["phone"] = normalise_phone(found["phone"])  # as ContactPerson.save stores it
        except ValidationError:
            found.pop("phone")
    return found


def _people(contact: Contact, people: list[dict[str, str]]) -> bool:
    changed = False
    for person in people:
        if person.get("primary"):
            continue
        email = (person.get("email") or "").strip()
        first, last = (
            (person.get("first_name") or "").strip(),
            (person.get("last_name") or "").strip(),
        )
        if not (email or first or last):
            continue
        existing = ContactPerson.objects.filter(contact=contact, deleted_at__isnull=True)
        found = (
            existing.filter(email__iexact=email).exists()
            if email
            else existing.filter(first_name__iexact=first, last_name__iexact=last).exists()
        )
        if not found:
            ContactPerson(
                organisation=contact.organisation,
                contact=contact,
                first_name=first,
                last_name=last,
                email=email,
            ).save()
            changed = True
    return changed


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.CONTACTS):
        report.reject(file_name, row_no, reason)
    decided = common.decisions(batch, DecisionKind.CONTACT)
    merged = merges(batch)
    from ..mappers.contacts import map_contact, roles_from_documents

    roles = roles_from_documents(batch)
    for source in common.rows(batch, ExportType.CONTACTS):

        def write(row: SourceRow = source) -> str:
            key = key_of(row)
            decision = decided.get(key)
            if decision is not None and common.answer_of(decision) is None:
                return "skip"
            chosen = common.answer_of(decision) or map_contact(row.values, roles).as_suggestion()
            survivor = merged.get(key)
            if survivor:
                target = refs.target_of(Contact, EXTERNAL_TYPE, survivor)
                if target is not None:
                    common.link(batch, target, EXTERNAL_TYPE, key)
                    common.written(batch, row, target)
                    return "skip"  # merged into the survivor: no contact of its own
            contact = refs.target_of(Contact, EXTERNAL_TYPE, key)
            if contact is None and chosen.get("target"):
                contact = Contact.objects.filter(public_id=chosen["target"]).first()
            new = contact is None
            if contact is None:
                contact = Contact(organisation=batch.organisation, roles=["customer"])
                contact.created_by = person
            values = b03_values(chosen)
            if not new and values.get("roles"):
                values["roles"] = sorted(set(contact.roles) | set(values["roles"]))
            changes = diff(None if new else contact, values)
            if new or changes:
                apply_changes(contact, changes)
            added = _people(contact, chosen.get("people") or [])
            archived = (chosen.get("values") or {}).get("status") == "archived"
            if archived and not contact.is_archived:
                contact.archive()
                changes["status"] = ["active", "archived"]
            common.link(batch, contact, EXTERNAL_TYPE, key)
            common.written(batch, row, contact)
            if new:
                return "create"
            return "update" if changes or added else "skip"

        with acting_as(person):
            common.each(batch, report, source, write)
    return report
