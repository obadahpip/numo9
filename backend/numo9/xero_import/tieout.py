"""Tie-out engine (T-01-T45): Xero's trial balance against Numo9's, by account, at the
conversion date and at every month-end through the latest trial balance; receivables and
payables aging against their control accounts per contact; the differences ranked.

``tieout(batch)`` → a ``dict`` (stored in ``batch.stats["tieout"]``, shown by T-01-T46):

- **dates** — one per trial balance file of the batch (``ImportFile.as_at``): the one the day
  before the conversion date compares with Numo9's **opening** (the C-05 opening journal and
  anything before the conversion date), the later ones with Numo9's balances at the end of that
  day (the accounting book: lines ``both`` / ``accounting``, posted or reversed entries — the
  K-02 trial balance's lines). Each date has its rows: per Xero account code, Xero's balance
  (debit − credit), the Numo9 accounts that code became (``ExternalRef`` ``account``; Xero's
  single 820 Sales Tax is the **sum** of the GST/HST payable, ITC, PST and QST accounts it was
  split into) and their balance, and the difference; Numo9 accounts no Xero code became (made
  by Numo9 — rounding, exchange, suspense…) are rows of their own with Xero 0.00. ``difference``
  is the sum of the absolute differences: 0.00 only when every account ties;
- **subledgers** — per date after the conversion, per contact: the K-03 aging total of the
  receivables (payables) against the contact's balance on the AR (AP) control account;
- **ranking** — every non-zero difference (account or contact), largest first, with the
  **first** date it appears (the month to look at) — a 0.01 seeded in one account in one month
  comes out first with that account and that month;
- ``difference`` — the overall figure (Σ |differences| of every date and subledger): what
  finalising requires to be 0.00 (T-01-T49).

The P&L accounts compare as balances through the date (Xero's trial balance shows them year to
date; a conversion and its month-ends within one fiscal year compare like with like).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from numo9.ledger.balances import line_books
from numo9.ledger.models import Account, Book, JournalLine, SystemRole

from .loaders import common
from .models import ExportType, ExternalRef, ImportBatch

ZERO = Decimal("0.00")
SALES_TAX = "820"
TAX_ROLES = (
    SystemRole.GST_HST_PAYABLE,
    SystemRole.ITC_RECEIVABLE,
    SystemRole.PST_PAYABLE,
    SystemRole.QST_PAYABLE,
    SystemRole.QST_ITR,
)
LIVE = ("posted", "reversed")


def _money(value: Decimal) -> str:
    return format(Decimal(value).quantize(Decimal("0.01")), "f")


def xero_balances(batch: ImportBatch) -> dict[dt.date, dict[str, tuple[str, Decimal]]]:
    """{as_at: {xero code: (name, debit − credit)}} of the batch's trial balances."""
    from .loaders.opening import xero_code

    found: dict[dt.date, dict[str, tuple[str, Decimal]]] = {}
    files = {f.pk: f for f in common.files(batch, ExportType.TRIAL_BALANCE) if f.as_at}
    for row in common.rows(batch, ExportType.TRIAL_BALANCE):
        file = files.get(row.file_id)
        if file is None or file.as_at is None:
            continue
        lines = found.setdefault(file.as_at, {})
        code = xero_code(row)
        name, before = lines.get(code, (row.text("account"), ZERO))
        lines[code] = (name, before + row.amount("debit") - row.amount("credit"))
    return found


def code_groups(batch: ImportBatch) -> dict[int, str]:
    """Numo9 account id → the Xero code it stands for (820 for every split tax account)."""
    account_ct = ContentType.objects.get_for_model(Account)
    by_public = {
        ref.target_id: ref.external_id.upper()
        for ref in ExternalRef.objects.filter(external_type="account", target_ct=account_ct)
    }
    groups: dict[int, str] = {}
    for account in Account.objects.filter(public_id__in=list(by_public)):
        groups[account.pk] = by_public[str(account.public_id)]
    if SALES_TAX in groups.values():
        for account in Account.objects.filter(system_role__in=TAX_ROLES):
            groups[account.pk] = SALES_TAX
    return groups


def numo9_balances(day: dt.date, *, opening_only: bool = False) -> dict[int, Decimal]:
    """{account id: debit − credit} of the accounting book at the end of ``day`` — or, for the
    conversion date, the opening: lines before it plus the opening journal (``opening_only``)."""
    rows = JournalLine.objects.filter(book__in=line_books(Book.ACCOUNTING), entry__status__in=LIVE)
    if opening_only:
        rows = rows.filter(Q(date__lt=day) | Q(date=day, entry__type="opening"))
    else:
        rows = rows.filter(date__lte=day)
    found = rows.values("account_id").annotate(
        debit=Coalesce(Sum("debit"), ZERO), credit=Coalesce(Sum("credit"), ZERO)
    )
    return {r["account_id"]: r["debit"] - r["credit"] for r in found}


