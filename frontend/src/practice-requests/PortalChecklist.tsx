"use client";

import { Button, ErrorState } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { ACCEPTED_EXTENSIONS } from "@/files/api";
import { precheck } from "@/files/upload";
import { useFormatMessage } from "@/i18n";

import {
  portalApi,
  refusal,
  requestPages,
  uploadItemFile,
  type DocRequest,
  type DocRequestDetail,
  type RequestItem,
} from "./api";
import { Checklist, type ChecklistItem } from "./Checklist";
import { p } from "./portalMessages";
import { ReasonDialog } from "./ReviewDialog";

type Transfer = { name: string; percent: number } | { error: string } | null;

const ACCEPT = ACCEPTED_EXTENSIONS.map((extension) => `.${extension}`).join(",");

/** The items the client can still act on (upload, replace, not applicable). */
function actionable(item: RequestItem): boolean {
  return item.status === "pending" || item.status === "rejected" || item.status === "uploaded";
}

/**
 * The client's checklist (O-03-T11, wireframes o03-622 / o03-623) — a standalone component the
 * O-05 portal shell embeds (O-05-T13); until that shell exists it is mounted at
 * `/o/:org/document-requests/:request` beside the organisation's Documents. One column of large
 * cards: drop a file on an item's zone, choose one, or take a photo (`capture="environment"`, the
 * rear camera on a phone); type and the 25 MB limit are checked before sending, the upload shows
 * its progress, a duplicate is warned about, "Replace the file" sends a new version (the earlier
 * one stays in the history) and "Not applicable…" asks why. Every target is ≥ 44 px.
 */
/** Where the portal pages of the requests are: the organisation app's by default; the O-05 portal
 * passes its own (`/portal/<org>/documents…`, O-05-T13). */
export interface RequestPortalPages {
  portalList: (org: string) => string;
  portal: (org: string, id: string) => string;
}

