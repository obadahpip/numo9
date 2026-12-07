"""Exceptions on import (T-01-T47): the exceptions engine run for the organisation once the
import is in, and the importer's own checks — listed by severity, each with its fix.

``check_import(batch, user=…)``:

1. runs the K-09 engine for the organisation (``assurance.runner.run``, on demand: every rule —
   journal-only expenses without a contact, expenses on Exempt, no Business Number, no lock
   date, unmapped GIFI, negative bank or cash, unbalanced conversion…) and takes its active
   findings;
2. adds what only the import knows: an imported **cash** account (a "Petty Cash", "Cash on
   hand"… that Xero kept as a current asset, so the K-09 bank-and-cash rule doesn't watch it)
   **below zero** (critical) — its fix the K-09 way: Dr the cash account / Cr the shareholder
   loan (``2900`` or the account named "Shareholder Loan") for the shortfall;
3. stores the list most severe first in ``batch.stats["exceptions"]`` (rule, severity, subject,
   explanation, amount, whether a correcting journal can be drafted).

``draft_fix(batch, key, user=…)`` makes an item's correcting journal a **draft** (C-04: never
posted here — the person reviews and posts it): a K-09 finding through ``assurance.fixes
.create_fix_draft`` (linked to its finding, which resolves when the draft is posted); an
importer item through ``ledger.services.save_draft`` (journal type Adjusting, dated the latest
day of the import). Returns the draft journal.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.models import Account, AccountType, JournalCategory, JournalLine
from numo9.ledger.validation import JournalSpec, LineSpec

from .models import ExternalRef, ImportBatch

ZERO = Decimal("0.00")
_CASH = re.compile(r"\b(petty cash|cash on hand|cash float|cash)\b", re.IGNORECASE)
_LOAN = re.compile(r"\bshareholder'?s?\s+loan\b|\bdue to shareholder\b", re.IGNORECASE)
LOCAL_RULE = "XERO_IMPORT_NEGATIVE_CASH"
SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


def _balance(account: Account) -> Decimal:
    found = JournalLine.objects.filter(
        account=account, book__in=("both", "accounting"), entry__status__in=("posted", "reversed")
    ).aggregate(d=Coalesce(Sum("debit"), ZERO), c=Coalesce(Sum("credit"), ZERO))
    return Decimal(found["d"]) - Decimal(found["c"])


def shareholder_loan() -> Account | None:
    found = Account.objects.filter(code="2900", type=AccountType.LIABILITY).first()
    if found is not None:
        return found
    for account in Account.objects.filter(type=AccountType.LIABILITY).order_by("code"):
        if _LOAN.search(account.name):
            return account
    return None


def imported_cash_below_zero(batch: ImportBatch) -> list[dict[str, Any]]:
    imported = ExternalRef.objects.filter(external_type="account").values_list(
        "target_id", flat=True
    )
    found = []
    for account in Account.objects.filter(
        public_id__in=list(imported), type=AccountType.ASSET
    ).exclude(subtype="bank"):
        if not _CASH.search(account.name):
            continue
        balance = _balance(account)
        if balance >= ZERO:
            continue
        found.append(
            {
                "key": f"local:{LOCAL_RULE}:{account.code}",
                "rule": LOCAL_RULE,
                "severity": "critical",
                "subject": str(account),
                "amount": format(balance, "f"),
                "explanation": _(
                    "%(account)s is %(balance)s after the import: cash on hand can't be "
                    "negative — money was spent from it that was never put in (in Xero it was "
                    "kept as a current asset, so nothing stopped it)."
                )
                % {"account": str(account), "balance": format(balance, "f")},
                "can_fix": shareholder_loan() is not None,
                "account": account.code,
            }
        )
    return found


def check_import(batch: ImportBatch, *, user: Any = None) -> list[dict[str, Any]]:
    from numo9.assurance.models import ACTIVE_STATUSES, ExceptionFinding
    from numo9.assurance.rules.base import registry
    from numo9.assurance.runner import run

    run(batch.organisation, user=user)
    items: list[dict[str, Any]] = []
    for finding in ExceptionFinding.objects.filter(status__in=ACTIVE_STATUSES):
        try:
            rule = registry.get(finding.rule_code)
        except LookupError:
            continue
        items.append(
            {
                "key": f"finding:{finding.public_id}",
                "rule": finding.rule_code,
                "rule_name": str(rule.name),
                "severity": finding.severity,
                "subject": finding.subject_label,
                "amount": format(finding.amount, "f") if finding.amount is not None else None,
                "explanation": rule.explain(finding.details or {}),
                "can_fix": bool(getattr(rule, "has_fix", False)),
                "fix_entry": str(finding.fix_entry.public_id) if finding.fix_entry else None,
            }
        )
    for item in imported_cash_below_zero(batch):
        item["rule_name"] = str(_("Imported cash account below zero"))
        items.append(item)
    items.sort(key=lambda i: (SEVERITY_ORDER.get(i["severity"], 3), i["rule"], i["subject"]))
    batch.stats = {
        **batch.stats,
        "exceptions": {"checked_at": timezone.now().isoformat(), "items": items},
    }
    batch.save(update_fields=["stats", "updated_at"])
    return items


class FixRefused(ValidationError):
    pass


def _last_day(batch: ImportBatch) -> dt.date:
    from .tieout import xero_balances

    dates = list(xero_balances(batch))
    return max(dates) if dates else timezone.localdate()


def draft_fix(batch: ImportBatch, key: str, *, user: Any = None) -> Any:
    from numo9.assurance.fixes import create_fix_draft
    from numo9.assurance.models import ExceptionFinding
    from numo9.ledger.services import save_draft

    if key.startswith("finding:"):
        finding = ExceptionFinding.objects.filter(public_id=key.split(":", 1)[1]).first()
        if finding is None:
            raise FixRefused(_("There's no such exception."), code="xero_import.fix.unknown")
        return create_fix_draft(finding, user)
    item = next(
        (i for i in imported_cash_below_zero(batch) if i["key"] == key and i["can_fix"]), None
    )
    loan = shareholder_loan()
    if item is None or loan is None:
        raise FixRefused(
            _("There is no correcting journal to propose for this exception."),
            code="xero_import.fix.none",
        )
    account = Account.objects.get(code=item["account"])
    shortfall = -Decimal(item["amount"])
    return save_draft(
        JournalSpec(
            date=_last_day(batch),
            narration=_(
                "Correct %(account)s below zero: the money came from the shareholder (Xero import)"
            )
            % {"account": str(account)},
            journal_type=JournalCategory.ADJUSTING,
            lines=(
                LineSpec(account=account, debit=shortfall, credit=ZERO),
                LineSpec(account=loan, debit=ZERO, credit=shortfall),
            ),
        ),
        organisation=batch.organisation,
        user=user,
    )
