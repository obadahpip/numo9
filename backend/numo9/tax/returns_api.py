"""GST/HST returns API (G-03-T10), under ``/api/v1/o/<org>/tax/returns``. Feature keys
``tax.returns.read`` / ``.write`` / ``.approve``; permissions ``tax.returns.view`` /
``.prepare`` / ``.file``.

- ``GET tax/returns?registration=…`` — the returns, latest first;
- ``POST tax/returns`` ``{period, method?}`` — generate the period's return (the draft in
  progress, or a new one): 201;
- ``GET tax/returns/<id>`` — the return: its lines with their CRA labels, the entries typed on
  it, its versions and — for a draft — ``changed``: the lines the books now put differently
  (the "changed since you looked" banner);
- ``POST …/recalculate`` ``{entries?}`` — recalculate a draft from the books (and the entries);
- ``POST …/review``, ``…/send-back`` ``{reason}``, ``…/file`` ``{confirmation_no, filed_on?}``,
  ``…/amend`` ``{reason}`` — the workflow (G-03-T06 – T09; the reviewer isn't the preparer);
- ``GET …/drill?line=101`` — the documents behind a line (G-03-T05);
- ``GET …/pdf``, ``…/csv`` and ``…/xlsx`` — the worksheet (G-03-T13; XLSX G-04-T10);
- ``GET …/checklist`` — the "Ready to file" checklist (G-04-T06); ``GET …/tie-out`` — the
  tie-out to the control accounts (G-04-T04).

**QST returns (G-04-T07)** — ``GET tax/returns/qst?registration=…`` lists the organisation's QST
registrations and their returns (an organisation outside Quebec gets none: the screen is hidden,
not gated); ``POST tax/returns/qst`` ``{period}`` generates the return of a QST period (a period
of another registration is refused, ``tax.return.not_qst``). Every other action is the shared
``tax/returns/<id>/…`` above: a return's lines, entries and drill lines follow its
registration's form (the GST34 or the FPZ-500 edition in force, ``return_lines.layout``).

**Combined period view (G-04-T09)** — ``GET tax/returns/combined?year=2026``: for a Quebec
registrant, the GST/HST and the QST registrations side by side, each with **its own** filing
periods (frequency, due date, status) overlapping the year and each period's current return
(status, version, net tax and the balance to pay or refund) — a monthly QST next to a quarterly
GST/HST. Without a QST registration it lists the GST/HST one alone.

A refusal is a ``422`` ``{"code", "detail"}``; self-review is the ``403`` of A-03-T08.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import return_export, returns
from .models import FilingPeriod, ReturnMethod, ReturnStatus, TaxError, TaxReturn
from .permissions import RETURNS_FILE, RETURNS_PREPARE, RETURNS_VIEW
from .return_lines import layout

READ = "tax.returns.read"
WRITE = "tax.returns.write"
APPROVE = "tax.returns.approve"


def _person(person: Any) -> dict[str, str] | None:
    if person is None:
        return None
    return {
        "id": str(getattr(person, "public_id", "") or ""),
        "name": getattr(person, "name", "") or "",
    }


def _refused(error: TaxError) -> Response:
    return Response(
        {
            "code": getattr(error, "code", None) or "invalid",
            "detail": " ".join(str(m) for m in error.messages),
        },
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


def period_row(period: FilingPeriod) -> dict[str, Any]:
    return {
        "id": str(period.public_id),
        "start": period.start.isoformat(),
        "end": period.end.isoformat(),
        "label": str(period),
        "status": period.status,
        "due_date": period.due_date.isoformat(),
        "locked": period.status in ("filed", "paid"),
    }


def _form(period: FilingPeriod) -> dict[str, Any] | None:
    from .return_forms import form_for_period

    form = form_for_period(period)
    if form is None:
        return None
    return {
        "code": form.code,
        "edition": form.edition,
        "authority": form.authority,
        "title": form.title,
        "confirmed": form.confirmed,
    }


def return_row(tax_return: TaxReturn, *, detail: bool = False) -> dict[str, Any]:
    values = tax_return.lines or {}
    lines = layout(tax_return.period)
    row: dict[str, Any] = {
        "id": str(tax_return.public_id),
        "registration": str(tax_return.registration.public_id),
        "registration_type": tax_return.registration.type,
        "period": period_row(tax_return.period),
        "version": tax_return.version,
        "status": tax_return.status,
        "method": tax_return.method,
        "is_current": tax_return.is_current,
        "lines": [
            {
                "line": line["line"],
                "label": line["label"],
                "amount": str(values.get(line["line"], "0.00")),
                "drill": line["drill"],
                "entry": line["entry"],
                "total": line["total"],
            }
            for line in lines
        ],
        "entries": values.get("entries") or {},
        "prepared_by": _person(tax_return.prepared_by),
        "prepared_at": tax_return.prepared_at.isoformat() if tax_return.prepared_at else None,
        "reviewed_by": _person(tax_return.reviewed_by),
        "filed_by": _person(tax_return.filed_by),
        "filed_on": tax_return.filed_on.isoformat() if tax_return.filed_on else None,
        "confirmation_no": tax_return.confirmation_no,
        "amend_reason": tax_return.amend_reason,
    }
    if detail:
        row["form"] = _form(tax_return.period)
        row["versions"] = returns.versions(tax_return.period)
        row["changed"] = []
        if tax_return.status == ReturnStatus.DRAFT:
            fresh = returns.computed_lines(tax_return)
            row["changed"] = [
                {"line": line["line"], "was": str(values.get(line["line"], "0.00")), "now": now}
                for line in lines
                if str(values.get(line["line"], "0.00")) != (now := fresh[line["line"]])
            ]
    return row


def entry_lines_of(tax_return: TaxReturn) -> tuple[str, ...]:
    return tuple(line["line"] for line in layout(tax_return.period) if line["entry"])


def _return(public_id: Any) -> TaxReturn:
    found: TaxReturn | None = (
        TaxReturn.objects.select_related(
            "period", "registration", "prepared_by", "reviewed_by", "filed_by"
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound
    return found


class GenerateSerializer(serializers.Serializer[Any]):
    period = serializers.UUIDField()
    method = serializers.ChoiceField(choices=ReturnMethod.values, required=False)


class EntriesSerializer(serializers.Serializer[Any]):
    entries = serializers.DictField(
        child=serializers.DecimalField(max_digits=18, decimal_places=2), required=False
    )

    def validate_entries(self, value: dict[str, Any]) -> dict[str, Any]:
        allowed = self.context.get("entry_lines") or ()
        unknown = sorted(set(value) - set(allowed))
        if unknown:
            raise serializers.ValidationError(
                f"Only lines {', '.join(allowed)} are entered on the return."
            )
        return value


class ReturnReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True)


class ReturnFileSerializer(serializers.Serializer[Any]):
    confirmation_no = serializers.CharField(allow_blank=True)
    filed_on = serializers.DateField(required=False)


class ReturnView(APIView):
    queryset = TaxReturn._base_manager.none()


class TaxReturnListView(ReturnView):
    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_returns", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        rows = TaxReturn.objects.filter(deleted_at__isnull=True).select_related(
            "period", "registration", "prepared_by", "reviewed_by", "filed_by"
        )
        registration = request.query_params.get("registration")
        if registration:
            rows = rows.filter(registration__public_id=registration)
        rows = rows.order_by("-period__start", "-version")[:200]
        return Response({"returns": [return_row(r) for r in rows]})

    @requires_permission(RETURNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_returns_generate", request=GenerateSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = GenerateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        period = FilingPeriod.objects.filter(public_id=payload.validated_data["period"]).first()
        if period is None or current_org() is None:
            raise NotFound
        try:
            made = returns.prepare(
                period,
                request.user,
                method=payload.validated_data.get("method") or ReturnMethod.REGULAR,
            )
        except TaxError as error:
            return _refused(error)
        return Response(return_row(made, detail=True), status=status.HTTP_201_CREATED)


class TaxReturnDetailView(ReturnView):
    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(return_row(_return(public_id), detail=True))


class TaxReturnRecalculateView(ReturnView):
    @requires_permission(RETURNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_return_recalculate", request=EntriesSerializer, responses={200: dict}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        tax_return = _return(public_id)
        payload = EntriesSerializer(
            data=request.data, context={"entry_lines": entry_lines_of(tax_return)}
        )
        payload.is_valid(raise_exception=True)
        try:
            done = returns.recalculate(
                tax_return, request.user, entries=payload.validated_data.get("entries")
            )
        except TaxError as error:
            return _refused(error)
        return Response(return_row(done, detail=True))


class TaxReturnReviewView(ReturnView):
    @requires_permission(RETURNS_FILE.key)
    @requires_feature(APPROVE)
    @extend_schema(operation_id="tax_return_review", request=None, responses={200: dict})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        try:
            done = returns.review(_return(public_id), request.user)
        except TaxError as error:
            return _refused(error)
        return Response(return_row(done, detail=True))


class TaxReturnSendBackView(ReturnView):
    @requires_permission(RETURNS_FILE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="tax_return_send_back", request=ReturnReasonSerializer, responses={200: dict}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        tax_return = _return(public_id)
        payload = ReturnReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            done = returns.send_back(tax_return, request.user, payload.validated_data["reason"])
        except TaxError as error:
            return _refused(error)
        return Response(return_row(done, detail=True))


class TaxReturnFileView(ReturnView):
    @requires_permission(RETURNS_FILE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="tax_return_file", request=ReturnFileSerializer, responses={200: dict}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        tax_return = _return(public_id)
        payload = ReturnFileSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            done = returns.file(
                tax_return,
                request.user,
                confirmation_no=payload.validated_data["confirmation_no"],
                filed_on=payload.validated_data.get("filed_on"),
            )
        except TaxError as error:
            return _refused(error)
        return Response(return_row(done, detail=True))


class TaxReturnAmendView(ReturnView):
    @requires_permission(RETURNS_FILE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="tax_return_amend", request=ReturnReasonSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        tax_return = _return(public_id)
        payload = ReturnReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            made = returns.amend(tax_return, request.user, payload.validated_data["reason"])
        except TaxError as error:
            return _refused(error)
        return Response(return_row(made, detail=True), status=status.HTTP_201_CREATED)


class TaxReturnDrillView(ReturnView):
    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_drill", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .return_lines import drill_down

        tax_return = _return(public_id)
        line = request.query_params.get("line", "")
        if line not in {row["line"] for row in layout(tax_return.period)}:
            raise serializers.ValidationError({"line": ["Choose a line of the return."]})
        documents = drill_down(tax_return.period, line)
        return Response({"line": line, "documents": documents})


class TaxReturnChecklistView(ReturnView):
    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_checklist", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .return_checklist import checklist

        tax_return = _return(public_id)
        return Response(checklist(tax_return.period, tax_return))


class TaxReturnTieOutView(ReturnView):
    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_tie_out", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .return_tieout import tie_out

        return Response(tie_out(_return(public_id).period))


def registration_row(registration: Any) -> dict[str, Any]:
    return {
        "id": str(registration.public_id),
        "type": registration.type,
        "number": registration.number,
        "effective_from": (
            registration.effective_from.isoformat() if registration.effective_from else None
        ),
        "effective_to": registration.effective_to.isoformat()
        if registration.effective_to
        else None,
    }


class QstReturnListView(ReturnView):
    """QST returns (G-04-T07): the QST registrations and their returns; generate one."""

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_returns_qst", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        from numo9.orgsettings.models import TaxRegistration

        registrations = list(
            TaxRegistration.objects.filter(type="qst", deleted_at__isnull=True)
            .exclude(effective_from__isnull=True)
            .order_by("-effective_from")
        )
        rows = TaxReturn.objects.filter(
            deleted_at__isnull=True, registration__in=registrations
        ).select_related("period", "registration", "prepared_by", "reviewed_by", "filed_by")
        registration = request.query_params.get("registration")
        if registration:
            rows = rows.filter(registration__public_id=registration)
        rows = rows.order_by("-period__start", "-version")[:200]
        return Response(
            {
                "registrations": [registration_row(r) for r in registrations],
                "returns": [return_row(r) for r in rows],
            }
        )

    @requires_permission(RETURNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_returns_qst_generate", request=GenerateSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any) -> Response:
        from django.utils.translation import gettext as _

        payload = GenerateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        period = (
            FilingPeriod.objects.select_related("registration")
            .filter(public_id=payload.validated_data["period"])
            .first()
        )
        if period is None or current_org() is None:
            raise NotFound
        if period.registration.type != "qst":
            return _refused(
                TaxError(_("That period isn't a QST filing period."), code="tax.return.not_qst")
            )
        try:
            made = returns.prepare(
                period,
                request.user,
                method=payload.validated_data.get("method") or ReturnMethod.REGULAR,
            )
        except TaxError as error:
            return _refused(error)
        return Response(return_row(made, detail=True), status=status.HTTP_201_CREATED)


#: Per registration type: (net tax line, payment line, refund line) of its return.
NET_LINES = {"rt": ("109", "115", "114"), "qst": ("209", "215", "214")}


class CombinedReturnsView(ReturnView):
    """GST/HST and QST periods side by side, each with its own frequency (G-04-T09)."""

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_returns_combined", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        import datetime as dt

        from django.utils import timezone

        from numo9.orgsettings.models import TaxRegistration

        try:
            year = int(request.query_params.get("year") or timezone.localdate().year)
            start, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
        except ValueError as error:
            raise serializers.ValidationError({"year": ["Enter a year."]}) from error
        registrations = (
            TaxRegistration.objects.filter(type__in=tuple(NET_LINES), deleted_at__isnull=True)
            .exclude(effective_from__isnull=True)
            .filter(effective_from__lte=end)
            .order_by("type", "-effective_from")
        )
        out = []
        for registration in sorted(registrations, key=lambda r: (r.type != "rt", r.type)):
            periods = list(
                FilingPeriod.objects.filter(
                    registration=registration, start__lte=end, end__gte=start
                ).order_by("start")
            )
            current: dict[int, TaxReturn] = {}
            for row in TaxReturn.objects.filter(
                period__in=periods, deleted_at__isnull=True
            ).order_by("period_id", "version"):
                current[row.period_id] = row  # the latest version wins
            net, pay, refund = NET_LINES[registration.type]
            rows = []
            for period in periods:
                found = current.get(period.pk)
                values = (found.lines or {}) if found else {}
                rows.append(
                    {
                        **period_row(period),
                        "kind": period.kind,
                        "frequency": period.frequency,
                        "return": (
                            {
                                "id": str(found.public_id),
                                "status": found.status,
                                "version": found.version,
                                "net_tax": str(values.get(net, "0.00")),
                                "payment": str(values.get(pay, "0.00")),
                                "refund": str(values.get(refund, "0.00")),
                            }
                            if found
                            else None
                        ),
                    }
                )
            out.append(
                {
                    **registration_row(registration),
                    "frequency": periods[-1].frequency if periods else None,
                    "periods": rows,
                }
            )
        return Response({"year": year, "registrations": out})


class TaxReturnFileExportView(ReturnView):
    fmt = "csv"

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_export", responses={200: bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        tax_return = _return(public_id)
        locale = (getattr(request, "LANGUAGE_CODE", None) or "en-ca").lower()
        if self.fmt == "pdf":
            body, content_type = return_export.render_pdf(tax_return, locale), "application/pdf"
        elif self.fmt == "xlsx":
            body, content_type = return_export.render_xlsx(tax_return, locale), return_export.XLSX
        else:
            body, content_type = return_export.render_csv(tax_return, locale), "text/csv"
        response = HttpResponse(body, content_type=content_type)
        name = return_export.filename(tax_return, self.fmt)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class TaxReturnPdfView(TaxReturnFileExportView):
    fmt = "pdf"

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_pdf", responses={200: bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        return super().get(request, org, public_id)


class TaxReturnCsvView(TaxReturnFileExportView):
    fmt = "csv"

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_csv", responses={200: bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        return super().get(request, org, public_id)


class TaxReturnXlsxView(TaxReturnFileExportView):
    fmt = "xlsx"

    @requires_permission(RETURNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="tax_return_xlsx", responses={200: bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        return super().get(request, org, public_id)
