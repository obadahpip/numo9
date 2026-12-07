"""Contact mapper (T-01-T21): Xero contacts → Numo9 contacts, matched on Xero's ContactID.

For every contact row:

- **match** — the ``ExternalRef`` of its ContactID (T-01-T06) finds the contact a previous import
  made, **never the name** (gap #21: Xero matches by name, so a renamed contact becomes a
  duplicate). Without a link, B-01's duplicate finder (``contacts.duplicates.find_duplicates``:
  BN, tax ID, email, name) proposes the existing contact it is most likely to be;
- **action** — ``create`` (new), ``update`` (the fields that differ, ``changes``) or ``unchanged``;
  **blank cells never clear a field** (Xero's import deletes data for blank columns, teardown
  §3.3) — an empty cell is "no information", so re-importing the same file changes nothing;
- **roles** — inferred from the batch's documents (sales → customer, bills → supplier, both),
  shown for an explicit confirmation; without documents: customer, flagged;
- **province** from the address (``PORegion``: code or name, English or French), **currency**
  (``DefaultCurrency``, CAD by default), **BN** from a Canadian tax number (9 digits, the RT
  account's root) else the tax ID;
- **people** — the primary person (FirstName / LastName / EmailAddress) and every
  ``Person<n>FirstName`` … column: as many as the file has (Xero stops at 5).

**Duplicates in the file** — two rows with different ContactIDs and the same name, email or
tax number are proposed as a pair to merge or keep (``duplicate:<id>:<id>`` decisions).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from django.utils.translation import gettext as _

from numo9.contacts.duplicates import find_duplicates, name_key, tax_id_key
from numo9.contacts.import_normalise import province_code
from numo9.contacts.models import Address, Contact

from .. import refs
from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows

EXTERNAL_TYPE = "contact"
_PERSON = re.compile(r"^person(\d+)_(first_name|last_name|email)$")
_BN = re.compile(r"^(\d{9})(RT\d{4})?$")


@dataclass
class ContactProposal:
    key: str  # ContactID, or "name:<name key>" without one
    action: str  # create | update | unchanged
    values: dict[str, Any]
    address: dict[str, str]
    people: list[dict[str, str]]
    roles: list[str]
    roles_inferred: bool
    target: str = ""  # the existing contact's public id
    changes: dict[str, list[Any]] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)

    def as_suggestion(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "values": self.values,
            "address": self.address,
            "people": self.people,
            "roles": self.roles,
            "roles_inferred": self.roles_inferred,
            "target": self.target,
            "changes": self.changes,
        }


@dataclass(frozen=True)
class DuplicatePair:
    first: str
    second: str
    name: str
    reasons: tuple[str, ...]


COUNTRIES = {"canada": "CA", "united states": "US", "usa": "US", "united kingdom": "GB"}


def country_code(text: str) -> str:
    value = text.strip()
    return COUNTRIES.get(value.casefold(), value.upper() if len(value) == 2 else value)


def _bn_and_tax_id(tax_number: str) -> tuple[str, str]:
    compact = tax_id_key(tax_number)
    found = _BN.match(compact)
    return (found.group(1), "") if found else ("", tax_number.strip())


def contact_values(
    row: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, str], list[dict[str, str]]]:
    """(contact fields, billing address, people) of a row — only what the row says."""
    bn, tax_id = _bn_and_tax_id(str(row.get("tax_number") or ""))
    values: dict[str, Any] = {
        "display_name": row.get("name") or "",
        "number": row.get("account_number") or "",
        "currency": (str(row.get("currency") or "")).upper(),
        "bn": bn,
        "tax_id": tax_id,
        "status": "archived" if row.get("status") == "archived" else "",
    }
    region = str(row.get("region") or "")
    address = {
        "line1": str(row.get("address_line1") or ""),
        "line2": str(row.get("address_line2") or ""),
        "city": str(row.get("city") or ""),
        "province": (province_code(region) or "") if region else "",
        "region": "" if region and province_code(region) else region,
        "postal_code": str(row.get("postal_code") or ""),
        "country": country_code(str(row.get("country") or "")),
        "attention": str(row.get("attention") or ""),
    }
    people: list[dict[str, str]] = []
    primary = {
        "first_name": str(row.get("first_name") or ""),
        "last_name": str(row.get("last_name") or ""),
        "email": str(row.get("email") or ""),
        "phone": str(row.get("phone") or ""),
    }
    if any(primary.values()):
        people.append({**primary, "primary": "yes"})
    extra: dict[int, dict[str, str]] = defaultdict(dict)
    for key, value in row.items():
        found = _PERSON.match(str(key))
        if found and value:
            extra[int(found.group(1))][found.group(2)] = str(value)
    people += [extra[n] for n in sorted(extra)]
    return (
        {k: v for k, v in values.items() if v},
        {k: v for k, v in address.items() if v},
        people,
    )


def roles_from_documents(batch: ImportBatch) -> dict[str, set[str]]:
    """ContactID / name key → roles seen on the batch's sales invoices and bills."""
    seen: dict[str, set[str]] = defaultdict(set)
    for export_type, role in (
        (ExportType.SALES_INVOICES, "customer"),
        (ExportType.BILLS, "supplier"),
    ):
        for row in parsed_rows(batch, export_type):
            for key in (
                row.get("contact_id"),
                f"name:{name_key(str(row.get('contact_name', '')))}",
            ):
                if key:
                    seen[str(key).lower()].add(role)
    return seen