def compare(
    batch: ImportBatch, day: dt.date, xero: dict[str, tuple[str, Decimal]], groups: dict[int, str]
) -> dict[str, Any]:
    opening = day < batch.conversion_date
    numo9 = numo9_balances(batch.conversion_date if opening else day, opening_only=opening)
    accounts = {a.pk: a for a in Account.objects.filter(pk__in=list(numo9) + list(groups))}
    by_code: dict[str, Decimal] = defaultdict(lambda: ZERO)
    numo9_accounts: dict[str, list[str]] = defaultdict(list)
    for pk, code in groups.items():
        by_code[code] += numo9.get(pk, ZERO)
        numo9_accounts[code].append(accounts[pk].code)
    rows: list[dict[str, Any]] = []
    for code in sorted(set(xero) | set(by_code)):
        name, theirs = xero.get(code, ("", ZERO))
        ours = by_code.get(code, ZERO)
        rows.append(
            {
                "xero_code": code,
                "name": name or (accounts[next(pk for pk, c in groups.items() if c == code)].name),
                "numo9_codes": sorted(numo9_accounts.get(code, [])),
                "xero": _money(theirs),
                "numo9": _money(ours),
                "difference": _money(ours - theirs),
            }
        )
    for pk, amount in sorted(numo9.items(), key=lambda item: accounts[item[0]].code):
        if pk in groups or amount == ZERO:
            continue
        rows.append(
            {
                "xero_code": "",
                "name": accounts[pk].name,
                "numo9_codes": [accounts[pk].code],
                "xero": _money(ZERO),
                "numo9": _money(amount),
                "difference": _money(amount),
            }
        )
    total = sum((abs(Decimal(str(r["difference"]))) for r in rows), ZERO)
    return {
        "date": day.isoformat(),
        "kind": "conversion" if opening else "month_end",
        "rows": rows,
        "xero_total": _money(sum((v for _n, v in xero.values()), ZERO)),
        "difference": _money(total),
    }


def subledgers(day: dt.date) -> list[dict[str, Any]]:
    """Per contact: aging total vs the control account balance (AR and AP)."""
    from numo9.contacts.models import Contact
    from numo9.reports.aging import age_side

    from .loaders.common import ZERO as Z

    found = []
    for side, role, sign in (("receivables", SystemRole.AR, 1), ("payables", SystemRole.AP, -1)):
        control = Account.objects.filter(system_role=role).first()
        if control is None:
            continue
        aging = age_side(control.organisation, side, day)
        aged = {pk: sum(row.amounts.values(), Z) for pk, row in aging.rows.items()}
        lines = (
            JournalLine.objects.filter(
                account=control,
                book__in=line_books(Book.ACCOUNTING),
                entry__status__in=LIVE,
                date__lte=day,
            )
            .values("contact_id")
            .annotate(debit=Coalesce(Sum("debit"), ZERO), credit=Coalesce(Sum("credit"), ZERO))
        )
        ledger = {r["contact_id"]: sign * (r["debit"] - r["credit"]) for r in lines}
        names = {
            c.pk: c.display_name
            for c in Contact.objects.filter(pk__in=set(aged) | set(ledger) - {None})
        }
        for pk in sorted(set(aged) | set(ledger), key=lambda p: names.get(p, "")):
            gap = ledger.get(pk, ZERO) - aged.get(pk, ZERO)
            found.append(
                {
                    "date": day.isoformat(),
                    "side": side,
                    "contact": names.get(pk, ""),
                    "aging": _money(aged.get(pk, ZERO)),
                    "control": _money(ledger.get(pk, ZERO)),
                    "difference": _money(gap),
                }
            )
    return found


def tieout(batch: ImportBatch, *, save: bool = True) -> dict[str, Any]:
    xero = xero_balances(batch)
    groups = code_groups(batch)
    dates = [compare(batch, day, xero[day], groups) for day in sorted(xero)]
    contacts: list[dict[str, Any]] = []
    for day in sorted(xero):
        if day >= batch.conversion_date:
            contacts.extend(subledgers(day))
    ranking: dict[tuple[str, str], dict[str, Any]] = {}
    for date in dates:
        for row in date["rows"]:
            if Decimal(row["difference"]) != ZERO:
                key = ("account", row["xero_code"] or ",".join(row["numo9_codes"]))
                ranking.setdefault(
                    key,
                    {
                        "kind": "account",
                        "key": key[1],
                        "name": row["name"],
                        "first_date": date["date"],
                        "difference": row["difference"],
                    },
                )
    for row in contacts:
        if Decimal(row["difference"]) != ZERO:
            key = (row["side"], row["contact"])
            ranking.setdefault(
                key,
                {
                    "kind": row["side"],
                    "key": row["contact"],
                    "name": row["contact"],
                    "first_date": row["date"],
                    "difference": row["difference"],
                },
            )
    ranked = sorted(
        ranking.values(), key=lambda r: (-abs(Decimal(r["difference"])), r["first_date"], r["key"])
    )
    total = sum((Decimal(d["difference"]) for d in dates), ZERO) + sum(
        (abs(Decimal(r["difference"])) for r in contacts), ZERO
    )
    result = {
        "ran_at": timezone.now().isoformat(),
        "conversion_date": batch.conversion_date.isoformat(),
        "dates": dates,
        "subledgers": contacts,
        "ranking": ranked,
        "difference": _money(total),
        "latest": max(xero).isoformat() if xero else None,
    }
    if save:
        batch.stats = {**batch.stats, "tieout": result}
        batch.save(update_fields=["stats", "updated_at"])
    return result


