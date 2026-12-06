"""CRA XML writer for the year-end returns (N-08-T14): T619 transmittal + one T4, T4A or T5 return
with its slips and Summary, as the CRA "XML specifications for Internet filing" describe them.

Element names, their order and the CRA field lengths are **data**: ``data/cra_xml_layout.json``
(versioned; ``status`` says they are confirmed against the installed CRA schema of the year by
``manage.py validate_slips``, N-08-T15). The writer reads only what the slips hold — ``Slip.boxes``
(amounts by CRA box code), ``Slip.details`` (non-amount fields) and the holder — so a T4 slip
written by the T4 aggregator (N-08-T05) or entered directly is written the same way as the T4A
and T5 slips built here.

Document::

    <Submission xsi:noNamespaceSchemaLocation="layout-topologie.xsd">
      <T619> sbmt_ref_id, rpt_tcd, trnmtr_nbr | TransmitterAccountNumber, trnmtr_tcd, summ_cnt,
             lang_cd, TRNMTR_NM, TRNMTR_ADDR, CNTC </T619>
      <Return><T4> <T4Slip>… </T4Slip>… <T4Summary>… </T4Summary> </T4></Return>
    </Submission>

**Report type codes** (``rpt_tcd``): an *original* return carries the current original slips
(``O``) and an original Summary; an *amended* return carries the amended (``A``) and cancelled
(``C``) slips not filed yet — a cancelled slip is written with the amounts of the slip it cancels,
as the CRA asks — and an amended Summary (``A``, totals of every current slip after the change).

**Amounts** — two decimals, no separators, zero amounts left out (an empty box is not written).
**Text** — trimmed to the CRA lengths (a warning names the field); a missing SIN is written as
``000000000`` with a warning (CRA rule for a SIN that couldn't be obtained). Problems are
``XmlProblem`` (code, message, slip, box, blocking): a *blocking* one (no transmitter number or
contact, no RP / RZ account, a box without a CRA element in the layout) stops ``generate_filing``
(``numo9.yearend.filings``); warnings are stored with the filing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils.translation import gettext as _
from lxml import etree

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import (
    REPORT_TYPE_CODES,
    SIN_RECIPIENT_TYPES,
    ReportType,
    Slip,
    SlipFiling,
    SlipType,
    SlipYear,
    T5RecipientType,
    TransmitterSettings,
)
from .summaries import compute_summary

LAYOUT_FILE = Path(__file__).resolve().parent / "data" / "cra_xml_layout.json"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
ZERO_SIN = "000000000"
#: ISO 3166 alpha-2 → the CRA's three-letter country codes used on slips.
COUNTRIES: dict[str, str] = {"CA": "CAN", "US": "USA", "CAN": "CAN", "USA": "USA"}
BN15 = re.compile(r"^\d{9}[A-Z]{2}\d{4}$")


@cache
def layout() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
    return data


def layout_version() -> int:
    return int(layout()["version"])


def return_layout(slip_type: str) -> dict[str, Any]:
    found: dict[str, Any] = layout()["returns"][slip_type]
    return found


@dataclass(frozen=True)
class XmlProblem:
    code: str
    message: str
    slip: str = ""
    box: str = ""
    blocking: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "slip": self.slip,
            "box": self.box,
            "blocking": self.blocking,
        }


@dataclass
class Party:
    """The filer (employer / payer) or the transmitter: name, address, account number."""

    name: str
    line1: str = ""
    line2: str = ""
    city: str = ""
    province: str = ""
    country: str = "CAN"
    postal_code: str = ""
    account: str = ""


@dataclass
class ReturnXml:
    xml: bytes
    reference: str
    slip_type: str
    report_type: str
    slips: list[Slip]
    totals: dict[str, Decimal]
    problems: list[XmlProblem] = field(default_factory=list)

    @property
    def blocking(self) -> list[XmlProblem]:
        return [p for p in self.problems if p.blocking]


class _Writer:
    def __init__(self, problems: list[XmlProblem]) -> None:
        self.problems = problems
        self.lengths: dict[str, int] = layout()["lengths"]

    def text(
        self, parent: Any, tag: str, value: Any, *, limit: int | None = None, slip: str = ""
    ) -> None:
        text = " ".join(str(value or "").split())
        if not text:
            return
        limit = limit or self.lengths.get(tag)
        if limit and len(text) > limit:
            self.problems.append(
                XmlProblem(
                    "yearend.xml.truncated",
                    _("%(field)s was shortened to %(max)s characters (CRA limit).")
                    % {"field": tag, "max": limit},
                    slip=slip,
                )
            )
            text = text[:limit].rstrip()
        etree.SubElement(parent, tag).text = text

    def amount(self, parent: Any, tag: str, value: Any) -> None:
        money = box_catalogue.money(value)
        if money != 0:
            etree.SubElement(parent, tag).text = f"{money:.2f}"

    def address(self, parent: Any, tag: str, party: Party, slip: str = "") -> None:
        node = etree.SubElement(parent, tag)
        self.text(node, "addr_l1_txt", party.line1, slip=slip)
        self.text(node, "addr_l2_txt", party.line2, slip=slip)
        self.text(node, "cty_nm", party.city, slip=slip)
        self.text(node, "prov_cd", party.province.upper())
        self.text(node, "cntry_cd", COUNTRIES.get(party.country.upper(), party.country.upper()))
        self.text(node, "pstl_cd", party.postal_code.replace(" ", "").upper(), slip=slip)


# ---- parties ---------------------------------------------------------------------------------


def filer(slip_year: SlipYear, slip_type: str) -> Party:
    """The employer / payer / filer of the return, from organisation settings and Tax
    registrations (T4, T4A: the payroll program account RP; T5: the slip year's RZ account)."""
    from numo9.orgsettings.models import RegistrationType, TaxRegistration
    from numo9.orgsettings.service import get_settings

    organisation = slip_year.organisation
    settings = get_settings(organisation)
    if slip_type == SlipType.T5:
        account = slip_year.rz_account
    else:
        with org_context(organisation):
            registration = (
                TaxRegistration.objects.filter(type=RegistrationType.RP, deleted_at__isnull=True)
                .order_by("number")
                .first()
            )
        account = registration.number if registration is not None else ""
    return Party(
        name=settings.legal_name or settings.display_name or organisation.name,
        line1=settings.mailing_line1,
        line2=settings.mailing_line2,
        city=settings.mailing_city,
        province=settings.mailing_province,
        country=settings.mailing_country or "CA",
        postal_code=settings.mailing_postal_code,
        account=account,
    )


def _person_party(holder: Any) -> Party:
    return Party(
        name="",
        line1=holder.address_line1,
        line2=holder.address_line2,
        city=holder.city,
        province=holder.province or "",
        country=getattr(holder, "country", "") or "CAN",
        postal_code=holder.postal_code,
    )


def _contact_party(contact: Any) -> Party:
    address = contact.addresses.filter(deleted_at__isnull=True).order_by("kind", "pk").first()
    party = Party(name=contact.legal_name or contact.display_name)
    if address is not None:
        party.line1, party.line2 = address.line1, address.line2
        party.city, party.province = address.city, address.province or ""
        party.country, party.postal_code = address.country or "CA", address.postal_code
    return party


def holder_name(slip: Slip) -> str:
    """The holder's name as people read it (grids, PDFs, validation messages)."""
    worker: Any = slip.worker
    recipient: Any = slip.recipient
    contact: Any = slip.contact
    if worker is not None:
        return str(worker.legal_name)
    if recipient is not None:
        return str(recipient.display_name)
    if contact is not None:
        return str(contact.legal_name or contact.display_name)
    return ""


# ---- slips -----------------------------------------------------------------------------------


def _amounts_of(slip: Slip) -> dict[str, str]:
    """A cancelled slip is written with the amounts of the slip it cancels."""
    if slip.report_type == ReportType.CANCELLED and not slip.boxes and slip.replaces_id:
        replaced: Any = slip.replaces
        return dict(replaced.boxes)
    return dict(slip.boxes)


def _write_amounts(w: _Writer, node: Any, slip: Slip, spec: dict[str, Any], slip_type: str) -> None:
    amounts = _amounts_of(slip)
    main = etree.SubElement(node, spec["amounts_element"])
    for code, tag in spec["amounts"].items():
        if code in amounts:
            w.amount(main, tag, amounts[code])
    other_codes = [c for c in amounts if c not in spec["amounts"]]
    if not other_codes:
        return
    other = etree.SubElement(node, spec["other_element"]) if spec["other_element"] else None
    for code in sorted(other_codes, key=lambda c: box_catalogue.box_sort_key(slip_type, c)):
        tag = spec["other"].get(code)
        if tag is None or other is None:
            w.problems.append(
                XmlProblem(
                    "yearend.xml.unmapped_box",
                    _("Box %(box)s has no CRA XML element in Numo9's layout yet.") % {"box": code},
                    slip=str(slip.public_id),
                    box=code,
                    blocking=True,
                )
            )
            continue
        w.amount(other, tag, amounts[code])


def _sin(w: _Writer, node: Any, sin: str, slip: Slip) -> None:
    digits = re.sub(r"\D", "", sin or "")
    if len(digits) != 9:
        w.problems.append(
            XmlProblem(
                "yearend.xml.no_sin",
                _("%(name)s has no SIN: the slip is written with 000000000 (CRA rule).")
                % {"name": holder_name(slip)},
                slip=str(slip.public_id),
            )
        )
        digits = ZERO_SIN
    etree.SubElement(node, "sin").text = digits


def _name(w: _Writer, node: Any, tag: str, last: str, first: str, slip: str) -> None:
    name = etree.SubElement(node, tag)
    w.text(name, "snm", last, slip=slip)
    w.text(name, "gvn_nm", first, slip=slip)
    w.text(name, "init", "", slip=slip)


def _yes(details: dict[str, Any], key: str) -> str:
    return "1" if details.get(key) else "0"


def write_t4_slip(w: _Writer, parent: Any, slip: Slip, employer: Party) -> None:
    spec = return_layout(SlipType.T4)["slip"]
    ref = str(slip.public_id)
    worker: Any = slip.worker
    details = slip.details or {}
    node = etree.SubElement(parent, return_layout(SlipType.T4)["slip_element"])
    _name(w, node, spec["name_element"], worker.legal_last_name, worker.legal_first_name, ref)
    w.address(node, spec["address_element"], _person_party(worker), ref)
    _sin(w, node, worker.sin, slip)
    w.text(node, "empe_nbr", worker.employee_number, slip=ref)
    w.text(node, spec["account_element"], employer.account)
    w.text(node, "rpp_dpsp_rgst_nbr", details.get("rpp_number", ""), slip=ref)
    etree.SubElement(node, "cpp_qpp_xmpt_cd").text = _yes(details, "exempt_cpp_qpp")
    etree.SubElement(node, "ei_xmpt_cd").text = _yes(details, "exempt_ei")
    etree.SubElement(node, "prov_pip_xmpt_cd").text = _yes(details, "exempt_ppip")
    w.text(node, "empt_cd", details.get("employment_code", ""))
    etree.SubElement(node, "rpt_tcd").text = slip.report_type_code
    etree.SubElement(node, "empt_prov_cd").text = slip.province
    dental = str(details.get("dental_benefit_code", "") or "")
    if not dental:
        w.problems.append(
            XmlProblem(
                "yearend.xml.dental_code",
                _("Box 45 (employer-offered dental benefits) is empty for %(name)s.")
                % {"name": holder_name(slip)},
                slip=ref,
                box="45",
            )
        )
    w.text(node, "empr_dntl_ben_rpt_cd", dental)
    _write_amounts(w, node, slip, spec, SlipType.T4)


def write_t4a_slip(w: _Writer, parent: Any, slip: Slip, payer: Party) -> None:
    spec = return_layout(SlipType.T4A)["slip"]
    ref = str(slip.public_id)
    node = etree.SubElement(parent, return_layout(SlipType.T4A)["slip_element"])
    worker: Any = slip.worker
    contact: Any = slip.contact
    if worker is not None:
        _name(w, node, spec["name_element"], worker.legal_last_name, worker.legal_first_name, ref)
        w.address(node, spec["address_element"], _person_party(worker), ref)
        _sin(w, node, worker.sin, slip)
        w.text(node, "rcpnt_nbr", worker.employee_number, slip=ref)
    else:
        party = _contact_party(contact)
        corp = etree.SubElement(node, spec["business_name_element"])
        w.text(corp, "l1_nm", party.name, slip=ref)
        w.address(node, spec["address_element"], party, ref)
        bn = re.sub(r"[\s-]", "", contact.tax_id or "").upper()
        if BN15.match(bn):
            etree.SubElement(node, "rcpnt_bn").text = bn
        else:
            w.problems.append(
                XmlProblem(
                    "yearend.xml.no_bn",
                    _("%(name)s has no 15-character business number on its contact.")
                    % {"name": party.name},
                    slip=ref,
                )
            )
    w.text(node, spec["account_element"], payer.account)
    w.text(node, "ppln_dpsp_rgst_nbr", (slip.details or {}).get("rpp_number", ""), slip=ref)
    etree.SubElement(node, "rpt_tcd").text = slip.report_type_code
    _write_amounts(w, node, slip, spec, SlipType.T4A)


def write_t5_slip(w: _Writer, parent: Any, slip: Slip, filer_party: Party) -> None:
    spec = return_layout(SlipType.T5)["slip"]
    ref = str(slip.public_id)
    recipient: Any = slip.recipient
    node = etree.SubElement(parent, return_layout(SlipType.T5)["slip_element"])
    person = recipient.recipient_type in SIN_RECIPIENT_TYPES
    if person:
        _name(w, node, spec["name_element"], recipient.last_name, recipient.first_name, ref)
        if recipient.recipient_type == T5RecipientType.JOINT and recipient.second_holder:
            second = etree.SubElement(node, spec["second_name_element"])
            w.text(second, "snm", recipient.second_holder, slip=ref)
    else:
        corp = etree.SubElement(node, spec["business_name_element"])
        w.text(corp, "l1_nm", recipient.business_name, slip=ref)
    w.address(node, spec["address_element"], _person_party(recipient), ref)
    if person:
        _sin(w, node, recipient.sin, slip)
    else:
        bn = (recipient.bn or "").upper()
        if BN15.match(bn):
            etree.SubElement(node, "rcpnt_bn").text = bn
        else:
            w.problems.append(
                XmlProblem(
                    "yearend.xml.no_bn",
                    _("%(name)s has no 15-character business number (RZ / RC account).")
                    % {"name": recipient.business_name},
                    slip=ref,
                )
            )
    etree.SubElement(node, "rcpnt_tcd").text = recipient.recipient_type
    etree.SubElement(node, "rpt_tcd").text = slip.report_type_code
    etree.SubElement(node, "crcy_cd").text = (slip.details or {}).get("currency", "CAD")
    _write_amounts(w, node, slip, spec, SlipType.T5)


SLIP_WRITERS = {
    SlipType.T4: write_t4_slip,
    SlipType.T4A: write_t4a_slip,
    SlipType.T5: write_t5_slip,
}


# ---- Summary and T619 ------------------------------------------------------------------------


def _contact(w: _Writer, parent: Any, transmitter: TransmitterSettings) -> None:
    node = etree.SubElement(parent, "CNTC")
    w.text(node, "cntc_nm", transmitter.contact_name)
    w.text(node, "cntc_area_cd", transmitter.area_code)
    w.text(node, "cntc_phn_nbr", transmitter.phone_number)
    w.text(node, "cntc_extn_nbr", transmitter.contact_extension, limit=5)


def summary_totals(slip_year: SlipYear, slip_type: str) -> tuple[int, dict[str, Decimal]]:
    """Slip count and Summary totals: the stored current Summary when it is up to date (it may
    carry figures the slips don't — the T4 employer contributions), else computed from the
    slips (N-08-T10 / T13)."""
    result = compute_summary(slip_year, slip_type)
    totals: dict[str, Decimal] = dict(result.totals)
    totals.update(
        {k: v for k, v in result.lines.items() if isinstance(v, Decimal) and k not in totals}
    )
    stored = slip_year.summaries.filter(
        slip_type=slip_type, is_current=True, deleted_at__isnull=True
    ).first()
    if stored is not None:
        for code, value in (stored.totals or {}).items():
            if code.startswith("employer_"):
                totals[code] = box_catalogue.money(value)
    return result.slip_count, totals


def write_summary(
    w: _Writer,
    parent: Any,
    slip_year: SlipYear,
    slip_type: str,
    report_type: str,
    party: Party,
    transmitter: TransmitterSettings,
    note: str = "",
) -> dict[str, Decimal]:
    spec = return_layout(slip_type)
    summary_spec = spec["summary"]
    count, totals = summary_totals(slip_year, slip_type)
    node = etree.SubElement(parent, spec["summary_element"])
    w.text(node, summary_spec["account_element"], party.account)
    name = etree.SubElement(node, summary_spec["name_element"])
    w.text(name, "l1_nm", party.name)
    w.address(node, summary_spec["address_element"], party)
    _contact(w, node, transmitter)
    etree.SubElement(node, "tx_yr").text = str(slip_year.tax_year)
    etree.SubElement(node, summary_spec["count_element"]).text = str(count)
    etree.SubElement(node, "rpt_tcd").text = REPORT_TYPE_CODES[report_type]
    if report_type == ReportType.AMENDED and note:
        w.text(node, "fileamendmentnote", note)
    amounts = etree.SubElement(node, summary_spec["totals_element"])
    for code, tag in summary_spec["totals"].items():
        if code in totals:
            w.amount(amounts, tag, totals[code])
    return totals


def write_t619(
    w: _Writer,
    root: Any,
    transmitter: TransmitterSettings,
    reference: str,
    report_type: str,
    party: Party,
) -> None:
    spec = layout()["t619"]
    node = etree.SubElement(root, spec["element"])
    etree.SubElement(node, "sbmt_ref_id").text = reference
    etree.SubElement(node, "rpt_tcd").text = REPORT_TYPE_CODES[report_type]
    kind = transmitter.number_kind
    if kind == "mm":
        etree.SubElement(
            node, spec["transmitter_number_element"]
        ).text = transmitter.transmitter_number
    elif kind in spec["account_number_kinds"]:
        account = etree.SubElement(node, spec["account_number_element"])
        etree.SubElement(
            account, spec["account_number_kinds"][kind]
        ).text = transmitter.transmitter_number
    etree.SubElement(node, "trnmtr_tcd").text = spec["transmitter_type_codes"].get(
        transmitter.transmitter_type, "1"
    )
    etree.SubElement(node, "summ_cnt").text = "1"
    etree.SubElement(node, "lang_cd").text = transmitter.language
    name = etree.SubElement(node, "TRNMTR_NM")
    w.text(
        name, "l1_nm", transmitter.transmitter_name or party.name, limit=spec["lengths"]["l1_nm"]
    )
    w.address(node, "TRNMTR_ADDR", party)
    contact = etree.SubElement(node, "CNTC")
    w.text(contact, "cntc_nm", transmitter.contact_name, limit=spec["lengths"]["cntc_nm"])
    w.text(contact, "cntc_area_cd", transmitter.area_code)
    w.text(contact, "cntc_phn_nbr", transmitter.phone_number)
    w.text(contact, "cntc_extn_nbr", transmitter.contact_extension, limit=5)
    w.text(contact, "cntc_email_area", transmitter.contact_email, limit=60)
    w.text(contact, "sec_cntc_email_area", transmitter.contact_email_2, limit=60)


# ---- the return ------------------------------------------------------------------------------


def filed_slip_ids(slip_year: SlipYear) -> set[str]:
    """Public ids of the slips already carried by a filing of the slip year."""
    found: set[str] = set()
    for slips in SlipFiling.objects.filter(
        slip_year=slip_year, deleted_at__isnull=True
    ).values_list("slips", flat=True):
        found |= {str(item["id"]) for item in slips or []}
    return found


def slips_for(slip_year: SlipYear, slip_type: str, report_type: str) -> list[Slip]:
    """The slips a return of ``report_type`` carries (module docstring), in holder order."""
    rows = Slip.objects.filter(
        slip_year=slip_year, slip_type=slip_type, deleted_at__isnull=True
    ).select_related("worker", "contact", "recipient", "replaces")
    if report_type == ReportType.ORIGINAL:
        chosen = list(rows.filter(is_current=True, report_type=ReportType.ORIGINAL))
    else:
        filed = filed_slip_ids(slip_year)
        chosen = [
            s
            for s in rows.filter(report_type__in=[ReportType.AMENDED, ReportType.CANCELLED])
            if str(s.public_id) not in filed
        ]
    return sorted(chosen, key=lambda s: (s.holder_key, s.province, s.created_at))


def build_return(
    slip_year: SlipYear,
    slip_type: str,
    report_type: str = ReportType.ORIGINAL,
    *,
    reference: str = "00000000",
    transmitter: TransmitterSettings | None = None,
    slips: list[Slip] | None = None,
    note: str = "",
) -> ReturnXml:
    """The XML submission of one return (module docstring); never saved here."""
    from .transmitter import transmitter_for

    if report_type not in (ReportType.ORIGINAL, ReportType.AMENDED):
        raise ValueError("A return is original or amended.")
    problems: list[XmlProblem] = []
    w = _Writer(problems)
    organisation = slip_year.organisation
    with org_context(organisation):
        transmitter = transmitter or transmitter_for(organisation)
        party = filer(slip_year, slip_type)
        chosen = slips if slips is not None else slips_for(slip_year, slip_type, report_type)
        if not transmitter.complete:
            problems.append(
                XmlProblem(
                    "yearend.xml.transmitter",
                    _("The transmitter settings are incomplete: %(fields)s.")
                    % {"fields": ", ".join(transmitter.missing())},
                    blocking=True,
                )
            )
        if not party.account:
            message = (
                _("Enter the T5 filer account (RZ) of the year.")
                if slip_type == SlipType.T5
                else _("Add the payroll program account (RP) on Tax registrations.")
            )
            problems.append(XmlProblem("yearend.xml.account", message, blocking=True))
        if not chosen:
            problems.append(
                XmlProblem(
                    "yearend.xml.no_slips",
                    _("There are no %(type)s slips to file.") % {"type": SlipType(slip_type).label},
                    blocking=True,
                )
            )
        root = etree.Element(
            layout()["root"]["element"],
            nsmap={"xsi": XSI},
        )
        root.set(f"{{{XSI}}}noNamespaceSchemaLocation", layout()["root"]["schema_location"])
        write_t619(w, root, transmitter, reference, report_type, party)
        container = etree.SubElement(
            etree.SubElement(root, "Return"), return_layout(slip_type)["return_element"]
        )
        writer = SLIP_WRITERS[SlipType(slip_type)]
        for slip in chosen:
            writer(w, container, slip, party)
        totals = write_summary(
            w, container, slip_year, slip_type, report_type, party, transmitter, note
        )
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)
    return ReturnXml(
        xml=xml,
        reference=reference,
        slip_type=slip_type,
        report_type=report_type,
        slips=chosen,
        totals=totals,
        problems=problems,
    )
