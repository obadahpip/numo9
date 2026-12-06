"""XSD validation of the year-end returns (N-08-T15).

``validate_xml(xml, tax_year, slips=…)`` checks a submission against the CRA schema bundle of the
tax year (``numo9.yearend.xsd.load_schema``: the official package installed with ``manage.py
yearend_xsd``; ``SchemaBundleMissing`` — with the official URL — while it isn't). Every schema
error is mapped back to what people know:

- the **slip** — the error path ``/Submission/Return/T4/T4Slip[2]/…`` names the n-th slip element;
  the filing's ``slips`` (document order) give the slip, its holder and the slip type;
- the **box** — the element name, through the XML layout (``data/cra_xml_layout.json``), gives the
  CRA box code and its label (``T4_AMT/empt_incamt`` → box 14 Employment income); other elements
  get a field label (``sin`` → SIN, ``pstl_cd`` → postal code…), Summary and T619 elements say so;
- a **human message** — "T4 slip of Luc Tremblay — box 14 (Employment income): '68,000.00' is
  not a valid amount." instead of the schema's wording (format, length, missing / unexpected
  field, value out of range; anything else keeps the schema's reason).

``validate_filing(filing)`` validates a stored ``SlipFiling`` and records the result on it
(``validated_at``, ``valid``, ``validation`` issues, ``schema_version``) — the hub shows it.
A test or a person can pass another compiled ``schema`` (the command's ``--schema``), never in
place of the CRA bundle for a real filing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from lxml import etree

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from . import xsd
from .audit import event
from .models import SlipFiling, SlipType
from .xmlwriter import layout

SLIP_IN_PATH = re.compile(r"/(T4|T4A|T5)Slip(?:\[(\d+)\])?")
SUMMARY_IN_PATH = re.compile(r"/(T4|T4A|T5)Summary")
SLIP_TYPES_BY_ELEMENT = {"T4": SlipType.T4, "T4A": SlipType.T4A, "T5": SlipType.T5}


def field_labels() -> dict[str, str]:
    """Labels of the non-box elements people can fix."""
    return {
        "sin": _("SIN"),
        "snm": _("last name"),
        "gvn_nm": _("first name"),
        "init": _("initial"),
        "l1_nm": _("name"),
        "addr_l1_txt": _("address line 1"),
        "addr_l2_txt": _("address line 2"),
        "cty_nm": _("city"),
        "prov_cd": _("province"),
        "cntry_cd": _("country"),
        "pstl_cd": _("postal code"),
        "empe_nbr": _("employee number"),
        "bn": _("account number"),
        "payr_bn": _("account number"),
        "rcpnt_bn": _("business number"),
        "empt_prov_cd": _("province of employment"),
        "empt_cd": _("box 29 employment code"),
        "empr_dntl_ben_rpt_cd": _("box 45 dental benefits code"),
        "rpp_dpsp_rgst_nbr": _("box 50 RPP or DPSP registration number"),
        "rpt_tcd": _("report type"),
        "sbmt_ref_id": _("submission reference"),
        "trnmtr_nbr": _("transmitter number"),
        "cntc_nm": _("contact name"),
        "cntc_area_cd": _("contact area code"),
        "cntc_phn_nbr": _("contact telephone"),
        "cntc_email_area": _("contact email"),
        "tx_yr": _("tax year"),
        "slp_cnt": _("number of slips"),
    }


@dataclass(frozen=True)
class ValidationIssue:
    slip_type: str
    slip: str
    holder: str
    box: str
    element: str
    path: str
    message: str
    reason: str
    part: str = "slip"

    def as_dict(self) -> dict[str, Any]:
        return {
            "slip_type": self.slip_type,
            "slip": self.slip,
            "holder": self.holder,
            "box": self.box,
            "element": self.element,
            "path": self.path,
            "message": self.message,
            "reason": self.reason,
            "part": self.part,
        }


@dataclass
class ValidationReport:
    valid: bool
    schema_version: str
    issues: list[ValidationIssue] = field(default_factory=list)


def _box_for(slip_type: str, element: str, summary: bool) -> str:
    spec = layout()["returns"][slip_type]
    names = (
        spec["summary"]["totals"]
        if summary
        else {**spec["slip"]["amounts"], **spec["slip"]["other"]}
    )
    for code, tag in names.items():
        if tag == element:
            return str(code)
    return ""


def _reason(error: Any) -> str:
    """The schema's reason in plain words (module docstring)."""
    reason = str(getattr(error, "reason", "") or error)
    value = getattr(error, "obj", None)
    shown = getattr(value, "text", None) if etree.iselement(value) else value
    if "for xs:decimal" in reason or ("invalid value" in reason and "decimal" in reason):
        found = re.search(r"invalid value '([^']*)'", reason)
        return _("'%(value)s' is not a valid amount.") % {"value": found.group(1) if found else ""}
    if "doesn't match any pattern" in reason or "not an element of the set" in reason:
        return _("'%(value)s' is not in the format the CRA expects.") % {"value": shown or ""}
    found = re.search(r"length cannot be greater than (\d+)", reason)
    if found:
        return _("is longer than %(max)s characters.") % {"max": found.group(1)}
    found = re.search(r"length cannot be lower than (\d+)", reason)
    if found:
        return _("is shorter than %(min)s characters.") % {"min": found.group(1)}
    found = re.search(r"Tag '([^']+)' expected", reason)
    if found and "Unexpected child" not in reason:
        return _("%(field)s is missing.") % {"field": _label(found.group(1))}
    if "Unexpected child" in reason:
        unexpected = re.search(r"Unexpected child with tag '([^']+)'", reason)
        expected = re.search(r"Tag '([^']+)' expected", reason)
        if expected:
            return _("%(field)s is missing.") % {"field": _label(expected.group(1))}
        return _("%(field)s is not allowed here.") % {
            "field": _label(unexpected.group(1) if unexpected else "")
        }
    if "is not complete" in reason:
        expected = re.search(r"Tag '([^']+)' expected", reason)
        return _("%(field)s is missing.") % {"field": _label(expected.group(1) if expected else "")}
    if re.search(r"value has to be (lesser|greater)", reason) or "maxInclusive" in reason:
        return _("'%(value)s' is out of the range the CRA accepts.") % {"value": shown or ""}
    return reason


