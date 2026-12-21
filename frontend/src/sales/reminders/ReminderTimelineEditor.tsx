"use client";

/**
 * The reminder schedule's timeline editor (D-07-T10): the default schedule's steps before and
 * after the due date on a line — drag a step (or select it and press ←/→) to change its day —
 * and as a list where each step's message, channel, minimum owing and escalation are set; "Add
 * a step" in two fields; the preview renders a step's message with a real open invoice (sample
 * figures when there is none), in English or French. Saved in one PATCH; the server keeps a
 * step's id — and its log — when it is moved away and back (D-07-T09).
 */
import { Badge, Button, Input, Skeleton, Switch } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  refusalText,
  remindersApi,
  templateFor,
  type ReminderPreview,
  type ReminderSchedule,
  type ReminderStep,
  type ScheduleOptions,
} from "./api";
import { channelLabel, escalationLabel, stepWhen, templateLabel } from "./labels";
import { rem } from "./messages";

type Draft = Omit<ReminderSchedule, "id" | "time_zone" | "is_default">;

const select = "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";
const field = "flex flex-col gap-1 text-sm font-medium text-fg";

const key = (step: ReminderStep) => `${step.offset_days}:${step.channel}`;
const sorted = (steps: ReminderStep[]) =>
  [...steps].sort((a, b) => a.offset_days - b.offset_days || a.channel.localeCompare(b.channel));

function draftOf(schedule: ReminderSchedule): Draft {
  return {
    name: schedule.name,
    is_active: schedule.is_active,
    window_start: schedule.window_start,
    window_end: schedule.window_end,
    business_days_only: schedule.business_days_only,
    daily_cap_per_contact: schedule.daily_cap_per_contact,
    steps: sorted(schedule.steps),
  };
}

