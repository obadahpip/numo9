"use client";

/**
 * Report a problem (T-05H-T06): a dialog over the current page — the page and its unsaved work
 * stay untouched underneath. The reporter picks the impact in plain words, writes a summary and,
 * optionally, what happened and a screenshot; the page address, organisation, app version and
 * the last failed request's support reference are added automatically (shown under "Details we
 * add for you"). The text typed is kept as a draft in the tab (sessionStorage) until it is sent,
 * so closing the dialog by mistake loses nothing. Offline, the request is queued on the device
 * (localStorage, without the screenshot) and sent when the connection returns.
 */
import { Button, Dialog, INPUT_BASE, RadioGroup } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { lastErrorId } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import { createRequest, type Impact, type NewRequest, type SupportContext } from "./api";
import { m } from "./messages";

export const DRAFT_KEY = "numo9.support.draft";
export const QUEUE_KEY = "numo9.support.queue";
const ORG_ROUTE = /^\/o\/([0-9a-f-]{36})(?:\/|$)/i;

interface Draft {
  impact: Impact | "";
  title: string;
  description: string;
}

const EMPTY: Draft = { impact: "", title: "", description: "" };

function readDraft(): Draft {
  if (typeof window === "undefined") return EMPTY;
  try {
    return { ...EMPTY, ...(JSON.parse(sessionStorage.getItem(DRAFT_KEY) ?? "{}") as Draft) };
  } catch {
    return EMPTY;
  }
}

/** The automatic context of a report made now (no query string: it may hold personal data). */
export function captureContext(locale: string): SupportContext {
  const route = typeof window === "undefined" ? "" : window.location.pathname;
  return {
    org: ORG_ROUTE.exec(route)?.[1] ?? null,
    route,
    app_version: process.env.NEXT_PUBLIC_NUMO9_VERSION ?? "",
    last_error_id: lastErrorId() ?? "",
    user_agent: typeof navigator === "undefined" ? "" : navigator.userAgent,
    locale,
    viewport: typeof window === "undefined" ? "" : `${window.innerWidth}x${window.innerHeight}`,
  };
}

function queued(): NewRequest[] {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY) ?? "[]") as NewRequest[];
  } catch {
    return [];
  }
}

/** Send the requests queued offline; returns the numbers sent. */
export async function flushQueue(): Promise<number[]> {
  const waiting = queued();
  if (waiting.length === 0) return [];
  const sent: number[] = [];
  const left: NewRequest[] = [];
  for (const item of waiting) {
    const result = await createRequest(item);
    if (result.status === 201) sent.push(result.body.number);
    else if (result.status === 0 || result.status >= 500) left.push(item);
  }
  localStorage.setItem(QUEUE_KEY, JSON.stringify(left));
  return sent;
}

/** "Tuesday 10 November, 12:00" in Eastern Time, in the reader's language. */
export function formatDeadline(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    timeZone: "America/Toronto",
    weekday: "long",
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date(iso));
}

type Outcome =
  | { kind: "sent"; number: number; deadline: string | null }
  | { kind: "offline" }
  | { kind: "failed"; reference: string };