def _label(element: str) -> str:
    return field_labels().get(element, element)


def _issue(error: Any, slips: list[dict[str, Any]], names: dict[str, str]) -> ValidationIssue:
    path = str(getattr(error, "path", "") or "")
    element = path.rstrip("/").rsplit("/", 1)[-1].split("[", 1)[0] if path else ""
    reason = _reason(error)
    slip_match = SLIP_IN_PATH.search(path)
    summary_match = SUMMARY_IN_PATH.search(path)
    if slip_match:
        slip_type = SLIP_TYPES_BY_ELEMENT[slip_match.group(1)]
        index = int(slip_match.group(2) or 1) - 1
        found = slips[index] if 0 <= index < len(slips) else {}
        holder = names.get(str(found.get("id", "")), "")
        box = _box_for(slip_type, element, summary=False)
        label = SlipType(slip_type).label
        who = (
            _("%(type)s slip of %(name)s") % {"type": label, "name": holder}
            if holder
            else _("%(type)s slip %(number)s") % {"type": label, "number": index + 1}
        )
        where = (
            _("box %(box)s (%(label)s)")
            % {"box": box, "label": box_catalogue.label(slip_type, box)}
            if box
            else _label(element)
        )
        return ValidationIssue(
            slip_type,
            str(found.get("id", "")),
            holder,
            box,
            element,
            path,
            f"{who} — {where}: {reason}",
            str(getattr(error, "reason", "") or ""),
        )
    if summary_match:
        slip_type = SLIP_TYPES_BY_ELEMENT[summary_match.group(1)]
        box = _box_for(slip_type, element, summary=True)
        label = SlipType(slip_type).label
        where = _("line %(box)s") % {"box": box} if box else _label(element)
        return ValidationIssue(
            slip_type,
            "",
            "",
            box,
            element,
            path,
            _("%(type)s Summary — %(where)s: %(reason)s")
            % {"type": label, "where": where, "reason": reason},
            str(getattr(error, "reason", "") or ""),
            part="summary",
        )
    part = "transmittal" if "/T619" in path else "document"
    where = _("Transmittal (T619)") if part == "transmittal" else _("File")
    return ValidationIssue(
        "",
        "",
        "",
        "",
        element,
        path,
        f"{where} — {_label(element)}: {reason}",
        str(getattr(error, "reason", "") or ""),
        part=part,
    )


def schema_version(tax_year: int) -> str:
    manifest = xsd.read_manifest(tax_year)
    return str(manifest.package.get("version", ""))


def validate_xml(
    xml: bytes | str,
    tax_year: int,
    *,
    slips: list[dict[str, Any]] | None = None,
    names: dict[str, str] | None = None,
    schema: Any = None,
    version: str = "",
) -> ValidationReport:
    """Validate ``xml`` (module docstring). ``slips`` = the filing's slips in document order,
    ``names`` = slip public id → holder name. Raises ``xsd.SchemaBundleMissing`` without a
    schema."""
    if schema is None:
        schema = xsd.load_schema(tax_year)
        version = version or schema_version(tax_year)
    data = xml.encode("utf-8") if isinstance(xml, str) else xml
    document = etree.fromstring(
        data, parser=etree.XMLParser(resolve_entities=False, no_network=True)
    )
    issues = [_issue(e, slips or [], names or {}) for e in schema.iter_errors(document)]
    return ValidationReport(valid=not issues, schema_version=version, issues=issues)


def holder_names(filing: SlipFiling) -> dict[str, str]:
    from .models import Slip
    from .xmlwriter import holder_name

    ids = [item["id"] for item in filing.slips or []]
    with org_context(filing.organisation):
        rows = Slip.objects.filter(public_id__in=ids).select_related(
            "worker", "contact", "recipient"
        )
        return {str(s.public_id): holder_name(s) for s in rows}


def validate_filing(
    filing: SlipFiling, *, schema: Any = None, version: str = "", save: bool = True
) -> ValidationReport:
    """Validate a stored filing and record the result on it."""
    report = validate_xml(
        filing.xml,
        filing.slip_year.tax_year,
        slips=filing.slips,
        names=holder_names(filing),
        schema=schema,
        version=version,
    )
    if save:
        filing.validated_at = timezone.now()
        filing.valid = report.valid
        filing.validation = [i.as_dict() for i in report.issues]
        filing.schema_version = report.schema_version[:20]
        with org_context(filing.organisation):
            filing.save(
                update_fields=[
                    "validated_at",
                    "valid",
                    "validation",
                    "schema_version",
                    "updated_at",
                ]
            )
            event(
                "yearend.filing.validated",
                filing,
                meta={
                    "reference": filing.reference,
                    "valid": report.valid,
                    "issues": len(report.issues),
                    "schema_version": filing.schema_version,
                },
            )
    return report