export function ReminderTimelineEditor({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [schedule, setSchedule] = useState<ReminderSchedule | null>(null);
  const [options, setOptions] = useState<ScheduleOptions | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [failed, setFailed] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [previewing, setPreviewing] = useState<number | null>(null);

  const load = useCallback(() => {
    setFailed(false);
    void remindersApi
      .schedules(org)
      .then((r) => {
        const first = r.status === 200 ? r.body.results[0] : undefined;
        if (!first) return setFailed(true);
        setSchedule(first);
        setOptions(r.body.options);
        setDraft(draftOf(first));
        setDirty(false);
      })
      .catch(() => setFailed(true));
  }, [org]);
  useEffect(load, [load]);

  const change = (next: Partial<Draft>) => {
    setDraft((d) => (d ? { ...d, ...next } : d));
    setDirty(true);
    setNotice("");
  };
  const setStep = (index: number, next: Partial<ReminderStep>) => {
    if (!draft) return;
    const steps = draft.steps.map((s, i) => (i === index ? { ...s, ...next } : s));
    change({ steps });
  };
  const moveStep = (index: number, offset: number) => {
    if (!draft || !options) return;
    const day = Math.max(options.offset_min, Math.min(options.offset_max, offset));
    const step = draft.steps[index];
    if (!step || step.offset_days === day) return;
    const taken = draft.steps.some(
      (s, i) => i !== index && s.offset_days === day && s.channel === step.channel,
    );
    if (taken) return;
    const template =
      step.template === templateFor(step.offset_days) ? templateFor(day) : step.template;
    setStep(index, { offset_days: day, template });
  };
  const removeStep = (index: number) => {
    if (!draft) return;
    change({ steps: draft.steps.filter((_, i) => i !== index) });
    setPreviewing(null);
  };
  const addStep = (step: ReminderStep): string => {
    if (!draft || !options) return "";
    if (step.offset_days < options.offset_min || step.offset_days > options.offset_max)
      return fm(rem.outOfRange, { min: -options.offset_min, max: options.offset_max });
    if (draft.steps.some((s) => key(s) === key(step))) return fm(rem.duplicate);
    const steps = sorted([...draft.steps, step]);
    change({ steps });
    setPreviewing(steps.findIndex((s) => key(s) === key(step)));
    return "";
  };

  const save = async () => {
    if (!schedule || !draft || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const r = await remindersApi.update(org, schedule.id, draft);
      if (r.status === 200) {
        setSchedule(r.body);
        setDraft(draftOf(r.body));
        setDirty(false);
        setNotice(fm(rem.saved));
      } else setError(refusalText(r.body, fm(rem.saveFailed)));
    } catch {
      setError(fm(rem.saveFailed));
    } finally {
      setBusy(false);
    }
  };

  if (failed)
    return (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className="text-sm text-fg-danger">
          {fm(rem.loadFailed)}
        </p>
        <Button variant="secondary" onClick={load}>
          {fm(rem.retry)}
        </Button>
      </div>
    );
  if (!schedule || !draft || !options) return <Skeleton className="h-96" />;
  const shown = previewing !== null ? draft.steps[previewing] : undefined;

  return (
    <div className="flex flex-col gap-6" data-reminder-editor="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex max-w-prose flex-col gap-1">
          <h1 className="text-xl font-semibold text-fg">{fm(rem.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(rem.intro)}</p>
        </div>
        <div className="flex items-center gap-2">
          {dirty ? <Badge tone="warning">{fm(rem.unsaved)}</Badge> : null}
          <Link
            href={`/o/${org}/sales/statement-runs`}
            className="text-sm text-fg-link underline underline-offset-2"
          >
            {fm(rem.statementsLink)}
          </Link>
          <Button onClick={() => void save()} disabled={busy || !dirty}>
            {busy ? fm(rem.saving) : fm(rem.save)}
          </Button>
        </div>
      </header>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>

      <section
        aria-labelledby={`${ids}-settings`}
        className="flex flex-col gap-3 rounded-md border border-border p-4"
      >
        <h2 id={`${ids}-settings`} className="text-base font-semibold text-fg">
          {fm(rem.settings)}
        </h2>
        <Switch
          label={fm(rem.active)}
          description={fm(rem.activeHint)}
          checked={draft.is_active}
          onCheckedChange={(on: boolean) => change({ is_active: on })}
        />
        <div className="flex flex-wrap items-end gap-3">
          <label className={field}>
            {fm(rem.name)}
            <Input value={draft.name} onChange={(e) => change({ name: e.target.value })} />
          </label>
          <label className={field}>
            {fm(rem.windowStart)}
            <Input
              type="time"
              value={draft.window_start}
              onChange={(e) => change({ window_start: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(rem.windowEnd)}
            <Input
              type="time"
              value={draft.window_end}
              onChange={(e) => change({ window_end: e.target.value })}
            />
          </label>
          <label className={field}>
            {fm(rem.dailyCap)}
            <Input
              type="number"
              min={1}
              max={20}
              value={String(draft.daily_cap_per_contact)}
              onChange={(e) => change({ daily_cap_per_contact: Number(e.target.value) || 1 })}
            />
          </label>
        </div>
        <p className="text-xs text-fg-muted">{fm(rem.windowHint, { zone: schedule.time_zone })}</p>
        <label className="flex items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={draft.business_days_only}
            onChange={(e) => change({ business_days_only: e.target.checked })}
          />
          {fm(rem.businessDays)}
        </label>
      </section>

      <Timeline
        steps={draft.steps}
        options={options}
        onMove={moveStep}
        onSelect={setPreviewing}
        selected={previewing}
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex flex-col gap-4">
          <StepList
            steps={draft.steps}
            options={options}
            onChange={setStep}
            onRemove={removeStep}
            onPreview={setPreviewing}
          />
          <AddStep onAdd={addStep} />
        </div>
        <StepPreview org={org} step={shown} />
      </div>
    </div>
  );
}

/** The line from the earliest to the latest day, with a marker per step (drag or ←/→). */
function Timeline({
  steps,
  options,
  onMove,
  onSelect,
  selected,
}: Readonly<{
  steps: ReminderStep[];
  options: ScheduleOptions;
  onMove: (index: number, offset: number) => void;
  onSelect: (index: number) => void;
  selected: number | null;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  const line = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  const offsets = steps.map((s) => s.offset_days);
  const low = Math.min(-14, ...offsets) - 2;
  const high = Math.max(30, ...offsets) + 2;
  const at = (offset: number) => ((offset - low) / (high - low)) * 100;
  const dayAt = (clientX: number) => {
    const box = line.current?.getBoundingClientRect();
    if (!box || box.width === 0) return null;
    return Math.round(low + ((clientX - box.left) / box.width) * (high - low));
  };
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-2 rounded-md border border-border p-4"
      data-reminder-timeline=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(rem.timeline)}
      </h2>
      <p className="text-xs text-fg-muted">{fm(rem.timelineHint)}</p>
      <div
        ref={line}
        className="relative mx-4 my-8 h-1 rounded bg-border"
        onPointerMove={(e) => {
          if (dragging === null) return;
          const day = dayAt(e.clientX);
          if (day !== null) onMove(dragging, day);
        }}
        onPointerUp={() => setDragging(null)}
        onPointerLeave={() => setDragging(null)}
      >
        <span
          className="absolute -top-3 h-7 w-0.5 bg-fg"
          style={{ left: `${at(0)}%` }}
          aria-hidden
        />
        <span
          className="absolute top-5 -translate-x-1/2 text-xs font-semibold whitespace-nowrap text-fg"
          style={{ left: `${at(0)}%` }}
        >
          {fm(rem.dueDate)}
        </span>
        {steps.map((step, index) => {
          const when = stepWhen(fm, step.offset_days);
          return (
            <button
              key={`${step.id ?? "new"}-${key(step)}`}
              type="button"
              role="slider"
              aria-label={fm(rem.stepMarker, { when })}
              aria-valuemin={options.offset_min}
              aria-valuemax={options.offset_max}
              aria-valuenow={step.offset_days}
              aria-valuetext={when}
              data-step-marker={step.offset_days}
              className={`absolute -top-2.5 size-6 -translate-x-1/2 cursor-grab touch-none rounded-full border-2 border-surface shadow-elevation-1 ${
                selected === index ? "bg-surface-inverse" : "bg-surface-accent"
              } ${step.is_active ? "" : "opacity-40"}`}
              style={{ left: `${at(step.offset_days)}%` }}
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture?.(e.pointerId);
                setDragging(index);
                onSelect(index);
              }}
              onPointerUp={() => setDragging(null)}
              onClick={() => onSelect(index)}
              onKeyDown={(e) => {
                const by = e.shiftKey ? 7 : 1;
                if (e.key === "ArrowLeft" || e.key === "ArrowDown") {
                  e.preventDefault();
                  onMove(index, step.offset_days - by);
                } else if (e.key === "ArrowRight" || e.key === "ArrowUp") {
                  e.preventDefault();
                  onMove(index, step.offset_days + by);
                }
              }}
            >
              <span className="absolute -top-6 left-1/2 -translate-x-1/2 text-xs whitespace-nowrap text-fg">
                {fm(rem.offsetSigned, { offset: step.offset_days })}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function StepList({
  steps,
  options,
  onChange,
  onRemove,
  onPreview,
}: Readonly<{
  steps: ReminderStep[];
  options: ScheduleOptions;
  onChange: (index: number, next: Partial<ReminderStep>) => void;
  onRemove: (index: number) => void;
  onPreview: (index: number) => void;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  return (
    <section aria-labelledby={`${ids}-title`} className="flex flex-col gap-2">
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(rem.steps)}
      </h2>
      {steps.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(rem.noSteps)}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {steps.map((step, index) => {
            const when = stepWhen(fm, step.offset_days);
            const of = (label: string) => fm(rem.fieldOf, { field: label, when });
            return (
              <li
                key={`${step.id ?? "new"}-${key(step)}`}
                className="flex flex-col gap-2 rounded-md border border-border p-3"
                data-step={step.offset_days}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-fg" data-step-when="">
                    {when}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      aria-label={fm(rem.previewStep, { when })}
                      onClick={() => onPreview(index)}
                    >
                      {fm(rem.preview)}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={fm(rem.removeStep, { when })}
                      onClick={() => onRemove(index)}
                    >
                      {fm(rem.remove)}
                    </Button>
                  </div>
                </div>
                <div className="flex flex-wrap items-end gap-3">
                  <label className={field}>
                    {fm(rem.template)}
                    <select
                      aria-label={of(fm(rem.template))}
                      className={select}
                      value={step.template}
                      onChange={(e) =>
                        onChange(index, { template: e.target.value as ReminderStep["template"] })
                      }
                    >
                      {options.templates.map((t) => (
                        <option key={t} value={t}>
                          {templateLabel(fm, t)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={field}>
                    {fm(rem.channel)}
                    <select
                      aria-label={of(fm(rem.channel))}
                      className={select}
                      value={step.channel}
                      onChange={(e) =>
                        onChange(index, { channel: e.target.value as ReminderStep["channel"] })
                      }
                    >
                      {options.channels.map((c) => (
                        <option key={c} value={c}>
                          {channelLabel(fm, c)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={field}>
                    {fm(rem.minAmount)}
                    <Input
                      aria-label={of(fm(rem.minAmount))}
                      inputMode="decimal"
                      className="w-28"
                      value={step.min_amount}
                      onChange={(e) => onChange(index, { min_amount: e.target.value })}
                    />
                  </label>
                  <label className="flex items-center gap-2 text-sm text-fg">
                    <input
                      type="checkbox"
                      aria-label={of(fm(rem.stepActive))}
                      checked={step.is_active}
                      onChange={(e) => onChange(index, { is_active: e.target.checked })}
                    />
                    {fm(rem.stepActive)}
                  </label>
                </div>
                <fieldset className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-fg">
                  <legend className="sr-only">{of(fm(rem.escalation))}</legend>
                  <span className="text-fg-muted" aria-hidden>
                    {fm(rem.escalation)}
                  </span>
                  {options.escalations.map((action) => (
                    <label key={action} className="flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={step.escalation.includes(action)}
                        onChange={(e) =>
                          onChange(index, {
                            escalation: e.target.checked
                              ? [...step.escalation, action]
                              : step.escalation.filter((a) => a !== action),
                          })
                        }
                      />
                      {escalationLabel(fm, action)}
                    </label>
                  ))}
                </fieldset>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** "Add a step": how many days, before / on / after the due date. */
function AddStep({ onAdd }: Readonly<{ onAdd: (step: ReminderStep) => string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [days, setDays] = useState("7");
  const [when, setWhen] = useState<"before" | "on" | "after">("before");
  const [error, setError] = useState("");
  const add = () => {
    const count = Math.abs(Math.trunc(Number(days) || 0));
    const offset = when === "on" ? 0 : when === "before" ? -count : count;
    const failed = onAdd({
      offset_days: offset,
      template: templateFor(offset),
      channel: "email",
      min_amount: "1.00",
      escalation: [],
      is_active: true,
    });
    setError(failed);
  };
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-2 rounded-md border border-dashed border-border p-3"
    >
      <h3 id={`${ids}-title`} className="text-sm font-semibold text-fg">
        {fm(rem.addTitle)}
      </h3>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {fm(rem.addDays)}
          <Input
            type="number"
            min={0}
            className="w-24"
            value={days}
            disabled={when === "on"}
            onChange={(e) => setDays(e.target.value)}
          />
        </label>
        <label className={field}>
          {fm(rem.addWhen)}
          <select
            className={select}
            value={when}
            onChange={(e) => setWhen(e.target.value as "before" | "on" | "after")}
          >
            <option value="before">{fm(rem.before)}</option>
            <option value="on">{fm(rem.onDue)}</option>
            <option value="after">{fm(rem.after)}</option>
          </select>
        </label>
        <Button variant="secondary" onClick={add}>
          {fm(rem.add)}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}

/** The step's message with a real open invoice (sample figures when there is none). */
function StepPreview({ org, step }: Readonly<{ org: string; step: ReminderStep | undefined }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [language, setLanguage] = useState("");
  const [preview, setPreview] = useState<ReminderPreview | null>(null);
  const [failed, setFailed] = useState(false);
  const query = useMemo(
    () => (step ? { template: step.template, offset_days: step.offset_days, language } : null),
    [step, language],
  );
  useEffect(() => {
    if (!query) return;
    let current = true;
    setFailed(false);
    void remindersApi
      .preview(org, query)
      .then((r) => {
        if (!current) return;
        if (r.status === 200) setPreview(r.body);
        else setFailed(true);
      })
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [org, query]);
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 self-start rounded-md border border-border p-4"
      data-reminder-preview=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {step ? fm(rem.previewTitle, { when: stepWhen(fm, step.offset_days) }) : fm(rem.preview)}
      </h2>
      {!step ? (
        <p className="text-sm text-fg-muted">{fm(rem.previewPick)}</p>
      ) : failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(rem.previewFailed)}
        </p>
      ) : !preview ? (
        <Skeleton className="h-48" />
      ) : (
        <>
          <label className={field}>
            {fm(rem.previewLanguage)}
            <select
              className={select}
              value={language || preview.language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              <option value="en-ca">{fm(rem.english)}</option>
              <option value="fr-ca">{fm(rem.french)}</option>
            </select>
          </label>
          <p className="text-xs text-fg-muted" data-preview-source="">
            {preview.invoice
              ? fm(rem.previewWith, {
                  number: preview.invoice.number,
                  customer: preview.invoice.customer,
                })
              : fm(rem.previewSample)}
          </p>
          <p className="flex flex-wrap gap-1 text-sm text-fg">
            <span className="font-semibold">{fm(rem.subject)}</span>
            <span data-preview-subject="">{preview.subject}</span>
          </p>
          <pre
            className="max-h-96 overflow-auto rounded-md bg-surface-muted p-3 font-sans text-sm whitespace-pre-wrap text-fg"
            data-preview-text=""
          >
            {preview.text}
          </pre>
        </>
      )}
    </section>
  );
}