export function ReportProblemDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [screenshot, setScreenshot] = useState<File | null>(null);
  const [context, setContext] = useState<SupportContext>({});
  const [errors, setErrors] = useState<{ impact?: string; title?: string }>({});
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  useEffect(() => {
    if (!open) return;
    setDraft(readDraft());
    setContext(captureContext(locale));
    setOutcome((current) => (current?.kind === "sent" ? null : current));
    setErrors({});
  }, [open, locale]);

  const update = (patch: Partial<Draft>) => {
    setDraft((current) => {
      const next = { ...current, ...patch };
      sessionStorage.setItem(DRAFT_KEY, JSON.stringify(next));
      return next;
    });
  };

  const submit = async () => {
    const problems: { impact?: string; title?: string } = {};
    if (!draft.impact) problems.impact = fm(m.impactRequired);
    if (!draft.title.trim()) problems.title = fm(m.titleRequired);
    setErrors(problems);
    if (problems.impact || problems.title) return;
    const request: NewRequest = {
      impact: draft.impact as Impact,
      title: draft.title.trim(),
      description: draft.description.trim(),
      context,
    };
    setBusy(true);
    const result = await createRequest({ ...request, screenshot });
    setBusy(false);
    if (result.status === 201) {
      sessionStorage.removeItem(DRAFT_KEY);
      setDraft(EMPTY);
      setScreenshot(null);
      setOutcome({
        kind: "sent",
        number: result.body.number,
        deadline: result.body.acknowledge_by ?? null,
      });
    } else if (result.status === 0) {
      localStorage.setItem(QUEUE_KEY, JSON.stringify([...queued(), request]));
      sessionStorage.removeItem(DRAFT_KEY);
      setOutcome({ kind: "offline" });
    } else {
      setOutcome({ kind: "failed", reference: result.requestId ?? "—" });
    }
  };

  const rows: [string, string][] = [
    [fm(m.contextPage), context.route || fm(m.none)],
    [fm(m.contextOrg), context.org || fm(m.none)],
    [fm(m.contextVersion), context.app_version || fm(m.none)],
    [fm(m.contextError), context.last_error_id || fm(m.none)],
  ];

  if (outcome?.kind === "sent") {
    return (
      <Dialog
        open={open}
        onOpenChange={onOpenChange}
        title={fm(m.open)}
        closeLabel={fm(m.close)}
        footer={
          <Button variant="primary" onClick={() => onOpenChange(false)}>
            {fm(m.done)}
          </Button>
        }
      >
        <div role="status" className="flex flex-col gap-2 text-sm text-fg">
          <p className="font-semibold">{fm(m.sent, { number: outcome.number })}</p>
          <p>
            {outcome.deadline
              ? fm(m.respondBy, { deadline: formatDeadline(outcome.deadline, locale) })
              : fm(m.respondWithin)}
          </p>
          <Link href="/help/requests" className="underline" onClick={() => onOpenChange(false)}>
            {fm(m.trackIt)}
          </Link>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(m.open)}
      description={fm(m.intro)}
      closeLabel={fm(m.close)}
      size="md"
      footer={
        <>
          <Button onClick={() => onOpenChange(false)}>{fm(m.cancel)}</Button>
          <Button variant="primary" loading={busy} onClick={() => void submit()}>
            {fm(m.send)}
          </Button>
        </>
      }
    >
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        {outcome?.kind === "offline" ? (
          <p role="status" className="rounded bg-surface-warning-subtle p-2 text-sm text-fg">
            {fm(m.offline)}
          </p>
        ) : null}
        {outcome?.kind === "failed" ? (
          <p role="alert" className="rounded bg-surface-danger-subtle p-2 text-sm text-fg">
            {fm(m.failed, { reference: outcome.reference })}
          </p>
        ) : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-semibold text-fg">{fm(m.impactLegend)}</legend>
          <RadioGroup
            aria-label={fm(m.impactLegend)}
            value={draft.impact}
            invalid={Boolean(errors.impact)}
            onValueChange={(value: string) => update({ impact: value as Impact })}
            options={(["cant_work", "wrong", "question"] as const).map((value) => ({
              value,
              label: fm(m[value]),
              description: fm(m[`${value}Hint`]),
            }))}
          />
          {errors.impact ? <p className="text-sm text-fg-danger">{errors.impact}</p> : null}
        </fieldset>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-title`} className="text-sm font-semibold text-fg">
            {fm(m.titleLabel)}
          </label>
          <input
            id={`${id}-title`}
            className={`${INPUT_BASE} ${errors.title ? "border-border-danger" : "border-border"}`}
            value={draft.title}
            maxLength={200}
            aria-invalid={errors.title ? true : undefined}
            aria-describedby={`${id}-title-hint`}
            onChange={(event) => update({ title: event.target.value })}
          />
          <p id={`${id}-title-hint`} className="text-xs text-fg-muted">
            {errors.title ?? fm(m.titleHint)}
          </p>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-description`} className="text-sm font-semibold text-fg">
            {fm(m.descriptionLabel)}
          </label>
          <textarea
            id={`${id}-description`}
            rows={4}
            maxLength={10000}
            className={`${INPUT_BASE} border-border py-2`}
            value={draft.description}
            aria-describedby={`${id}-description-hint`}
            onChange={(event) => update({ description: event.target.value })}
          />
          <p id={`${id}-description-hint`} className="text-xs text-fg-muted">
            {fm(m.descriptionHint)}
          </p>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-shot`} className="text-sm font-semibold text-fg">
            {fm(m.screenshotLabel)}
          </label>
          <input
            id={`${id}-shot`}
            type="file"
            accept="image/png,image/jpeg"
            className="text-sm"
            onChange={(event) => setScreenshot(event.target.files?.[0] ?? null)}
          />
        </div>
        <details className="text-sm">
          <summary className="cursor-pointer font-semibold text-fg">{fm(m.contextSummary)}</summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {rows.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-fg-muted">{label}</dt>
                <dd className="break-all text-fg">{value}</dd>
              </div>
            ))}
          </dl>
        </details>
      </form>
    </Dialog>
  );
}
