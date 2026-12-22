"use client";

import { Badge, Button, ErrorState } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  refusal,
  requestsApi,
  type DocRequestDetail,
  type RequestItem,
  type ReviewAction,
} from "./api";
import { CompletionBar, ItemStatusChip, itemStatusText, requestStatusText } from "./Checklist";
import { m } from "./messages";
import { ReasonDialog } from "./ReviewDialog";

type Asking = { kind: "reject" | "na"; item: RequestItem } | { kind: "cancel" } | null;

/** What a reviewer may do with an item now (the server's item state machine, O-03-T05). */
export function reviewActions(item: RequestItem, open: boolean): ReviewAction[] {
  if (!open) return [];
  switch (item.status) {
    case "uploaded":
      return ["accept", "reject", "na"];
    case "accepted":
      return ["reject"];
    case "pending":
    case "rejected":
      return ["na"];
    case "na":
      return ["reopen", "reject"];
  }
}

/**
 * The accountant's view of one request (O-03-T10, wireframe o03-621): status, client, tax year,
 * period, due date and who sent it; the completion bar (required items accepted or not
 * applicable); one row per item with its status chip (text), latest file (version, uploader, scan
 * state, earlier versions kept, link to the client's Documents) or note, and the review actions
 * the item allows — Accept, Reject… (comment), N/A… (reason), Ask again. A review answers with the
 * whole request, so the bar and chips update in place (announced). Send (draft) and Cancel…
 * (reason) in the header.
 */
