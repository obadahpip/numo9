"""Loader — chart of accounts, GIFI and account tax defaults (T-01-T31).

Every Xero account becomes a Numo9 account as its **account decision** says (code after a
renumber, name, type and sub-type after a retype, system role, archived or not), with the GIFI
of its GIFI decision and the tax default of its tax decision (the exempt-account proposal,
T-01-T20, else the Xero tax code's Numo9 code for the account's side). Which account it is:

1. the account already linked to the Xero code (``ExternalRef`` ``account`` — a re-import);
2. for a Xero system account, the organisation's account with that **system role** (the
   template's Accounts receivable for 610…: one account per role);
3. the account already under the decided code;
4. else a new account.

An existing account is **updated only where the decision differs** (unchanged → skip, so a
re-import changes nothing); its parent is never cleared, so sub-accounts stay where they are
(a decision may name a ``parent`` code). A type change on an account that already has postings
is refused for that account (the reason names it). The 820 split (T-01-T17) creates the
GST/HST receivable (always: every taxed purchase needs it), and the PST payable, QST payable and
QST receivable accounts its parts or the tax activity need.
Accounts archived in Xero **with a balance** are imported active and listed in
``batch.stats["archive_after_import"]`` (archived when the batch is finalised, T-01-T49).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import BANK_CAPABLE_SUBTYPES, Account, AccountStatus, SystemRole
from numo9.ledger.postings import has_postings
from numo9.ledger.renumber import acting_as
from numo9.ledger.template import ensure_system_account
from numo9.tax.defaults import home_province

from ..dryrun import LoaderReport
from ..models import DecisionKind, ExportType, ImportBatch
from . import common
from .common import LoadError, SourceRow

NAME = "chart_of_accounts"
ORDER = 10
EXTERNAL_TYPE = "account"
SIDES = {"revenue": "sales", "expense": "purchase", "asset": "purchase"}


def _tax_default(
    batch: ImportBatch, row: SourceRow, wanted: dict[str, Any], cache: dict[str, Any]
) -> str:
    exempt = common.answer(batch, DecisionKind.TAX, f"account:{row.text('code')}")
    if exempt is not None and "default" in exempt:
        return str(exempt.get("default") or "")
    rate = row.text("tax_code")
    side = SIDES.get(str(wanted.get("type")))
    if not rate or side is None or wanted.get("system_role"):
        return ""
    if rate.casefold() not in cache:
        decided = common.answer(batch, DecisionKind.TAX, rate)
        if decided is None:
            from .rates import fallback

            decided = fallback(rate)
        cache[rate.casefold()] = decided or {}
    decided = cache[rate.casefold()]
    codes = decided.get("codes") or {}
    if codes.get(side):
        key = str(codes[side])
        return "" if key.endswith("out_of_scope") else key
    versions = [v for v in decided.get("versions") or [] if str(v["code"]).startswith(f"{side}.")]
    return str(versions[-1]["code"]) if versions else ""


def _find(batch: ImportBatch, xero_code: str, wanted: dict[str, Any]) -> Account | None:
    from .. import refs

    found = refs.target_of(Account, EXTERNAL_TYPE, xero_code)
    if found is not None:
        return found
    role = str(wanted.get("system_role") or "")
    if role:
        holder = Account.objects.filter(system_role=role).first()
        if holder is not None:
            return holder
    return Account.objects.filter(code__iexact=str(wanted["code"])).first()


def _apply(
    account: Account, wanted: dict[str, Any], gifi: str, tax_key: str
) -> dict[str, list[Any]]:
    """Set what differs; returns ``{field: [before, after]}``."""
    changes: dict[str, list[Any]] = {}

    def put(field: str, value: Any) -> None:
        before = getattr(account, field)
        if before != value:
            changes[field] = [before, value]
            setattr(account, field, value)

    role = str(wanted.get("system_role") or "")
    if account.pk is not None and account.system_role and account.system_role != role:
        raise LoadError(
            _(
                "Code %(code)s is already Numo9's %(role)s account: give this Xero account "
                "another code on the Accounts tab."
            )
            % {"code": account.code, "role": account.role_label()}
        )
    code = str(wanted["code"])
    if account.code.casefold() != code.casefold():
        holder = Account.objects.filter(code__iexact=code).exclude(pk=account.pk).first()
        if holder is None:
            put("code", code)
    name = str(wanted.get("name") or "").strip()
    if name and account.name_in("en-ca") != name:
        changes["name"] = [account.name_in("en-ca"), name]
        account.set_name(name)
    if account.subtype != wanted["subtype"] or account.type != wanted["type"]:
        if account.pk is not None and has_postings(account):
            raise LoadError(
                _("%(account)s already has transactions: its type can't change to %(subtype)s.")
                % {"account": str(account), "subtype": wanted["subtype"]}
            )
        put("type", str(wanted["type"]))
        put("subtype", str(wanted["subtype"]))
    if wanted["subtype"] == "bank" and not account.is_bank:
        put("is_bank", True)
    elif account.is_bank and wanted["subtype"] not in BANK_CAPABLE_SUBTYPES:
        put("is_bank", False)
    if (
        role
        and account.system_role != role
        and not Account.objects.filter(system_role=role).exclude(pk=account.pk).exists()
    ):
        put("system_role", role)
    if gifi and account.gifi_id != gifi:
        put("gifi_id", gifi)
    if tax_key and account.default_tax_key != tax_key:
        put("default_tax_key", tax_key)
    status = AccountStatus.ARCHIVED if wanted.get("status") == "archived" else AccountStatus.ACTIVE
    if account.status != status and not account.system_role:
        put("status", status)
    parent = str(wanted.get("parent") or "")
    if parent:
        found = Account.objects.filter(code__iexact=parent).exclude(pk=account.pk).first()
        if found is not None and account.parent_id != found.pk:
            put("parent_id", found.pk)
    return changes


def _split_accounts(batch: ImportBatch, report: LoaderReport, person: Any) -> None:
    split = common.answer(batch, DecisionKind.ACCOUNT, "820:split")
    if not split:
        return
    province = home_province(batch.organisation) or "ON"
    activity = split.get("activity") or {}
    for part in split.get("parts") or []:
        role = str(part.get("role") or "")
        used = Decimal(str(part.get("amount") or "0")) or Decimal(str(activity.get(role) or "0"))
        # GST/HST payable is 820 itself; the ITC account is needed by any purchase with tax.
        if role == SystemRole.GST_HST_PAYABLE or (not used and role != SystemRole.ITC_RECEIVABLE):
            continue
        if Account.objects.filter(system_role=role).exists():
            continue
        with common.attributed(batch, None, split="820"):
            ensure_system_account(batch.organisation, role, province=province, actor=person)
        report.add("create")


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.CHART_OF_ACCOUNTS):
        report.reject(file_name, row_no, reason)
    accounts = common.decisions(batch, DecisionKind.ACCOUNT)
    gifis = common.decisions(batch, DecisionKind.GIFI)
    taxes: dict[str, Any] = {}
    archive_later: list[str] = []
    from ..mappers.coa import map_account
    from ..mappers.retype import apply_rules

    rows = common.rows(batch, ExportType.CHART_OF_ACCOUNTS)
    proposed = {m.xero_code: m for m in apply_rules([map_account(r.values) for r in rows])}
    for source in rows:

        def write(row: SourceRow = source, xero_code: str = source.text("code")) -> str:
            decision = accounts.get(xero_code)
            if decision is not None and common.answer_of(decision) is None:
                return "skip"  # skipped by the person: not imported
            wanted = common.answer_of(decision) or proposed[xero_code].as_suggestion()
            gifi = str((common.answer_of(gifis.get(xero_code)) or {}).get("gifi") or "")
            tax_key = _tax_default(batch, row, wanted, taxes)
            account = _find(batch, xero_code, wanted)
            new = account is None
            if account is None:
                account = Account(organisation=batch.organisation, code=str(wanted["code"]))
                account.created_by = person
            changes = _apply(account, wanted, gifi, tax_key)
            if wanted.get("archive_after_import"):
                archive_later.append(account.code)
            if not new and not changes:
                common.link(batch, account, EXTERNAL_TYPE, xero_code)
                common.written(batch, row, account)
                return "skip"
            account.save()
            common.link(batch, account, EXTERNAL_TYPE, xero_code)
            common.written(batch, row, account)
            return "create" if new else "update"

        with acting_as(person):
            common.each(batch, report, source, write)
    with transaction.atomic(), acting_as(person):
        _split_accounts(batch, report, person)
    report.totals = {"accounts": str(len(rows)), "archive_after_import": str(len(archive_later))}
    batch.stats = {**batch.stats, "archive_after_import": sorted(set(archive_later))}
    batch.save(update_fields=["stats", "updated_at"])
    return report
