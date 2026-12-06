"use client";

import { Badge, Button, Dialog, formatDate, formatDateTime } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import {
  onboardingApi,
  type Checklist,
  type ChecklistItem,
  type ChecklistSummary,
  type FieldErrors,
  type ItemAction,
} from "./api";
import { ckm } from "./messages";

type Filter = "all" | "mine" | "overdue";
const FILTERS: Filter[] = ["all", "mine", "overdue"];

export interface ChecklistPanelProps {
  org: string;
  workerId: string;
  /** May the person change tasks (`hr.worker.edit`)? */
  canEdit?: boolean;
}

/**
 * The worker's onboarding / offboarding checklist (M-04-T11, wireframe m04-470) — the profile's
 * Onboarding tab: the checklist (picker when there are several), where it came from, a progress
 * bar whose sentence is also a polite live region ("Tasks complete: 6 of 10."), the required tasks
 * left, filters All / Mine (the person's owner roles) / Overdue with counts, and the task rows:
 * title, assignee (owner role, with an avatar), due date, status chip in icon + word (Done,
 * Skipped, Overdue n days, Open), Required, who completed it and the note; Complete… (optional
 * note) and Skip… (note required; required tasks can't be skipped) open a dialog; Reopen. The
 * answer of every action replaces the checklist, so the completion percentage updates at once.
 */