export function RequestStatus({ requestId }: { requestId: string }) {
  const t = useFormatMessage();
  const [request, setRequest] = useState<DocRequestDetail | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [dialogError, setDialogError] = useState("");
  const [asking, setAsking] = useState<Asking>(null);
  const [announce, setAnnounce] = useState("");

  const load = useCallback(async () => {
    const result = await requestsApi.get(requestId);
    if (result.status === 200) {
      setRequest(result.body);
      setState("ready");
    } else setState("error");
  }, [requestId]);
  useEffect(() => {
    void load();
  }, [load]);

  if (state === "error")
    return (
      <ErrorState
        title={t(m.loadFailed)}
        retryLabel={t(m.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  if (!request) return <p className="text-sm text-fg-muted">{t(m.loading)}</p>;

  const open = request.status === "sent";
  const apply = (
    result: { status: number; body: DocRequestDetail & { detail?: string } },
    item?: RequestItem,
  ): boolean => {
    if (result.status !== 200) {
      const message = refusal(result) ?? t(m.failed);
      if (asking) setDialogError(message);
      else setError(message);
      return false;
    }
    setRequest(result.body);
    setAsking(null);
    setDialogError("");
    setError("");
    if (item) {
      const fresh = result.body.items.find((row) => row.id === item.id);
      if (fresh)
        setAnnounce(
          t(m.reviewed, {
            label: fresh.label,
            status: itemStatusText(t, fresh.status),
            percent: result.body.progress.percent,
          }),
        );
    }
    return true;
  };
  const review = async (item: RequestItem, action: ReviewAction, comment = "") =>
    apply(await requestsApi.review(request.id, item.id, action, comment), item);

  const progress = request.progress;
  const required = progress.required || progress.total;
  const done = progress.required ? progress.required_done : progress.done;
  return (
    <div className="flex flex-col gap-5" data-request-status={request.status}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-fg">{request.title}</h1>
            <Badge tone={open ? "warning" : request.status === "completed" ? "success" : "neutral"}>
              {requestStatusText(t, request.status)}
            </Badge>
          </div>
          <p className="text-sm text-fg-muted">
            {t(m.headerMeta, { number: request.number, organisation: request.organisation.name })}
          </p>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-fg-muted">
            {request.tax_year ? <li>{t(m.taxYearValue, { year: request.tax_year })}</li> : null}
            {request.period ? <li>{t(m.periodValue, { period: request.period })}</li> : null}
            {request.due_date ? <li>{t(m.dueValue, { date: request.due_date })}</li> : null}
            {request.sent_at ? (
              <li>
                {t(m.sentBy, {
                  date: request.sent_at.slice(0, 10),
                  name: request.sent_by?.name ?? "",
                })}
              </li>
            ) : null}
            {request.cancelled_reason ? (
              <li>{t(m.cancelledBecause, { reason: request.cancelled_reason })}</li>
            ) : null}
          </ul>
        </div>
        <div className="flex flex-wrap gap-2">
          {request.status === "draft" ? (
            <Button
              variant="primary"
              onClick={() => void requestsApi.send(request.id).then((r) => apply(r))}
            >
              {t(m.send)}
            </Button>
          ) : null}
          {request.status === "draft" || open ? (
            <Button variant="secondary" onClick={() => setAsking({ kind: "cancel" })}>
              {t(m.cancel)}
            </Button>
          ) : null}
        </div>
      </header>
      <p role="status" className="sr-only">
        {announce}
      </p>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <div className="rounded-lg border border-border bg-surface-muted p-4">
        <CompletionBar
          percent={progress.percent}
          text={t(m.completion, { percent: progress.percent, done, total: required })}
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-start text-sm">
          <thead>
            <tr className="border-b border-border text-fg-muted">
              <th scope="col" className="p-2 text-start font-semibold">
                {t(m.colItem)}
              </th>
              <th scope="col" className="p-2 text-start font-semibold">
                {t(m.colStatus)}
              </th>
              <th scope="col" className="p-2 text-start font-semibold">
                {t(m.colFile)}
              </th>
              <th scope="col" className="p-2 text-start font-semibold">
                {t(m.colReview)}
              </th>
            </tr>
          </thead>
          <tbody>
            {request.items.map((item) => {
              const current = item.uploads.find((u) => u.current) ?? item.uploads[0];
              const older = item.uploads.filter((u) => !u.current).length;
              const actions = reviewActions(item, open);
              return (
                <tr key={item.id} className="border-b border-border align-top" data-row={item.id}>
                  <th scope="row" className="p-2 text-start font-semibold text-fg">
                    {item.label}
                    <span className="block text-xs font-normal text-fg-muted">
                      {item.due_date
                        ? t(m.itemMetaDue, {
                            kind: item.required ? t(m.required) : t(m.optional),
                            date: item.due_date,
                          })
                        : item.required
                          ? t(m.required)
                          : t(m.optional)}
                    </span>
                  </th>
                  <td className="p-2">
                    <ItemStatusChip status={item.status} />
                  </td>
                  <td className="p-2 text-fg-muted">
                    {current ? (
                      <div className="flex flex-col gap-1">
                        <span className="text-fg">
                          {t(m.fileLine, {
                            name: current.document.name,
                            version: current.version,
                            who: current.uploaded_by?.name ?? "",
                          })}
                        </span>
                        {current.document.status === "scanning" ? (
                          <span>{t(m.scanning)}</span>
                        ) : current.document.status === "infected" ? (
                          <span className="text-fg-danger">{t(m.quarantined)}</span>
                        ) : null}
                        {older ? <span>{t(m.olderVersions, { count: older })}</span> : null}
                        <Link
                          className="font-semibold text-fg-link underline"
                          href={`/o/${request.organisation.id}/documents`}
                        >
                          {t(m.openDocuments)}
                        </Link>
                      </div>
                    ) : (
                      <span>{t(m.nothingYet)}</span>
                    )}
                    {item.status === "na" && item.na_reason ? (
                      <p>{t(m.naNote, { reason: item.na_reason })}</p>
                    ) : null}
                    {item.status === "rejected" && item.review_comment ? (
                      <p className="text-fg-danger">
                        {t(m.rejectNote, { comment: item.review_comment })}
                      </p>
                    ) : null}
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap gap-2">
                      {actions.includes("accept") ? (
                        <Button
                          size="sm"
                          variant="primary"
                          aria-label={t(m.acceptLabel, { label: item.label })}
                          onClick={() => void review(item, "accept")}
                        >
                          {t(m.accept)}
                        </Button>
                      ) : null}
                      {actions.includes("reject") ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-label={t(m.rejectLabel, { label: item.label })}
                          onClick={() => setAsking({ kind: "reject", item })}
                        >
                          {t(m.reject)}
                        </Button>
                      ) : null}
                      {actions.includes("na") ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-label={t(m.markNaLabel, { label: item.label })}
                          onClick={() => setAsking({ kind: "na", item })}
                        >
                          {t(m.markNa)}
                        </Button>
                      ) : null}
                      {actions.includes("reopen") ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={t(m.reopenLabel, { label: item.label })}
                          onClick={() => void review(item, "reopen")}
                        >
                          {t(m.reopen)}
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{t(m.reviewRule)}</p>
      {asking?.kind === "reject" ? (
        <ReasonDialog
          title={t(m.rejectLabel, { label: asking.item.label })}
          label={t(m.rejectComment)}
          confirm={t(m.confirmReject)}
          danger
          error={dialogError}
          onClose={() => {
            setAsking(null);
            setDialogError("");
          }}
          onConfirm={(text) => void review(asking.item, "reject", text)}
        />
      ) : null}
      {asking?.kind === "na" ? (
        <ReasonDialog
          title={t(m.markNaLabel, { label: asking.item.label })}
          label={t(m.naReason)}
          confirm={t(m.confirmNa)}
          error={dialogError}
          onClose={() => {
            setAsking(null);
            setDialogError("");
          }}
          onConfirm={(text) => void review(asking.item, "na", text)}
        />
      ) : null}
      {asking?.kind === "cancel" ? (
        <ReasonDialog
          title={t(m.cancelTitle, { number: request.number })}
          label={t(m.cancelReason)}
          confirm={t(m.cancelConfirm)}
          danger
          error={dialogError}
          onClose={() => {
            setAsking(null);
            setDialogError("");
          }}
          onConfirm={(text) =>
            void requestsApi.cancel(request.id, text).then((result) => apply(result))
          }
        />
      ) : null}
    </div>
  );
}