export function PortalChecklist({
  org,
  requestId,
  pages = requestPages,
}: {
  org: string;
  requestId: string;
  pages?: RequestPortalPages;
}) {
  const t = useFormatMessage();
  const [request, setRequest] = useState<DocRequestDetail | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [transfers, setTransfers] = useState<Record<string, Transfer>>({});
  const [over, setOver] = useState<string | null>(null);
  const [asking, setAsking] = useState<RequestItem | null>(null);
  const [dialogError, setDialogError] = useState("");
  const [status, setStatus] = useState("");

  const load = useCallback(async () => {
    const result = await portalApi.get(org, requestId);
    if (result.status === 200) {
      setRequest(result.body);
      setState("ready");
    } else setState("error");
  }, [org, requestId]);
  useEffect(() => {
    void load();
  }, [load]);

  const send = async (item: RequestItem, file: File) => {
    const refused = precheck(file);
    if (refused?.kind === "refused") {
      const message = t(refused.reason === "size" ? p.tooLarge : p.wrongType, { name: file.name });
      setTransfers((all) => ({ ...all, [item.id]: { error: message } }));
      return;
    }
    setTransfers((all) => ({ ...all, [item.id]: { name: file.name, percent: 0 } }));
    const answer = await uploadItemFile(org, requestId, item.id, file, (percent) =>
      setTransfers((all) => ({ ...all, [item.id]: { name: file.name, percent } })),
    );
    if (answer.status === 201 && answer.body) {
      setRequest(answer.body);
      setTransfers((all) => ({ ...all, [item.id]: null }));
      setStatus(answer.body.warning || t(p.sent, { name: file.name }));
      return;
    }
    const message =
      (answer.body && refusal({ status: answer.status, body: answer.body })) ||
      t(p.uploadFailed, { name: file.name });
    setTransfers((all) => ({ ...all, [item.id]: { error: message } }));
  };

  if (state === "error")
    return (
      <ErrorState
        title={t(p.loadFailed)}
        retryLabel={t(p.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  if (!request) return <p className="text-sm text-fg-muted">{t(p.loading)}</p>;

  const open = request.status === "sent";
  const byId = new Map(request.items.map((item) => [item.id, item]));
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4" data-portal-checklist="">
      <Link className="text-sm font-semibold text-fg-link underline" href={pages.portalList(org)}>
        {t(p.backToList)}
      </Link>
      <p role="status" className="text-sm font-medium text-fg" data-status="">
        {status}
      </p>
      <Checklist
        title={request.title}
        practice={request.practice.name}
        dueDate={request.due_date}
        message={request.message}
        items={request.items}
        done={request.progress.done}
        percent={
          request.progress.total ? (100 * request.progress.done) / request.progress.total : 0
        }
        headingLevel={1}
        renderItem={(row: ChecklistItem) => {
          const item = byId.get(row.id) as RequestItem;
          return (
            <ItemArea
              item={item}
              open={open && actionable(item)}
              transfer={transfers[item.id] ?? null}
              over={over === item.id}
              onOver={(on) => setOver(on ? item.id : null)}
              onFile={(file) => void send(item, file)}
              onNotApplicable={() => setAsking(item)}
            />
          );
        }}
      />
      {request.status === "completed" ? (
        <p className="text-sm font-semibold text-fg-success">{t(p.closed)}</p>
      ) : null}
      {asking ? (
        <ReasonDialog
          title={t(p.notApplicableLabel, { label: asking.label })}
          label={t(p.reasonLabel)}
          confirm={t(p.send)}
          error={dialogError}
          onClose={() => {
            setAsking(null);
            setDialogError("");
          }}
          onConfirm={(reason) =>
            void portalApi.notApplicable(org, requestId, asking.id, reason).then((result) => {
              if (result.status === 200) {
                setRequest(result.body);
                setAsking(null);
                setDialogError("");
              } else setDialogError(refusal(result) ?? t(p.loadFailed));
            })
          }
        />
      ) : null}
    </div>
  );
}

function ItemArea({
  item,
  open,
  transfer,
  over,
  onOver,
  onFile,
  onNotApplicable,
}: {
  item: RequestItem;
  open: boolean;
  transfer: Transfer;
  over: boolean;
  onOver: (on: boolean) => void;
  onFile: (file: File) => void;
  onNotApplicable: () => void;
}) {
  const t = useFormatMessage();
  const browse = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const current = item.uploads.find((upload) => upload.current);
  const pick = (files: FileList | null) => {
    const file = files?.[0];
    if (file) onFile(file);
  };
  return (
    <div className="flex flex-col gap-3">
      {item.status === "accepted" && current ? (
        <p className="text-sm text-fg-muted">
          {t(p.acceptedFile, { name: current.document.name })}
        </p>
      ) : null}
      {item.status === "uploaded" && current ? (
        <p className="text-sm text-fg">
          {t(p.current, { name: current.document.name })}
          {current.document.status === "scanning" ? (
            <span className="block text-xs text-fg-muted">{t(p.checking)}</span>
          ) : null}
        </p>
      ) : null}
      {item.status === "rejected" && item.review_comment ? (
        <p className="text-sm font-medium text-fg-danger">
          {t(p.accountantSays, { comment: item.review_comment })}
        </p>
      ) : null}
      {item.status === "na" && item.na_reason ? (
        <p className="text-sm text-fg-muted">{t(p.youSaid, { reason: item.na_reason })}</p>
      ) : null}
      {transfer && "percent" in transfer ? (
        <div className="flex flex-col gap-1">
          <div
            role="progressbar"
            aria-label={t(p.uploadProgress, { name: transfer.name })}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={transfer.percent}
            className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
          >
            <div
              className="h-full rounded-full bg-surface-inverse"
              style={{ width: `${transfer.percent}%` }}
            />
          </div>
          <p className="text-sm text-fg">
            {t(p.uploading, { name: transfer.name, percent: transfer.percent })}
          </p>
        </div>
      ) : null}
      {transfer && "error" in transfer ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {transfer.error}
        </p>
      ) : null}
      {open ? (
        <>
          <input
            ref={browse}
            type="file"
            accept={ACCEPT}
            className="sr-only"
            tabIndex={-1}
            aria-label={
              item.status === "uploaded"
                ? t(p.replaceLabel, { label: item.label })
                : t(p.browseLabel, { label: item.label })
            }
            onChange={(event) => {
              pick(event.target.files);
              event.target.value = "";
            }}
          />
          <input
            ref={camera}
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            tabIndex={-1}
            aria-label={t(p.photoLabel, { label: item.label })}
            onChange={(event) => {
              pick(event.target.files);
              event.target.value = "";
            }}
          />
          {item.status === "uploaded" ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={() => browse.current?.click()}>
                {t(p.replace)}
              </Button>
              <span className="text-xs text-fg-muted">{t(p.historyKept)}</span>
            </div>
          ) : (
            <div
              data-drop-zone=""
              data-over={over ? "" : undefined}
              onDragOver={(event) => {
                event.preventDefault();
                onOver(true);
              }}
              onDragLeave={() => onOver(false)}
              onDrop={(event) => {
                event.preventDefault();
                onOver(false);
                pick(event.dataTransfer?.files ?? null);
              }}
              className={`flex flex-col items-stretch gap-2 rounded-lg border-2 border-dashed p-4 sm:flex-row sm:items-center sm:justify-between ${
                over
                  ? "border-border-accent bg-surface-accent-subtle"
                  : "border-border-strong bg-surface-muted"
              }`}
            >
              <span className="hidden text-sm text-fg-muted sm:inline">{t(p.dropHere)}</span>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button
                  variant={item.status === "rejected" ? "primary" : "secondary"}
                  onClick={() => browse.current?.click()}
                >
                  {item.status === "rejected" ? t(p.replace) : t(p.browse)}
                </Button>
                <Button variant="secondary" onClick={() => camera.current?.click()}>
                  {t(p.photo)}
                </Button>
              </div>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-fg-muted">{t(p.limits)}</span>
            <Button
              variant="ghost"
              aria-label={t(p.notApplicableLabel, { label: item.label })}
              onClick={onNotApplicable}
            >
              {t(p.notApplicable)}
            </Button>
          </div>
        </>
      ) : null}
    </div>
  );
}

/** The organisation's requests (portal list, O-03-T11): newest first with their progress. */
export function PortalRequestsList({
  org,
  pages = requestPages,
  headingLevel = 1,
}: {
  org: string;
  pages?: RequestPortalPages;
  /** 2 when embedded under another page heading (the portal's Documents, O-05-T13). */
  headingLevel?: 1 | 2;
}) {
  const t = useFormatMessage();
  const [rows, setRows] = useState<DocRequest[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    const result = await portalApi.list(org);
    if (result.status === 200) {
      setRows(result.body.requests);
      setFailed(false);
    } else setFailed(true);
  }, [org]);
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4" data-portal-requests="">
      <div className="flex flex-col gap-1">
        {headingLevel === 1 ? (
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{t(p.title)}</h1>
        ) : (
          <h2 className="text-xl font-bold text-fg">{t(p.title)}</h2>
        )}
        <p className="text-sm text-fg-muted">{t(p.intro)}</p>
      </div>
      {failed ? (
        <ErrorState
          title={t(p.loadFailed)}
          retryLabel={t(p.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : rows === null ? (
        <p className="text-sm text-fg-muted">{t(p.loading)}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{t(p.empty)}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {rows.map((row) => (
            <li key={row.id} className="rounded-lg border border-border p-4">
              <Link
                className="text-base font-semibold text-fg-link underline"
                href={pages.portal(org, row.id)}
              >
                {row.title}
              </Link>
              <p className="text-sm text-fg-muted">
                {t(p.listMeta, {
                  practice: row.practice.name,
                  progress: t(p.open, { done: row.progress.done, total: row.progress.total }),
                })}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
