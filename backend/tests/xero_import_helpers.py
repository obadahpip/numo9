"""Helpers of the Xero importer tests (T-01): the fixture tree ``tests/fixtures/xero``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "xero"

#: Folder per export type (T-01-T02) — the 11 Xero exports and the tax rates list.
EXPORT_FOLDERS: tuple[str, ...] = (
    "chart_of_accounts",
    "contacts",
    "items",
    "sales_invoices",
    "bills",
    "manual_journals",
    "account_transactions",
    "fixed_assets",
    "trial_balance",
    "aged_receivables",
    "aged_payables",
    "tax_rates",
)


def fixture_path(folder: str, name: str) -> Path:
    return FIXTURES / folder / name


def fixture_bytes(folder: str, name: str) -> bytes:
    return fixture_path(folder, name).read_bytes()


def fixture_files(folder: str) -> list[Path]:
    return sorted(p for p in (FIXTURES / folder).iterdir() if p.suffix in (".csv", ".xlsx"))


def parsed_fixture(
    folder: str, name: str | None = None, *, everything: bool = False
) -> list[dict[str, Any]]:
    """A fixture's rows as the parser job leaves them: usable rows' parsed values with
    ``_file`` / ``_row`` (what the mappers read), without the database. ``everything`` keeps
    every row with ``_status`` / ``_messages`` (rejected and skipped too)."""
    path = FIXTURES / folder / name if name else fixture_files(folder)[0]
    return parsed_bytes(folder, path.name, path.read_bytes(), everything=everything)


def parsed_bytes(
    folder: str, name: str, data: bytes, *, everything: bool = False
) -> list[dict[str, Any]]:
    """``parsed_fixture`` for a file in memory (the T-01 loader and property tests build their
    datasets on the fly, ``tests/xero_dataset.py``)."""
    from numo9.xero_import.dates import detect_format
    from numo9.xero_import.dialect import inspect
    from numo9.xero_import.inspection import DATE_FIELDS
    from numo9.xero_import.schemas import parse_row
    from numo9.xero_import.signatures import detect_type, sheet_score

    found = inspect(data, name, score_sheet=sheet_score)
    columns = detect_type(found.headers, found.title_rows).columns
    records = found.records()
    dates = [(n, c[h]) for n, c in records for h, k in columns.items() if k in DATE_FIELDS]
    fmt = detect_format(dates).format if dates else "dmy"
    rows: list[dict[str, Any]] = []
    for number, cells in records:
        values = {columns[h]: v for h, v in cells.items() if h in columns}
        outcome = parse_row(folder, values, fmt)
        if everything:
            rows.append(
                {
                    **outcome.parsed,
                    "_file": name,
                    "_row": number,
                    "_status": outcome.status,
                    "_messages": outcome.messages,
                }
            )
        elif outcome.status in ("ok", "warning"):
            rows.append({**outcome.parsed, "_file": name, "_row": number})
    return rows


def fixture_batch(org: Any, folders: dict[str, str | None], **batch_values: Any) -> Any:
    """A batch of ``org`` whose files are the given fixtures, parsed into ImportRows as the
    parser job would (no object storage): ``{folder: file name or None for the first}``."""
    files = []
    for folder, name in folders.items():
        path = FIXTURES / folder / name if name else fixture_files(folder)[0]
        files.append((folder, path.name, path.read_bytes()))
    return bytes_batch(org, files, **batch_values)


def bytes_batch(org: Any, files: list[tuple[str, str, bytes]], **batch_values: Any) -> Any:
    """A batch of ``org`` whose files are ``(folder, name, bytes)``, parsed into ImportRows as the
    parser job would (no object storage); report files get their "as at" from their titles."""
    import datetime as dt
    import hashlib

    from numo9.tenancy.context import org_context
    from numo9.xero_import.dates import report_date
    from numo9.xero_import.dialect import inspect
    from numo9.xero_import.models import ImportBatch, ImportFile
    from numo9.xero_import.rowstore import NewRow, insert_rows
    from numo9.xero_import.signatures import sheet_score

    with org_context(org):
        batch = ImportBatch.objects.create(
            organisation=org,
            conversion_date=batch_values.pop("conversion_date", dt.date(2026, 7, 1)),
            **batch_values,
        )
        for folder, name, data in files:
            file = ImportFile.objects.create(
                organisation=org,
                batch=batch,
                name=name,
                export_type=folder,
                file_key=f"fixture/{name}",
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                status="parsed",
                as_at=report_date(inspect(data, name, score_sheet=sheet_score).title_rows),
            )
            rows: list[dict[str, Any]] = parsed_bytes(folder, name, data, everything=True)
            insert_rows(
                file,
                [
                    NewRow(
                        int(r["_row"]),
                        {},
                        {k: v for k, v in r.items() if not k.startswith("_")},
                        str(r["_status"]),
                        list(r["_messages"]),
                    )
                    for r in rows
                ],
            )
    return batch


def import_org(name: str = "Lakeview Test Supply Ltd", province: str = "ON") -> Any:
    """An organisation in ``province`` (its tax codes and home-province defaults), registered
    for GST/HST, no chart yet."""
    from numo9.tenancy.models import Organisation

    return prepare_org(Organisation.objects.create(name=name), province)


def prepare_org(org: Any, province: str = "ON") -> Any:
    """``org`` ready for an import test: its province, a GST/HST registration (a Xero
    organisation charging HST is registered: ITCs are claimed on its bills) and its owner with
    approval limits."""
    import datetime as dt

    from numo9.orgsettings.models import TaxRegistration
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(org):
        settings = get_settings(org)
        settings.physical_province = province
        settings.save()
        TaxRegistration(
            organisation=org,
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
    OWNERS[org.pk] = owner_with_limits(org)
    return org


#: The person running each test organisation's import (its owner, with approval limits).
OWNERS: dict[int, Any] = {}


def owner_with_limits(org: Any) -> Any:
    """The organisation's owner, allowed to approve the documents the import posts (the E-02
    approval limits apply to an import as to any approval)."""
    from decimal import Decimal

    from numo9.accounts.models import User
    from numo9.rbac.models import ApprovalDocumentType, ApprovalLimit
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import OrganisationMember

    user = User.objects.create_user(f"owner-{org.pk}@import.test", name="Import Owner")
    OrganisationMember.objects.create(organisation=org, user=user, role="owner")
    with org_context(org):
        for doc_type in ApprovalDocumentType.values:
            ApprovalLimit.objects.create(user=user, doc_type=doc_type, max_amount=Decimal("1e8"))
    return user


def decided_batch(org: Any, files: list[tuple[str, str, bytes]], **batch_values: Any) -> Any:
    """``bytes_batch`` with every mapping decision built and accepted (the review done)."""
    from numo9.tenancy.context import org_context
    from numo9.xero_import.decisions import decide
    from numo9.xero_import.models import Decision, MappingDecision
    from numo9.xero_import.review import build_decisions

    batch = bytes_batch(org, files, **batch_values)
    with org_context(org):
        build_decisions(batch)
        for decision in MappingDecision.objects.filter(batch=batch, decision=Decision.PENDING):
            decide(decision, Decision.ACCEPTED)
    return batch


def run_loaders(batch: Any, *names: str, user: Any = None) -> dict[str, Any]:
    """Run the named registered loaders (all, in order, when none named) for real."""
    from numo9.tenancy.context import org_context
    from numo9.xero_import.dryrun import LOADERS

    reports = {}
    user = user or OWNERS.get(batch.organisation_id)
    with org_context(batch.organisation):
        for loader in sorted(LOADERS.values(), key=lambda item: item.order):
            if names and loader.name not in names:
                continue
            reports[loader.name] = loader.run(batch, {"user": user})
    return reports