def _compare(
    contact: Contact, values: Mapping[str, Any], address: Mapping[str, str]
) -> dict[str, list[Any]]:
    changes: dict[str, list[Any]] = {}
    for key, new in values.items():
        if key == "status":
            old = "archived" if contact.status == "archived" else ""
        else:
            old = getattr(contact, key, "")
        if (old or "") != new:  # blank cells never reach here: they never clear a field
            changes[key] = [old, new]
    billing = Address.objects.filter(
        contact=contact, kind="billing", deleted_at__isnull=True
    ).first()
    for key, new in address.items():
        old = getattr(billing, key, "") if billing else ""
        if (old or "") != new:
            changes[f"address.{key}"] = [old, new]
    return changes


def map_contact(row: Mapping[str, Any], roles: Mapping[str, set[str]]) -> ContactProposal:
    values, address, people = contact_values(row)
    contact_id = str(row.get("contact_id") or "").strip().lower()
    key = contact_id or f"name:{name_key(str(row.get('name', '')))}"
    found_roles = (
        roles.get(contact_id) or roles.get(f"name:{name_key(str(row.get('name', '')))}") or set()
    )
    proposal = ContactProposal(
        key=key,
        action="create",
        values=values,
        address=address,
        people=people,
        roles=sorted(found_roles) or ["customer"],
        roles_inferred=bool(found_roles),
    )
    if not found_roles:
        proposal.reasons.append(_("No invoice or bill names this contact: confirm its role."))
    existing = refs.target_of(Contact, EXTERNAL_TYPE, contact_id) if contact_id else None
    if existing is not None:
        proposal.target = str(existing.public_id)
        proposal.changes = _compare(existing, values, address)
        proposal.action = "update" if proposal.changes else "unchanged"
        proposal.reasons.append(
            _("Already imported from this Xero contact (matched on its ContactID, not its name).")
        )
        return proposal
    matches = find_duplicates(
        name=str(values.get("display_name", "")),
        email=people[0].get("email", "") if people else "",
        bn=str(values.get("bn", "")),
        tax_id=str(values.get("tax_id", "")),
    )
    exact = [m for m in matches if m.is_exact or (m.similarity or 0) >= 0.99]
    if exact:
        proposal.target = str(exact[0].contact.public_id)
        proposal.action = "update"
        proposal.changes = _compare(exact[0].contact, values, address)
        proposal.reasons.append(
            _(
                "Looks like %(name)s, already in Numo9 (%(why)s): update it instead of a new "
                "contact?"
            )
            % {"name": exact[0].contact.display_name, "why": ", ".join(exact[0].reasons)}
        )
    return proposal


def duplicate_pairs(rows: Iterable[Mapping[str, Any]]) -> list[DuplicatePair]:
    """Rows with different ContactIDs and the same name, email or tax number."""
    keyed = [r for r in rows if r.get("contact_id")]
    pairs: list[DuplicatePair] = []
    for a, b in combinations(keyed, 2):
        if str(a["contact_id"]).lower() == str(b["contact_id"]).lower():
            continue
        reasons = []
        if name_key(str(a.get("name", ""))) == name_key(str(b.get("name", ""))):
            reasons.append("name")
        if a.get("email") and str(a.get("email")).lower() == str(b.get("email") or "").lower():
            reasons.append("email")
        if a.get("tax_number") and tax_id_key(str(a["tax_number"])) == tax_id_key(
            str(b.get("tax_number") or "")
        ):
            reasons.append("tax_id")
        if reasons:
            pairs.append(
                DuplicatePair(
                    str(a["contact_id"]).lower(),
                    str(b["contact_id"]).lower(),
                    str(a.get("name", "")),
                    tuple(reasons),
                )
            )
    return pairs


def propose_contacts(batch: ImportBatch) -> tuple[list[ContactProposal], list[DuplicatePair]]:
    rows = parsed_rows(batch, ExportType.CONTACTS)
    roles = roles_from_documents(batch)
    proposals = [map_contact(row, roles) for row in rows]
    for proposal in proposals:
        propose(
            batch,
            DecisionKind.CONTACT,
            proposal.key,
            proposal.as_suggestion(),
            " ".join(proposal.reasons),
        )
    pairs = duplicate_pairs(rows)
    for pair in pairs:
        propose(
            batch,
            DecisionKind.CONTACT,
            f"duplicate:{pair.first}:{pair.second}",
            {
                "action": "merge",
                "survivor": pair.first,
                "merged": pair.second,
                "reasons": list(pair.reasons),
            },
            _("Two Xero contacts named %(name)s with the same %(why)s: merge them or keep both?")
            % {"name": pair.name, "why": ", ".join(pair.reasons)},
        )
    return proposals, pairs


def counts(proposals: Iterable[ContactProposal]) -> dict[str, int]:
    result = {"create": 0, "update": 0, "unchanged": 0}
    for proposal in proposals:
        result[proposal.action] += 1
    return result
