"use client";

/**
 * Bulk actions of the invoices list (D-09-T09 on the D-09-T04 job): the bar's buttons — Approve,
 * Send, Send statements, Export, Print — for the selected invoices, and the job's progress and
 * result. The job runs in the background; the panel polls it and, when it ends, says how many
 * rows succeeded, were skipped or failed, lists every row that didn't succeed with its reason
 * (never a silent partial result), and links the export's CSV / the print's PDF and the results.
 */
import { Button } from "@numo9/ui";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { invoicesApi, type BulkAction, type BulkJob } from "./api";
import { ilm } from "./listMessages";

export const BULK_ACTIONS: readonly BulkAction[] = [
  "approve",
  "send",
  "statements",
  "export",
  "print",
];
export const POLL_MS = 1000;

export function BulkButtons({
  count,
  busy,
  onRun,
}: Readonly<{ count: number; busy: boolean; onRun: (action: BulkAction) => void }>) {
  const fm = useFormatMessage();
  return (
    <>
      {BULK_ACTIONS.map((action) => (
        <Button
          key={action}
          size="sm"
          disabled={busy}
          data-bulk-action={action}
          aria-label={fm(ilm.bulkLabel, { action, count })}
          onClick={() => onRun(action)}
        >
          {fm(ilm.bulkAction, { action })}
        </Button>
      ))}
    </>
  );
}

/** Start a job and follow it until it ends. */
export function useBulkJob(org: string, onDone: () => void) {
  const [job, setJob] = useState<BulkJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  const start = async (action: BulkAction, ids: string[]) => {
    setError(null);
    const result = await invoicesApi.bulk(org, action, ids);
    if (result.status === 202 && result.body?.id) setJob(result.body);
    else setError(result.body?.detail ?? "");
  };

  const id = job?.id;
  const finished = job?.status === "completed";
  useEffect(() => {
    if (!id || finished) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      void invoicesApi.bulkJob(org, id).then((result) => {
        if (cancelled || result.status !== 200) return;
        setJob(result.body);
        if (result.body.status === "completed") onDone();
      });
    }, POLL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, id, finished, job, onDone]);

  return { job, error, start, dismiss: () => setJob(null) };
}

export function BulkProgress({
  job,
  error,
  onDismiss,
}: Readonly<{ job: BulkJob | null; error: string | null; onDismiss: () => void }>) {
  const fm = useFormatMessage();
  if (error !== null)
    return (
      <div role="alert" className="rounded-md border border-border-danger p-3 text-sm text-fg">
        {fm(ilm.bulkRefused)} {error}
      </div>
    );
  if (!job) return null;
  const counts = job.counts;
  const done = job.total - counts.pending;
  const problems = job.rows.filter((row) => row.outcome === "skipped" || row.outcome === "failed");
  return (
    <section
      aria-label={fm(ilm.bulkPanel)}
      className="flex flex-col gap-2 rounded-md border border-border bg-surface-subtle p-3 text-sm"
      data-bulk-job={job.status}
    >
      <p role="status" aria-live="polite" className="font-semibold text-fg">
        {job.status === "completed"
          ? fm(ilm.bulkDone, {
              action: job.action,
              succeeded: counts.succeeded,
              skipped: counts.skipped,
              failed: counts.failed,
            })
          : fm(ilm.bulkRunning, { action: job.action, done, total: job.total })}
      </p>
      {problems.length ? (
        <ul className="flex flex-col gap-1" data-bulk-problems="">
          {problems.map((row) => (
            <li key={row.position}>
              {fm(ilm.bulkProblem, { label: row.label, message: row.message })}
            </li>
          ))}
        </ul>
      ) : null}
      {job.status === "completed" ? (
        <div className="flex flex-wrap items-center gap-3">
          {job.file ? (
            <a href={job.file} className="font-semibold underline" download>
              {fm(ilm.bulkFile, { action: job.action })}
            </a>
          ) : null}
          <a href={job.results} className="underline" download>
            {fm(ilm.bulkResults)}
          </a>
          <Button size="sm" variant="ghost" onClick={onDismiss}>
            {fm(ilm.bulkDismiss)}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
