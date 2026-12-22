"use client";

/**
 * Console → CRA payroll tables (N-12-T14), `/console/payroll-editions`: download the template,
 * upload a filled edition (drop zone or file picker), see the row-level validation report at once
 * (an unreadable file: the parse errors, nothing stored; a readable one: the edition, validated or
 * a draft with its problems), and the editions with status chips and their periods in force. Each
 * edition opens its review page (diff and activation, `EditionDetailScreen`).
 */
import { Badge, Button, EmptyState, ErrorState } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type DragEvent } from "react";

import { usePlatformMe } from "@/console/shell/ConsoleFrame";
import { useFormatMessage } from "@/i18n";

import {
  editionsApi,
  refusalText,
  templateUrl,
  type Edition,
  type EditionDetail,
  type EditionRefusal,
  type RowProblem,
} from "./api";
import { em } from "./messages";
import { EditionStatusChip, ReportTable, useInForce } from "./parts";

const ACCEPT =
  ".xlsx,.csv,.json,application/json,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export const editionHref = (id: string) => `/console/payroll-editions/${encodeURIComponent(id)}`;

type UploadOutcome =
  | { kind: "edition"; edition: EditionDetail }
  | { kind: "refused"; message: string; problems: RowProblem[] };

/** The platform permission that uploads, validates and activates editions. */
export const MANAGE = "platform.payroll_editions.manage";

export function EditionsScreen({ canManage }: { canManage?: boolean }) {
  const fm = useFormatMessage();
  const me = usePlatformMe();
  const manage = canManage ?? Boolean(me?.permissions.includes(MANAGE));
  const [editions, setEditions] = useState<Edition[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    void editionsApi.list().then((result) => {
      if (!live) return;
      if (result.status === 200) {
        setEditions(result.body.editions);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      live = false;
    };
  }, [attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(em.loadFailed)}
        retryLabel={fm(em.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }

  return (
    <div className="flex flex-col gap-6" data-console-payroll-editions="">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(em.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(em.intro)}</p>
        <p className="flex flex-wrap gap-4 text-sm">
          <a className="font-semibold text-fg-accent underline" href={templateUrl("xlsx")} download>
            {fm(em.templateXlsx)}
          </a>
          <a className="text-fg-accent underline" href={templateUrl("schema")} download>
            {fm(em.templateSchema)}
          </a>
        </p>
      </div>
      {manage ? <UploadPanel onUploaded={() => setAttempt((n) => n + 1)} /> : null}
      <EditionList editions={editions} />
    </div>
  );
}

function UploadPanel({ onUploaded }: { onUploaded: () => void }) {
  const fm = useFormatMessage();
  const id = useId();
  const picker = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState("");
  const [outcome, setOutcome] = useState<UploadOutcome | null>(null);

  const send = async (file: File) => {
    setBusy(file.name);
    setOutcome(null);
    const result = await editionsApi.upload(file);
    setBusy("");
    if (result.status === 201) {
      setOutcome({ kind: "edition", edition: result.body as EditionDetail });
      onUploaded();
      return;
    }
    const body = result.body as EditionRefusal | undefined;
    setOutcome({
      kind: "refused",
      message: refusalText(body) || fm(em.failed),
      problems: body?.errors ?? [],
    });
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) void send(file);
  };

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4" data-edition-upload="">
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(em.uploadTitle)}
      </h2>
      <div
        data-dropzone=""
        data-dragging={dragging ? "" : undefined}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={[
          "flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-8 text-center",
          dragging ? "border-fg bg-surface-accent-subtle" : "border-border",
        ].join(" ")}
      >
        <p className="text-base font-semibold text-fg">{fm(em.dropTitle)}</p>
        <Button variant="secondary" disabled={busy !== ""} onClick={() => picker.current?.click()}>
          {fm(em.chooseFile)}
        </Button>
        <input
          ref={picker}
          type="file"
          accept={ACCEPT}
          aria-label={fm(em.chooseFile)}
          className="sr-only"
          tabIndex={-1}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void send(file);
            event.target.value = "";
          }}
        />
        <p className="text-xs text-fg-muted">{fm(em.dropHelp)}</p>
      </div>
      <div role="status" aria-live="polite" className="flex flex-col gap-3">
        {busy ? <p className="text-sm text-fg-muted">{fm(em.uploading, { name: busy })}</p> : null}
        {outcome?.kind === "edition" ? (
          <p
            className={`text-sm font-semibold ${
              outcome.edition.status === "validated" ? "text-fg-success" : "text-fg-warning"
            }`}
            data-upload-result={outcome.edition.status}
          >
            {outcome.edition.status === "validated"
              ? fm(em.uploadedValid, { name: outcome.edition.name })
              : fm(em.uploadedDraft, {
                  name: outcome.edition.name,
                  count: outcome.edition.problems,
                })}
            <Link className="ms-1 text-fg-accent underline" href={editionHref(outcome.edition.id)}>
              {fm(em.openEdition, { name: outcome.edition.name })}
            </Link>
          </p>
        ) : null}
        {outcome?.kind === "refused" ? (
          <p className="text-sm font-semibold text-fg-danger" data-upload-result="refused">
            {outcome.message}
          </p>
        ) : null}
      </div>
      {outcome?.kind === "refused" && outcome.problems.length > 0 ? (
        <ReportTable problems={outcome.problems} />
      ) : null}
      {outcome?.kind === "edition" && outcome.edition.validation_report.length > 0 ? (
        <ReportTable problems={outcome.edition.validation_report} />
      ) : null}
    </section>
  );
}

function EditionList({ editions }: { editions: Edition[] | null }) {
  const fm = useFormatMessage();
  const id = useId();
  const inForce = useInForce();
  if (editions === null) return null;
  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-3">
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(em.listTitle)}
      </h2>
      {editions.length === 0 ? (
        <EmptyState title={fm(em.empty)} headingLevel={3} />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-fg-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colEdition)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colStatus)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colInForce)}
                </th>
                <th scope="col" className="px-3 py-2 text-end font-semibold">
                  {fm(em.colProblems)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colUploaded)}
                </th>
              </tr>
            </thead>
            <tbody>
              {editions.map((edition) => (
                <tr key={edition.id} className="border-t border-border" data-edition={edition.id}>
                  <td className="px-3 py-2">
                    <Link
                      className="font-semibold text-fg-accent underline"
                      href={editionHref(edition.id)}
                    >
                      {edition.name}
                    </Link>
                    {!edition.confirmed ? (
                      <Badge tone="warning" className="ms-2">
                        {fm(em.unconfirmed)}
                      </Badge>
                    ) : null}
                  </td>
                  <td className="px-3 py-2">
                    <EditionStatusChip edition={edition} />
                  </td>
                  <td className="px-3 py-2 text-fg">{inForce(edition)}</td>
                  <td className="px-3 py-2 text-end tabular-nums">{edition.problems}</td>
                  <td className="px-3 py-2 text-fg-muted">
                    {edition.uploaded_by?.name ?? fm(em.system)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
