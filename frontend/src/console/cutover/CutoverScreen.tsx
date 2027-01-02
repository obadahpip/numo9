"use client";

/**
 * Console › Cut-over (T-05-T02): the go-live checklist seeded from the cut-over runbook — every
 * step with its owner, planned and actual minutes (a live timer while it runs), status, check and
 * rollback note — and the actions its status allows: Start, Done, Roll back and Skip (both with
 * a required note), Reopen. The go/no-go gate (CO-00) is shown above the list; the server
 * enforces the gate and the order and answers 409 with the reason, shown in place. People with
 * console access but without `platform.cutover.manage` see the checklist read-only.
 */
import { Badge, Button, Dialog, Input } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { usePlatformMe } from "@/console/shell/ConsoleFrame";
import { useFormatMessage } from "@/i18n";

import {
  actionsFor,
  elapsedMinutes,
  getChecklist,
  NOTE_REQUIRED,
  runAction,
  setOwner,
  type Checklist,
  type CutoverStep,
  type Refusal,
  type StepAction,
  type StepStatus,
} from "./api";
import { m } from "./messages";

/** ICU select keys can't contain "-": roll-back → roll_back. */
const token = (action: StepAction): string => action.replace("-", "_");

const TONE: Record<StepStatus, "neutral" | "info" | "success" | "danger" | "warning"> = {
  pending: "neutral",
  running: "info",
  done: "success",
  rolled_back: "danger",
  skipped: "warning",
};

