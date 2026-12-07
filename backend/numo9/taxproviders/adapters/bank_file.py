"""``BankBillPaymentFileProvider`` (P-06-T11) — the bank-file route: Numo9 builds a bill-payment
file with the CRA / Revenu Québec as payee; the person uploads it to online banking and confirms
when the bank processed it.

- ``initiate(request, key)`` — builds the file for the organisation's route
  (``TaxPaymentRouteConfig.bank_file_format``):

  * **CPA 005** — one credit through the **shared EFT service** (``numo9.eft.service.write_file``,
    N-06: the originator's next file creation number, the values checked against the bank
    character set, the file re-validated against the CPA 005 layout before it is stored,
    encrypted, audited). The payee is the agency's bill-payment account (``data/payees.json``),
    the cross reference is the 15-character program account and the sundry field the period end
    (``P20260930``) — the remittance reference the CRA matches on. The file lives in the N-06
    EFT file store: A-06 Documents accept no ``.txt`` (fixed-width bank files), and EFT files
    with account numbers are kept encrypted there on purpose;
  * **CSV** — the bank's bulk bill-payment layout (payee, payee account = program account,
    amount, payment date, reference), stored in **Documents** (A-06 ``store_received``) with the
    period (``YYYY-MM``) and the tags ``tax-payment`` + the obligation kind.

  The payment is ``file_ready`` (*initiated*); the same key returns the same file, never a second
  one (and another request under the same key is an ``IdempotencyConflict``);
- ``download(ref, user)`` → (name, bytes): the file (an EFT download is counted and audited by
  N-06) and the status **downloaded** (*submitted*, P-06 rule "submitted on download");
- ``confirm(ref, confirmation)`` — the person says the bank processed it: **bank_processed**
  (*confirmed*) with their bank reference; ``reject(ref, reason)`` — **bank_rejected** (*failed*);
- ``cancel(ref)`` — **withdrawn** while the file is ready; refused once downloaded (it may already
  be at the bank) or final;
- the payee details are client input: a file is refused
  (``taxproviders.bank_file.payee_unconfirmed``) while ``client_confirmed`` is false, unless
  ``NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES`` (development and tests).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from functools import cache
from pathlib import Path
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import current_org

from ..calls import request_hash
from ..interface import (
    CancelResult,
    IdempotencyConflict,
    ObligationRef,
    PaymentRequest,
    ProviderPayment,
    ProviderRefused,
    ProviderStatus,
    ProviderUnavailable,
    Quote,
    TaxPaymentProvider,
    UnknownReference,
    from_cents,
    normalise,
)

PAYEES = Path(__file__).resolve().parent.parent / "data" / "payees.json"
SOURCE_TYPE = "taxproviders.bank_file"
CSV_HEADER = ("payee", "payee_account", "amount", "payment_date", "reference")


@cache
def payee_data() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(PAYEES.read_text(encoding="utf-8"))
    return data


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise ProviderUnavailable(
            "the bank-file provider runs in an organisation", code="taxproviders.bank_file.no_org"
        )
    return organisation


def reference(organisation: Any, key: str) -> str:
    digest = hashlib.sha256(f"{organisation.public_id}:{key}".encode()).hexdigest()
    return f"BF-{digest[:12].upper()}"


def _row(ref: str) -> Any:
    from ..models import BankBillPaymentFile

    row = BankBillPaymentFile.objects.select_for_update().filter(ref=ref).first()
    if row is None:
        raise UnknownReference(f"unknown bank file {ref}")
    return row


class BankBillPaymentFileProvider(TaxPaymentProvider):
    key: ClassVar[str] = "bank_file"
    label: ClassVar[str] = "Bank bill-payment file"
    supports_cancel_after_submit: ClassVar[bool] = False

    def quote(self, obligation: ObligationRef) -> Quote:
        return Quote(
            self.key,
            obligation.amount_cents,
            0,
            obligation.currency,
            timezone.localdate(),
            note="Upload the file to your online banking; your bank's fees apply.",
        )

    # ---- building ------------------------------------------------------------------------

    def _payee(self, agency: str) -> dict[str, Any]:
        data = payee_data()
        if not data.get("client_confirmed") and not getattr(
            settings, "NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES", False
        ):
            raise ProviderUnavailable(
                "the CRA / Revenu Québec bill-payment payee details aren't confirmed yet",
                code="taxproviders.bank_file.payee_unconfirmed",
            )
        payee: dict[str, Any] = data["payees"][agency]
        return payee

    def _config(self, organisation: Any) -> Any:
        from ..models import TaxPaymentRouteConfig

        config = TaxPaymentRouteConfig.objects.filter(deleted_at__isnull=True).first()
        if config is None:
            raise ProviderUnavailable(
                "no tax-payment route set up", code="taxproviders.bank_file.not_configured"
            )
        return config

    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
        from ..models import BankBillPaymentFile, BankFileFormat
        from ..program_accounts import parse, remittance_reference

        organisation = _organisation()
        if not idempotency_key:
            raise ProviderRefused("an idempotency key is required", code="taxproviders.key")
        digest = request_hash(request)
        with transaction.atomic():
            existing = (
                BankBillPaymentFile.objects.select_for_update()
                .filter(idempotency_key=idempotency_key)
                .first()
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflict("idempotency key reused with another request")
                return self._payment(existing)
            obligation = request.obligation
            try:
                account = parse(obligation.program_account, obligation=obligation.kind)
            except ValidationError as error:
                raise ProviderRefused(
                    str(error.messages[0]), code=str(error.code or "taxproviders.account")
                ) from error
            payee = self._payee(obligation.agency)
            config = self._config(organisation)
            ref = reference(organisation, idempotency_key)
            row = BankBillPaymentFile(
                organisation=organisation,
                ref=ref,
                idempotency_key=idempotency_key,
                request_hash=digest,
                obligation_ref=obligation.obligation_id[:120],
                agency=obligation.agency,
                program_account=account.number,
                period_end=obligation.period_end,
                amount_cents=request.amount_cents,
                format=config.bank_file_format,
            )
            if config.bank_file_format == BankFileFormat.CPA005:
                self._cpa005(row, request, payee, config, account.number)
            else:
                self._csv(row, request, payee, remittance_reference(account, obligation.period_end))
            row.save()
        return self._payment(row)

    def _cpa005(
        self, row: Any, request: PaymentRequest, payee: dict[str, Any], config: Any, number: str
    ) -> None:
        from numo9.eft import service as eft

        if config.bank_file_originator is None:
            raise ProviderUnavailable(
                "choose the EFT service the bank file is sent under",
                code="taxproviders.bank_file.originator_missing",
            )
        period_end = request.obligation.period_end
        payment = eft.Payment(
            amount=from_cents(request.amount_cents),
            due_date=request.payment_date,
            institution=payee["institution"],
            transit=payee["transit"],
            account=payee["account"],
            payee_name=payee["short_name"],
            cross_reference=number,
            sundry=f"P{period_end:%Y%m%d}" if period_end else "",
            transaction_code=str(payee_data().get("transaction_code", "")),
        )
        try:
            stored = eft.write_file(
                config.bank_file_originator,
                [payment],
                source_type=SOURCE_TYPE,
                source_id=row.ref,
                due_date=request.payment_date,
                prefix="TAX",
                today=timezone.localdate(),
            )
        except eft.EFTRefused as error:
            raise ProviderRefused(error.text(), code=error.code, problems=error.problems) from error
        row.eft_file = stored
        row.file_name = stored.file_name
        row.sha256 = stored.sha256

    def _csv(self, row: Any, request: PaymentRequest, payee: dict[str, Any], ref: str) -> None:
        from numo9.files.models import DocumentSource
        from numo9.files.services import store_received

        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\r\n")
        writer.writerow(CSV_HEADER)
        writer.writerow(
            (
                payee["csv_payee"],
                row.program_account,
                f"{from_cents(request.amount_cents):.2f}",
                request.payment_date.isoformat(),
                ref,
            )
        )
        data = buffer.getvalue().encode("utf-8")
        name = f"tax-payment-{request.payment_date:%Y%m%d}-{row.ref}.csv"
        document = store_received(row.organisation, name, data, source=DocumentSource.UPLOAD)
        period_end = request.obligation.period_end
        document.period = f"{period_end:%Y-%m}" if period_end else ""
        document.tags = ["tax-payment", request.obligation.kind]
        document.save(update_fields=["period", "tags", "updated_at"])
        row.document = document
        row.file_name = name
        row.sha256 = hashlib.sha256(data).hexdigest()

    # ---- status --------------------------------------------------------------------------

    def _payment(self, row: Any) -> ProviderPayment:
        artifact = {"format": row.format, "file_name": row.file_name}
        if row.eft_file_id:
            artifact["eft_file"] = str(row.eft_file.public_id)
        if row.document_id:
            artifact["document"] = str(row.document.public_id)
        return ProviderPayment(
            self.key,
            row.ref,
            normalise(self.key, row.raw_status),
            row.raw_status,
            row.amount_cents,
            confirmation_no=row.confirmation_no,
            message=row.failure_reason,
            artifact=artifact,
        )

    def _status(self, row: Any) -> ProviderStatus:
        return ProviderStatus(
            row.ref,
            normalise(self.key, row.raw_status),
            row.raw_status,
            row.confirmation_no,
            row.failure_reason,
            timezone.now(),
        )

    def status(self, ref: str) -> ProviderStatus:
        _organisation()
        with transaction.atomic():
            return self._status(_row(ref))

    def cancel(self, ref: str) -> CancelResult:
        from ..models import BankFileStatus

        _organisation()
        with transaction.atomic():
            row = _row(ref)
            if row.raw_status != BankFileStatus.FILE_READY:
                reason = (
                    "the file was downloaded: it may already be at your bank — cancel it there"
                    if row.raw_status == BankFileStatus.DOWNLOADED
                    else f"the payment is already {row.raw_status}"
                )
                return CancelResult(ref, False, normalise(self.key, row.raw_status), reason)
            row.raw_status = BankFileStatus.WITHDRAWN
            row.save(update_fields=["raw_status", "updated_at"])
            return CancelResult(ref, True, normalise(self.key, row.raw_status))

    # ---- the person's steps --------------------------------------------------------------

    def download(self, ref: str, user: Any = None) -> tuple[str, bytes]:
        from numo9.eft.files import read

        from ..models import BankFileStatus

        _organisation()
        with transaction.atomic():
            row = _row(ref)
            if row.raw_status == BankFileStatus.WITHDRAWN:
                raise ProviderRefused(
                    "the file was withdrawn", code="taxproviders.bank_file.withdrawn"
                )
            if row.eft_file_id:
                content = read(row.eft_file, user)
            else:
                from numo9.files.storage import open_object

                with open_object(row.document.file_key) as handle:
                    content = handle.read()
            if row.raw_status == BankFileStatus.FILE_READY:
                row.raw_status = BankFileStatus.DOWNLOADED
                row.downloaded_at = timezone.now()
                row.save(update_fields=["raw_status", "downloaded_at", "updated_at"])
            return row.file_name, content

    def confirm(self, ref: str, confirmation: str) -> ProviderStatus:
        from ..models import BankFileStatus

        text = " ".join((confirmation or "").split())[:40]
        if not text:
            raise ProviderRefused(
                "enter the bank's reference for the payment",
                code="taxproviders.bank_file.confirmation",
            )
        _organisation()
        with transaction.atomic():
            row = _row(ref)
            if row.raw_status == BankFileStatus.BANK_PROCESSED:
                return self._status(row)
            if row.raw_status not in (BankFileStatus.FILE_READY, BankFileStatus.DOWNLOADED):
                raise ProviderRefused(
                    f"the payment is already {row.raw_status}",
                    code="taxproviders.bank_file.final",
                )
            row.raw_status = BankFileStatus.BANK_PROCESSED
            row.confirmation_no = text
            row.confirmed_at = timezone.now()
            row.save(update_fields=["raw_status", "confirmation_no", "confirmed_at", "updated_at"])
            return self._status(row)

    def reject(self, ref: str, reason: str) -> ProviderStatus:
        from ..models import BankFileStatus

        _organisation()
        with transaction.atomic():
            row = _row(ref)
            if row.raw_status not in (BankFileStatus.FILE_READY, BankFileStatus.DOWNLOADED):
                raise ProviderRefused(
                    f"the payment is already {row.raw_status}",
                    code="taxproviders.bank_file.final",
                )
            row.raw_status = BankFileStatus.BANK_REJECTED
            row.failure_reason = " ".join((reason or "").split())[:200] or "Rejected by the bank."
            row.save(update_fields=["raw_status", "failure_reason", "updated_at"])
            return self._status(row)