# ---- drill-down and "Explain this difference" (T-01-T46) ----------------------------------------


def _previous(batch: ImportBatch, day: dt.date) -> dt.date | None:
    dates = sorted(d for d in xero_balances(batch) if d < day)
    return dates[-1] if dates else None


def drill(batch: ImportBatch, code: str, day: dt.date) -> dict[str, Any]:
    """What makes up one row of one date: the Xero trial balance rows of the code (file and row,
    the source of the figure) and the Numo9 journal lines of its accounts in the period since the
    previous date (each with its entry, source and the import row it came from, if any), and the
    explanation of the difference."""
    from .loaders.opening import xero_code

    groups = code_groups(batch)
    accounts = [pk for pk, group in groups.items() if group == code.upper()] or list(
        Account.objects.filter(code__iexact=code).values_list("pk", flat=True)
    )
    files = {f.pk: f for f in common.files(batch, ExportType.TRIAL_BALANCE) if f.as_at == day}
    xero_rows = [
        {
            **row.where,
            "account": row.text("account"),
            "debit": _money(row.amount("debit")),
            "credit": _money(row.amount("credit")),
        }
        for row in common.rows(batch, ExportType.TRIAL_BALANCE)
        if row.file_id in files and xero_code(row) == code
    ]
    since = _previous(batch, day)
    lines = JournalLine.objects.filter(
        account_id__in=accounts, book__in=line_books(Book.ACCOUNTING), entry__status__in=LIVE
    ).select_related("entry", "account")
    if day < batch.conversion_date:
        lines = lines.filter(Q(date__lt=batch.conversion_date) | Q(entry__type="opening"))
        lines = lines.filter(date__lte=batch.conversion_date)
    else:
        lines = lines.filter(date__lte=day)
        if since is not None and since >= batch.conversion_date:
            lines = lines.filter(date__gt=since)
        elif since is not None:
            lines = lines.filter(Q(date__gt=since) & ~Q(entry__type="opening"))
    found = [
        {
            "date": line.date.isoformat(),
            "journal": line.entry.number,
            "entry": str(line.entry.public_id),
            "account": line.account.code,
            "narration": line.entry.narration,
            "source_type": line.entry.source_type,
            "description": line.description,
            "debit": _money(line.debit),
            "credit": _money(line.credit),
        }
        for line in lines.order_by("date", "entry__number", "pk")[:500]
    ]
    return {
        "code": code,
        "date": day.isoformat(),
        "since": since.isoformat() if since else None,
        "xero_rows": xero_rows,
        "numo9_lines": found,
        "explanation": explain(batch, code, day, found),
    }


def explain(
    batch: ImportBatch, code: str, day: dt.date, lines: list[dict[str, Any]] | None = None
) -> str:
    """Plain words for a difference: where it first appears and the Numo9 lines that match it."""
    from django.utils.translation import gettext as _

    result = batch.stats.get("tieout") or tieout(batch, save=False)
    row = next(
        (
            r
            for d in result["dates"]
            if d["date"] == day.isoformat()
            for r in d["rows"]
            if r["xero_code"] == code or code in r["numo9_codes"]
        ),
        None,
    )
    if row is None or Decimal(row["difference"]) == ZERO:
        return str(_("This account ties out: Xero and Numo9 show the same balance."))
    gap = Decimal(row["difference"])
    first = next(
        (
            d["date"]
            for d in result["dates"]
            for r in d["rows"]
            if (r["xero_code"] == code or code in r["numo9_codes"]) and Decimal(r["difference"])
        ),
        day.isoformat(),
    )
    values = {"numo9": row["numo9"], "xero": row["xero"], "gap": _money(abs(gap)), "first": first}
    if gap > 0:
        text = (
            _(
                "Numo9 shows %(numo9)s and Xero %(xero)s: %(gap)s more in Numo9. "
                "The difference first appears at %(first)s — look at that month."
            )
            % values
        )
    else:
        text = (
            _(
                "Numo9 shows %(numo9)s and Xero %(xero)s: %(gap)s less in Numo9. "
                "The difference first appears at %(first)s — look at that month."
            )
            % values
        )
    matching = [
        line
        for line in lines or []
        if Decimal(line["debit"]) - Decimal(line["credit"]) in (gap, -gap)
    ]
    if matching:
        text += " " + _("A Numo9 line of that amount: journal %(journal)s of %(date)s.") % {
            "journal": matching[0]["journal"],
            "date": matching[0]["date"],
        }
    elif not row["xero_code"]:
        text += " " + _(
            "This account isn't in Xero's trial balance: Numo9 posted to it (rounding, exchange, "
            "a suspense…)."
        )
    else:
        text += " " + _(
            "No single Numo9 line has that amount: compare the month's lines below with Xero's."
        )
    return str(text)