export function CutoverScreen({ now }: { now?: () => number }) {
  const fm = useFormatMessage();
  const me = usePlatformMe();
  const canRun = (me?.permissions ?? []).includes("platform.cutover.manage");
  const [data, setData] = useState<Checklist | "loading" | "error">("loading");
  const [message, setMessage] = useState("");
  const [refusal, setRefusal] = useState<{ key: string; text: string } | null>(null);
  const [noteFor, setNoteFor] = useState<{ step: CutoverStep; action: StepAction } | null>(null);
  const [, setTick] = useState(0);

  const load = useCallback(() => {
    void getChecklist().then((result) => setData(result.status === 200 ? result.body : "error"));
  }, []);
  useEffect(load, [load]);
  useEffect(() => {
    const timer = setInterval(() => setTick((t) => t + 1), 30_000);
    return () => clearInterval(timer);
  }, []);

  const act = async (step: CutoverStep, action: StepAction, note = "") => {
    setRefusal(null);
    const result = await runAction(step.key, action, note);
    if (result.status === 200) {
      const updated = result.body as CutoverStep;
      setMessage(fm(m.done, { key: updated.key, status: updated.status }));
      load();
      return true;
    }
    const body = result.body as Refusal;
    setRefusal({ key: step.key, text: body.detail ?? fm(m.error) });
    return false;
  };

  if (data === "loading") return <p className="text-sm text-fg-muted">{fm(m.loading)}</p>;
  if (data === "error") {
    return (
      <div role="alert" className="flex items-center gap-3 text-sm">
        {fm(m.error)}
        <Button onClick={load}>{fm(m.retry)}</Button>
      </div>
    );
  }
  const clock = now ?? Date.now;
  return (
    <section className="flex flex-col gap-4">
      <h1 className="page-title">{fm(m.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      <p
        className={`rounded border p-3 text-sm font-semibold ${
          data.gate === "done" ? "border-border-success" : "border-border-warning"
        }`}
        data-gate={data.gate ?? "none"}
      >
        {fm(data.gate === "done" ? m.gateGo : m.gateOpen)}
      </p>
      <p className="text-sm">
        {fm(m.progress, {
          done: data.done,
          total: data.steps.length,
          planned: data.planned_minutes,
          actual: data.actual_minutes,
        })}
      </p>
      {!canRun ? <p className="text-sm text-fg-muted">{fm(m.readOnly)}</p> : null}
      <p className="sr-only" aria-live="polite">
        {message}
      </p>
      {data.steps.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(m.empty)}
        </p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-start">
                <th scope="col" className="py-2 text-start">
                  {fm(m.step)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.owner)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.time)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.status)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.actions)}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.steps.map((step) => (
                <tr
                  key={step.key}
                  className="border-b border-border align-top"
                  data-step={step.key}
                >
                  <td className="py-2 pe-3">
                    <span className="font-semibold">
                      {fm(m.stepHead, { key: step.key, phase: step.phase })}
                    </span>
                    <p>{step.title}</p>
                    <p className="text-xs text-fg-muted">{fm(m.check, { text: step.check })}</p>
                    <p className="text-xs text-fg-muted">
                      {fm(m.rollback, { text: step.rollback })}
                    </p>
                    {step.note ? <p className="text-xs italic">{step.note}</p> : null}
                    {refusal?.key === step.key ? (
                      <p role="alert" className="text-xs text-fg-danger">
                        {refusal.text}
                      </p>
                    ) : null}
                  </td>
                  <td className="py-2 pe-3">
                    <OwnerCell step={step} canRun={canRun} onSaved={load} />
                  </td>
                  <td className="py-2 pe-3 tabular-nums">
                    {fm(m.minutes, {
                      planned: step.planned_minutes,
                      actual:
                        step.status === "running" && step.started_at
                          ? fm(m.running, { minutes: elapsedMinutes(step.started_at, clock()) })
                          : step.actual_minutes === null
                            ? fm(m.actualNone)
                            : fm(m.actualMin, { minutes: step.actual_minutes }),
                    })}
                  </td>
                  <td className="py-2 pe-3">
                    <Badge tone={TONE[step.status]}>
                      {fm(m.statusName, { status: step.status })}
                    </Badge>
                    {step.started_by ? (
                      <p className="mt-1 text-xs text-fg-muted">
                        {fm(m.by, {
                          started: step.started_by,
                          finished: step.finished_by ?? "none",
                        })}
                      </p>
                    ) : null}
                  </td>
                  <td className="py-2">
                    {canRun ? (
                      <div className="flex flex-wrap gap-2">
                        {actionsFor(step).map((action) => (
                          <Button
                            key={action}
                            size="sm"
                            variant={action === "roll-back" ? "danger" : "secondary"}
                            aria-label={fm(m.actionLabel, { action: token(action), key: step.key })}
                            onClick={() =>
                              NOTE_REQUIRED.has(action)
                                ? setNoteFor({ step, action })
                                : void act(step, action)
                            }
                          >
                            {fm(m.action, { action: token(action) })}
                          </Button>
                        ))}
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {noteFor ? (
        <NoteDialog
          target={noteFor}
          onClose={() => setNoteFor(null)}
          onConfirm={async (note) => {
            if (await act(noteFor.step, noteFor.action, note)) setNoteFor(null);
            else setNoteFor(null);
          }}
        />
      ) : null}
    </section>
  );
}

function OwnerCell({
  step,
  canRun,
  onSaved,
}: {
  step: CutoverStep;
  canRun: boolean;
  onSaved: () => void;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(step.owner_name);
  const label = step.owner_name
    ? fm(m.ownerNamed, { name: step.owner_name, role: step.owner_role })
    : fm(m.ownerUnset, { role: step.owner_role });
  if (!editing) {
    return (
      <div className="flex flex-col items-start gap-1">
        <span>{label}</span>
        {canRun ? (
          <Button size="sm" variant="link" onClick={() => setEditing(true)}>
            {fm(m.name)}
          </Button>
        ) : null}
      </div>
    );
  }
  return (
    <form
      className="flex flex-col gap-1"
      onSubmit={(event) => {
        event.preventDefault();
        void setOwner(step.key, value).then(() => {
          setEditing(false);
          onSaved();
        });
      }}
    >
      <label htmlFor={id} className="text-xs">
        {fm(m.nameLabel, { key: step.key })}
      </label>
      <Input id={id} value={value} onChange={(e) => setValue(e.target.value)} maxLength={120} />
      <Button size="sm" type="submit">
        {fm(m.save)}
      </Button>
    </form>
  );
}

function NoteDialog({
  target,
  onClose,
  onConfirm,
}: {
  target: { step: CutoverStep; action: StepAction };
  onClose: () => void;
  onConfirm: (note: string) => Promise<void>;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [note, setNote] = useState("");
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.noteTitle, { action: token(target.action), key: target.step.key })}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button onClick={onClose}>{fm(m.cancel)}</Button>
          <Button
            variant={target.action === "roll-back" ? "danger" : "primary"}
            disabled={!note.trim()}
            onClick={() => void onConfirm(note)}
          >
            {fm(m.confirm)}
          </Button>
        </>
      }
    >
      <label htmlFor={id} className="text-sm font-semibold">
        {fm(m.noteLabel)}
      </label>
      <Input id={id} value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} />
      <p className="mt-2 text-xs text-fg-muted">{fm(m.rollback, { text: target.step.rollback })}</p>
    </Dialog>
  );
}
