"use client";

import { Button, Dialog, INPUT_BASE } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import {
  refusal,
  tasksApi,
  type Assignee,
  type BulkAnswer,
  type BulkLine,
  type BulkOutcome,
} from "./api";
import { m } from "./messages";

const OUTCOME_LABELS: Record<BulkOutcome, typeof m.outcome_change> = {
  change: m.outcome_change,
  no_change: m.outcome_no_change,
  unchanged: m.outcome_no_change,
  skipped: m.outcome_skipped,
  changed: m.outcome_changed,
  failed: m.outcome_failed,
};

const OUTCOME_TONES: Record<BulkOutcome, string> = {
  change: "bg-surface-success-subtle text-fg",
  changed: "bg-surface-success-subtle text-fg",
  no_change: "bg-surface-muted text-fg",
  unchanged: "bg-surface-muted text-fg",
  skipped: "bg-surface-warning-subtle text-fg",
  failed: "bg-surface-danger-subtle text-fg-danger",
};

function lineDetail(t: FormatMessage, line: BulkLine): string {
  if (line.detail) return line.detail;
  const before = line.before?.name ?? t(m.unassigned);
  const after = line.after?.name ?? t(m.unassigned);
  return t(m.bulkMove, { before, after });
}

function Lines({ lines }: { lines: BulkLine[] }) {
  const t = useFormatMessage();
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm">
        <caption className="sr-only">{t(m.bulkLinesCaption)}</caption>
        <thead className="sr-only">
          <tr>
            <th scope="col">{t(m.colTask)}</th>
            <th scope="col">{t(m.colAssignee)}</th>
            <th scope="col">{t(m.colStatus)}</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <tr key={line.task} className="border-t border-border" data-line={line.outcome}>
              <td className="py-1.5 pe-2 font-semibold text-fg">
                {line.title || t(m.bulkUnknownTask)}
              </td>
              <td className="py-1.5 pe-2 text-fg">{lineDetail(t, line)}</td>
              <td className="py-1.5 text-end">
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-bold ${OUTCOME_TONES[line.outcome]}`}
                >
                  {t(OUTCOME_LABELS[line.outcome])}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Bulk reassign (O-06-T10, wireframe o06-652; the V-03 pattern): pick the new assignee, **preview**
 * (nothing written: change / no change / skipped with its reason, for every selected task), then
 * confirm — the server applies it task by task and answers one result line each (reassigned,
 * unchanged, skipped, failed) with the totals. Close reloads the list.
 */
export function BulkReassign({
  practice,
  tasks,
  onClose,
}: {
  practice: string;
  tasks: string[];
  onClose: (changed: boolean) => void;
}) {
  const t = useFormatMessage();
  const pickerId = useId();
  const [people, setPeople] = useState<Assignee[]>([]);
  const [assignee, setAssignee] = useState("");
  const [preview, setPreview] = useState<BulkAnswer | null>(null);
  const [result, setResult] = useState<BulkAnswer | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void tasksApi.assignees(practice).then((answer) => {
      if (answer.status === 200 && Array.isArray(answer.body.assignees))
        setPeople(answer.body.assignees);
    });
  }, [practice]);

  const ask = async (confirm: boolean) => {
    setBusy(true);
    setError("");
    const answer = await tasksApi.bulkReassign(practice, tasks, assignee || null, confirm);
    setBusy(false);
    if (answer.status !== 200) {
      setError(refusal(answer) ?? t(m.failed));
      return;
    }
    if (confirm) setResult(answer.body);
    else setPreview(answer.body);
  };

  const totals = (result ?? preview)?.totals ?? {};
  const change = preview?.totals.change ?? 0;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose(Boolean(result)))}
      title={t(m.bulkTitle, { count: tasks.length })}
      closeLabel={t(m.close)}
      footer={
        result ? (
          <Button variant="primary" onClick={() => onClose(true)}>
            {t(m.close)}
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={() => onClose(false)}>
              {t(m.cancel)}
            </Button>
            {preview ? (
              <Button
                variant="primary"
                disabled={busy || change === 0}
                onClick={() => void ask(true)}
              >
                {t(m.bulkConfirm, { count: change })}
              </Button>
            ) : (
              <Button variant="primary" disabled={busy} onClick={() => void ask(false)}>
                {t(m.bulkPreview)}
              </Button>
            )}
          </>
        )
      }
    >
      <div className="flex flex-col gap-3" data-bulk-reassign="">
        <p className="text-sm text-fg-muted">{t(result ? m.bulkStepResult : m.bulkStepPreview)}</p>
        {!result ? (
          <label className="flex flex-col gap-1 text-sm font-semibold text-fg" htmlFor={pickerId}>
            {t(m.bulkAssignee)}
            <select
              id={pickerId}
              className={`${INPUT_BASE} border-border`}
              value={assignee}
              onChange={(event) => {
                setAssignee(event.target.value);
                setPreview(null); // a new assignee needs a new preview
              }}
            >
              <option value="">{t(m.unassigned)}</option>
              {people.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
        {preview || result ? (
          <p role="status" className="text-sm font-bold text-fg">
            {result
              ? t(m.bulkResultTotals, {
                  changed: totals.changed ?? 0,
                  same: totals.unchanged ?? 0,
                  skipped: totals.skipped ?? 0,
                  failed: totals.failed ?? 0,
                })
              : t(m.bulkPreviewTotals, {
                  change: totals.change ?? 0,
                  same: totals.no_change ?? 0,
                  skipped: totals.skipped ?? 0,
                })}
          </p>
        ) : null}
        {result ? <Lines lines={result.lines} /> : preview ? <Lines lines={preview.lines} /> : null}
      </div>
    </Dialog>
  );
}