export function ChecklistPanel({ org, workerId, canEdit = true }: ChecklistPanelProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [summaries, setSummaries] = useState<ChecklistSummary[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [pending, setPending] = useState<{ item: ChecklistItem; action: ItemAction } | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [attempt, setAttempt] = useState(0);
  // The control that opened the dialog gets the focus back when it closes (or the heading, when
  // that control is gone — a completed task offers Reopen instead).
  const opener = useRef<HTMLElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const restore = useRef(false);
  const closeDialog = useCallback(() => {
    restore.current = true;
    setPending(null);
  }, []);
  // After the dialog has unmounted (and Radix has put the focus back where it could), so this
  // timer is queued after Radix's own.
  useEffect(() => {
    if (pending !== null || !restore.current) return;
    restore.current = false;
    const timer = setTimeout(() => {
      const target = opener.current;
      if (target && target.isConnected) target.focus();
      else heading.current?.focus();
    }, 0);
    return () => clearTimeout(timer);
  }, [pending]);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void onboardingApi.checklists(org, workerId).then(async (listed) => {
      if (cancelled) return;
      if (listed.status !== 200) {
        setState("error");
        return;
      }
      setSummaries(listed.body.results);
      const first = listed.body.results[0];
      setChosen(first ? first.id : null);
      if (!first) {
        setChecklist(null);
        setState("ready");
      }
    });
    return () => {
      cancelled = true;
    };
  }, [org, workerId, attempt]);

  useEffect(() => {
    if (!chosen) return;
    let cancelled = false;
    void onboardingApi.checklist(org, chosen).then((found) => {
      if (cancelled) return;
      if (found.status === 200) {
        setChecklist(found.body);
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, chosen]);

  const act = useCallback(
    async (item: ChecklistItem, action: ItemAction, note = ""): Promise<FieldErrors | null> => {
      if (!checklist) return null;
      const result = await onboardingApi.act(org, checklist.id, item.code, action, note);
      if (result.status === 200) {
        const next = result.body as Checklist;
        setChecklist(next);
        setAnnouncement(fm(ckm.saved, { task: item.title, action, progress: next.progress.text }));
        return null;
      }
      if (result.status === 400) return result.body as FieldErrors;
      setAnnouncement(fm(ckm.actionFailed));
      return null;
    },
    [checklist, org, fm],
  );

  if (state === "loading") return <p role="status">{fm(ckm.loading)}</p>;
  if (state === "error")
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p>{fm(ckm.failed)}</p>
        <Button size="sm" variant="secondary" onClick={() => setAttempt((n) => n + 1)}>
          {fm(ckm.retry)}
        </Button>
      </div>
    );
  if (!checklist) return <p className="text-sm text-fg-muted">{fm(ckm.empty)}</p>;

  const items = checklist.items;
  const mine = items.filter((i) => checklist.my_roles.includes(i.owner_role));
  const overdue = items.filter((i) => i.overdue);
  const shown = filter === "mine" ? mine : filter === "overdue" ? overdue : items;
  const counts: Record<Filter, number> = {
    all: items.length,
    mine: mine.length,
    overdue: overdue.length,
  };
  const progress = checklist.progress;

  return (
    <section aria-labelledby={`${id}-heading`} className="flex flex-col gap-4">
      <h2
        id={`${id}-heading`}
        ref={heading}
        tabIndex={-1}
        className="text-lg font-semibold text-fg"
      >
        {fm(ckm.heading)}
      </h2>
      {summaries.length > 1 ? (
        <label className="flex items-center gap-2 text-sm text-fg">
          {fm(ckm.choose)}
          <select
            className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
            value={chosen ?? ""}
            onChange={(event) => setChosen(event.target.value)}
          >
            {summaries.map((s) => (
              <option key={s.id} value={s.id}>
                {fm(ckm.option, {
                  name: s.name,
                  kind: s.kind,
                  date: formatDate(s.anchor_date, { locale }),
                })}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <p className="text-sm text-fg-muted">
        {fm(ckm.template, {
          name: checklist.template || checklist.name,
          kind: checklist.kind,
          date: formatDate(checklist.anchor_date, { locale }),
        })}
      </p>
      <div className="flex flex-col gap-2">
        <div
          role="progressbar"
          aria-label={progress.text}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress.percent}
          className="h-2 w-full max-w-md overflow-hidden rounded-full bg-surface-muted"
        >
          <div
            className="h-full bg-surface-inverse"
            style={{ width: `${progress.percent}%` }}
            data-percent={progress.percent}
          />
        </div>
        <p className="text-sm text-fg" aria-live="polite" data-progress-text="">
          {fm(ckm.progress, { text: progress.text, percent: progress.percent })}
        </p>
        <p className="text-sm text-fg">
          {progress.required_open === 0
            ? fm(ckm.complete)
            : fm(ckm.requiredOpen, { count: progress.required_open })}
        </p>
        <p role="status" aria-live="polite" className="text-sm text-fg-muted">
          {announcement}
        </p>
      </div>
      {!canEdit ? <p className="text-sm text-fg-muted">{fm(ckm.readOnly)}</p> : null}
      <div role="group" aria-label={fm(ckm.filters)} className="flex flex-wrap gap-1">
        {FILTERS.map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={filter === value}
            className={`min-h-11 rounded-full border px-3 py-1 text-sm ${
              filter === value
                ? "border-border-strong bg-surface-muted font-semibold text-fg"
                : "border-border text-fg-muted"
            }`}
            onClick={() => setFilter(value)}
            data-checklist-filter={value}
          >
            {fm(ckm.filter, { filter: value, count: counts[value] })}
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(ckm.noTasks)}</p>
      ) : (
        <ul aria-label={fm(ckm.tasks)} className="flex flex-col divide-y divide-border">
          {shown.map((item) => (
            <TaskRow
              key={item.code}
              item={item}
              canEdit={canEdit}
              onOpen={(action) => {
                if (action === "reopen") {
                  void act(item, "reopen");
                  return;
                }
                opener.current = document.activeElement as HTMLElement | null;
                setPending({ item, action });
              }}
            />
          ))}
        </ul>
      )}
      <Dialog
        open={pending !== null}
        onOpenChange={(open) => !open && closeDialog()}
        title={pending ? fm(ckm.dialogTitle, { action: pending.action }) : ""}
        closeLabel={fm(ckm.close)}
        size="sm"
      >
        {pending ? (
          <ActionForm
            item={pending.item}
            action={pending.action}
            onCancel={closeDialog}
            onConfirm={async (note) => {
              const errors = await act(pending.item, pending.action, note);
              if (!errors) closeDialog();
              return errors;
            }}
          />
        ) : null}
      </Dialog>
    </section>
  );
}

function initials(label: string): string {
  return label
    .split(/\s+/)
    .map((word) => word[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function TaskRow({
  item,
  canEdit,
  onOpen,
}: {
  item: ChecklistItem;
  canEdit: boolean;
  onOpen: (action: ItemAction) => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const status = item.overdue ? "overdue" : item.status;
  return (
    <li
      className="flex flex-wrap items-start justify-between gap-3 py-3"
      aria-label={item.label}
      data-task={item.code}
    >
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-sm font-semibold text-fg">{item.title}</p>
        <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
          <span className="flex items-center gap-1">
            <span
              aria-hidden="true"
              className="flex size-6 items-center justify-center rounded-full bg-surface-muted text-[10px] font-semibold text-fg"
            >
              {initials(item.owner_label)}
            </span>
            {fm(ckm.owner, { owner: item.owner_label })}
          </span>
          <span>{fm(ckm.due, { date: formatDate(item.due_date, { locale }) })}</span>
          <Badge
            tone={
              status === "done"
                ? "success"
                : status === "overdue"
                  ? "warning"
                  : status === "skipped"
                    ? "neutral"
                    : "info"
            }
          >
            {fm(ckm.status, { status, days: item.overdue_days })}
          </Badge>
          {item.required ? <Badge tone="neutral">{fm(ckm.required)}</Badge> : null}
        </div>
        {item.completed_by && item.completed_at ? (
          <p className="text-xs text-fg-muted">
            {fm(ckm.doneBy, {
              name: item.completed_by.name,
              date: formatDateTime(item.completed_at, { locale }),
            })}
          </p>
        ) : null}
        {item.note ? <p className="text-sm text-fg">{item.note}</p> : null}
      </div>
      {canEdit ? (
        <div className="flex gap-2">
          {item.status === "open" ? (
            <>
              <Button
                size="sm"
                variant="primary"
                aria-label={fm(ckm.actionFor, { action: "complete", task: item.title })}
                onClick={() => onOpen("complete")}
              >
                {fm(ckm.completeTask)}
              </Button>
              {!item.required ? (
                <Button
                  size="sm"
                  variant="secondary"
                  aria-label={fm(ckm.actionFor, { action: "skip", task: item.title })}
                  onClick={() => onOpen("skip")}
                >
                  {fm(ckm.skipTask)}
                </Button>
              ) : null}
            </>
          ) : (
            <Button
              size="sm"
              variant="ghost"
              aria-label={fm(ckm.actionFor, { action: "reopen", task: item.title })}
              onClick={() => onOpen("reopen")}
            >
              {fm(ckm.reopen)}
            </Button>
          )}
        </div>
      ) : null}
    </li>
  );
}

function ActionForm({
  item,
  action,
  onCancel,
  onConfirm,
}: {
  item: ChecklistItem;
  action: ItemAction;
  onCancel: () => void;
  onConfirm: (note: string) => Promise<FieldErrors | null>;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const submit = async () => {
    if (action === "skip" && !note.trim()) {
      setError(fm(ckm.noteRequired));
      return;
    }
    setSaving(true);
    const errors = await onConfirm(note);
    setSaving(false);
    if (errors) setError(Object.values(errors).flat().join(" "));
  };
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-semibold text-fg">{item.title}</p>
      {item.description ? <p className="text-sm text-fg-muted">{item.description}</p> : null}
      <label htmlFor={`${id}-note`} className="text-sm text-fg">
        {fm(ckm.note, { action })}
      </label>
      <textarea
        id={`${id}-note`}
        rows={3}
        className="rounded-md border border-border-strong bg-surface p-2 text-sm text-fg"
        value={note}
        onChange={(event) => setNote(event.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
      />
      {error ? (
        <p id={`${id}-error`} className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="secondary" onClick={onCancel}>
          {fm(ckm.cancel)}
        </Button>
        <Button size="sm" variant="primary" onClick={() => void submit()} disabled={saving}>
          {fm(ckm.confirm, { action })}
        </Button>
      </div>
    </div>
  );
}
