"use client";

/**
 * Leave request modal (M-03-T12, wireframe m03-321): employee, type (the organisation's active
 * leave policies), first and last day, part day (full days, afternoon of the first day, morning
 * of the last day, or hours of a single day), then — live as the fields change, from
 * `GET …/leave/requests/preview` — the working days with their arithmetic (calendar days −
 * weekend days − the province's statutory holidays, named; year-end split noted), the balance
 * preview (available now, this request, after) and the verdict:
 *
 * - **Review** (amber; the wireframe's "Check" — the glossary keeps "check" for cheques): over
 *   the balance, but the policy allows a negative balance down to its limit — the request can
 *   still be submitted;
 * - **Fix before continuing** (red): over the balance and the policy allows none (or beyond its
 *   limit) — Submit is disabled and the way out is named.
 *
 * The approver line says who will decide (manager, HR fallback). Submit files the request and
 * sends it for approval (`POST …/leave/requests` with `submit: true`); refusals show under the
 * field they concern.
 *
 * Employee self-service (M-06-T09) reuses the modal with `source` = the `/me/leave` endpoints
 * (the person's own leave types, preview and request) and `worker` = the person: no employee
 * picker, nothing of anyone else.
 */
import { Button, Dialog } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { workersApi, type WorkerRow } from "@/people/api";

import type { ApiResult } from "@/auth/client";

import {
  errorText,
  leaveApi,
  type LeaveErrors,
  type LeaveRequest,
  type Policy,
  type Preview,
  type PreviewQuery,
  type RequestInput,
} from "./api";
import { TYPE_ICON } from "./calendarModel";
import { shortDate } from "./dates";
import { lm, lrm } from "./messages";

type PartDay = "full" | "afternoon" | "morning" | "hours";
const DEBOUNCE_MS = 250;

export interface RequestModalProps {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The employee the request is for (the profile's Leave tab); otherwise chosen in the modal. */
  worker?: { id: string; name: string };
  /** First day suggested (the calendar's focused day). */
  initialDate?: string;
  onFiled?: (request: LeaveRequest) => void;
  /** Where policies, the preview and the request go (default: the organisation's leave API). */
  source?: RequestSource;
}

/** The endpoints the modal uses — the organisation's (`leaveApi`) or self-service's (M-06). */
export interface RequestSource {
  policies: () => Promise<Policy[]>;
  preview: (query: PreviewQuery) => Promise<ApiResult<Preview | LeaveErrors>>;
  create: (body: RequestInput) => Promise<ApiResult<LeaveRequest | LeaveErrors>>;
}

function orgSource(org: string): RequestSource {
  return {
    policies: () => leaveApi.policies(org).then((r) => (r.status === 200 ? r.body.results : [])),
    preview: (query) => leaveApi.preview(org, query),
    create: (body) => leaveApi.create(org, body),
  };
}

function num(value: string | null | undefined): number {
  return value === null || value === undefined || value === "" ? 0 : Number(value);
}

export function RequestModal({
  org,
  open,
  onOpenChange,
  worker,
  initialDate = "",
  onFiled,
  source,
}: Readonly<RequestModalProps>) {
  const api = useMemo(() => source ?? orgSource(org), [source, org]);
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = {
    worker: useId(),
    policy: useId(),
    first: useId(),
    last: useId(),
    hours: useId(),
    note: useId(),
    errors: useId(),
  };
  const [people, setPeople] = useState<WorkerRow[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [form, setForm] = useState({
    worker: worker?.id ?? "",
    policy: "",
    first: initialDate,
    last: initialDate,
    part: "full" as PartDay,
    hours: "",
    note: "",
  });
  const [seen, setSeen] = useState<Preview | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [checking, setChecking] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm((f) => ({
      ...f,
      worker: worker?.id ?? f.worker,
      first: f.first || initialDate,
      last: f.last || initialDate,
    }));
    void api.policies().then((rows) => setPolicies(rows.filter((p) => p.active && !p.archived)));
    if (!worker)
      void workersApi
        .list(org, { statuses: ["active", "on_leave"], type: "employee", limit: 1000 })
        .then((r) => r.status === 200 && setPeople(r.body.results));
  }, [open, org, worker, initialDate, api]);

  const policy = policies.find((p) => p.id === form.policy);
  const ready = Boolean(form.worker && form.policy && form.first && form.last);
  const singleDay = form.first !== "" && form.first === form.last;

  useEffect(() => {
    if (!open || !ready) {
      setSeen(null);
      setPreviewError("");
      return;
    }
    let cancelled = false;
    setChecking(true);
    const timer = setTimeout(() => {
      void api
        .preview({
          worker: form.worker,
          policy: form.policy,
          start_date: form.first,
          end_date: form.last < form.first ? form.first : form.last,
          starts_afternoon: form.part === "afternoon",
          ends_morning: form.part === "morning",
          hours: form.part === "hours" && form.hours ? form.hours : undefined,
        })
        .then((r) => {
          if (cancelled) return;
          setChecking(false);
          if (r.status === 200) {
            setSeen(r.body as Preview);
            setPreviewError("");
          } else {
            setSeen(null);
            setPreviewError(errorText(r.body) || String(r.status));
          }
        });
    }, DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [open, ready, api, form.worker, form.policy, form.first, form.last, form.part, form.hours]);

  const set = (key: keyof typeof form) => (value: string) => {
    setForm((f) => {
      const next = { ...f, [key]: value };
      if (key === "first" && (!f.last || f.last < value)) next.last = value;
      if (key === "part" && value === "hours" && f.first) next.last = f.first;
      if ((key === "first" || key === "last") && next.first !== next.last && f.part === "hours")
        next.part = "full";
      return next;
    });
    setErrors((e) => ({ ...e, [key]: "" }));
  };

  const close = () => {
    onOpenChange(false);
    setErrors({});
  };

  const submit = async () => {
    if (!ready || sending) return;
    setSending(true);
    const result = await api.create({
      worker: form.worker,
      policy: form.policy,
      start_date: form.first,
      end_date: form.last,
      starts_afternoon: form.part === "afternoon",
      ends_morning: form.part === "morning",
      hours: form.part === "hours" ? form.hours || null : null,
      note: form.note,
      submit: true,
    });
    setSending(false);
    if (result.status === 201) {
      const filed = result.body as LeaveRequest;
      onFiled?.(filed);
      setForm((f) => ({ ...f, policy: "", note: "", part: "full", hours: "" }));
      close();
      return;
    }
    const body = result.body;
    const fields = ["worker", "policy", "start_date", "end_date", "hours", "note"] as const;
    const found: Record<string, string> = {};
    for (const field of fields) {
      const text = errorText(body, field);
      if (text) found[field] = text;
    }
    if (!Object.keys(found).length) found.form = errorText(body) || String(result.status);
    setErrors(found);
  };

  const holidayList = useMemo(
    () =>
      seen?.holidays
        .map((h) =>
          fm(lrm.holidayItem, {
            name: (locale.startsWith("fr") && h.name_fr) || h.name,
            date: shortDate(h.date, locale),
            observed: h.observed ? "yes" : "no",
          }),
        )
        .join(", ") ?? "",
    [seen, fm, locale],
  );

  const over = seen && seen.after !== null && num(seen.after) < 0 ? -num(seen.after) : 0;
  const blocked = seen?.verdict === "fix" || (seen !== null && num(seen.requested) <= 0);
  const amount = (value: string) =>
    fm(lrm.amount, {
      sign: num(value) < 0 ? "minus" : "plus",
      days: String(Math.abs(num(value))),
      count: Math.abs(num(value)),
    });

  const partOptions: { key: PartDay; label: string; disabled?: boolean }[] = [
    { key: "full", label: fm(lrm.full) },
    { key: "afternoon", label: fm(lrm.afternoon) },
    { key: "morning", label: fm(lrm.morning), disabled: singleDay && form.part === "afternoon" },
    { key: "hours", label: fm(lrm.hoursOption) },
  ];

  const field = "min-h-11 rounded-md border border-border-strong bg-surface px-3 font-normal";
  const error = (key: string) =>
    errors[key] ? (
      <span className="text-sm font-normal text-fg-danger" data-error={key}>
        {errors[key]}
      </span>
    ) : null;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? onOpenChange(true) : close())}
      title={fm(lrm.title)}
      closeLabel={fm(lrm.close)}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            {fm(lrm.cancel)}
          </Button>
          <Button
            variant="primary"
            onClick={() => void submit()}
            disabled={!ready || blocked || checking || sending || Boolean(previewError)}
            data-submit=""
          >
            {fm(sending ? lrm.submitting : lrm.submit)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4" data-request-modal="">
        {worker ? null : (
          <label htmlFor={ids.worker} className="grid gap-1 text-sm font-medium">
            {fm(lrm.employee)}
            <select
              id={ids.worker}
              value={form.worker}
              onChange={(event) => set("worker")(event.target.value)}
              className={field}
            >
              <option value="">{fm(lrm.chooseEmployee)}</option>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.display_name}
                </option>
              ))}
            </select>
            {error("worker")}
          </label>
        )}
        <label htmlFor={ids.policy} className="grid gap-1 text-sm font-medium">
          {fm(lrm.type)}
          <select
            id={ids.policy}
            value={form.policy}
            onChange={(event) => set("policy")(event.target.value)}
            className={`${field} max-w-md`}
          >
            <option value="">{fm(lrm.chooseType)}</option>
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {fm(lrm.policyOption, { icon: TYPE_ICON[p.leave_type], name: p.name })}
              </option>
            ))}
          </select>
          {error("policy")}
        </label>
        <div className="flex flex-wrap gap-4">
          <label htmlFor={ids.first} className="grid gap-1 text-sm font-medium">
            {fm(lrm.first)}
            <input
              id={ids.first}
              type="date"
              value={form.first}
              onChange={(event) => set("first")(event.target.value)}
              className={field}
            />
            {error("start_date")}
          </label>
          <label htmlFor={ids.last} className="grid gap-1 text-sm font-medium">
            {fm(lrm.last)}
            <input
              id={ids.last}
              type="date"
              value={form.last}
              min={form.first || undefined}
              onChange={(event) => set("last")(event.target.value)}
              className={field}
            />
            {error("end_date")}
          </label>
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium">{fm(lrm.partDay)}</legend>
          <div className="flex flex-wrap gap-2">
            {partOptions.map((option) => (
              <button
                key={option.key}
                type="button"
                aria-pressed={form.part === option.key}
                disabled={option.disabled}
                onClick={() => set("part")(option.key)}
                className={`min-h-11 rounded-md border border-border-strong px-4 text-sm ${
                  form.part === option.key
                    ? "bg-surface-inverse font-semibold text-fg-inverse"
                    : "bg-surface"
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
          {form.part === "hours" ? (
            <label htmlFor={ids.hours} className="grid max-w-40 gap-1 text-sm font-medium">
              {fm(lrm.hours)}
              <input
                id={ids.hours}
                type="number"
                inputMode="decimal"
                min="0.25"
                max="24"
                step="0.25"
                value={form.hours}
                onChange={(event) => set("hours")(event.target.value)}
                className={field}
              />
              {error("hours")}
            </label>
          ) : null}
        </fieldset>

        <div aria-live="polite" className="flex flex-col gap-3" data-preview="">
          {checking && !seen ? <p className="text-sm text-fg-muted">{fm(lrm.checking)}</p> : null}
          {previewError ? (
            <p
              role="alert"
              className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
            >
              {fm(lrm.previewFailed, { reason: previewError })}
            </p>
          ) : null}
          {seen ? (
            <>
              <section
                className="rounded-md border border-border bg-surface-subtle p-3"
                data-arithmetic=""
              >
                <h3 className="font-semibold">{fm(lrm.counted, { days: seen.requested })}</h3>
                <p className="text-sm text-fg-muted">
                  {fm(lrm.arithmetic, {
                    calendar: seen.calendar_days,
                    weekend: seen.weekend_days,
                    holidays: seen.holidays.length,
                    list: holidayList || "none",
                    days: seen.requested,
                    perDay: seen.policy.hours_per_day,
                    hours: seen.requested_hours,
                  })}
                </p>
                {seen.start_date.slice(0, 4) !== seen.end_date.slice(0, 4) ? (
                  <p className="text-sm text-fg-muted">{fm(lrm.yearSplit)}</p>
                ) : null}
              </section>
              {num(seen.requested) <= 0 ? (
                <p
                  role="alert"
                  className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
                >
                  {fm(lrm.noDays)}
                </p>
              ) : null}
              {seen.available === null ? (
                <p className="text-sm text-fg-muted">
                  {fm(lrm.noBalance, { type: fm(lm.type, { type: seen.policy.leave_type }) })}
                </p>
              ) : (
                <section aria-labelledby={`${ids.errors}-preview`} className="flex flex-col gap-2">
                  <h3 id={`${ids.errors}-preview`} className="font-semibold">
                    {fm(lrm.preview, { policy: policy?.name ?? seen.policy.name })}
                  </h3>
                  <dl className="grid grid-cols-3 gap-3">
                    {(
                      [
                        ["available", lrm.available, amount(seen.available)],
                        ["request", lrm.thisRequest, amount(`-${seen.requested}`)],
                        ["after", lrm.after, amount(seen.after ?? "0")],
                      ] as const
                    ).map(([key, label, value]) => (
                      <div
                        key={key}
                        data-card={key}
                        className={`rounded-md border p-3 ${
                          key === "after" && over > 0
                            ? "border-border-danger bg-surface-danger-subtle text-fg-danger"
                            : "border-border"
                        }`}
                      >
                        <dt className="text-xs">{fm(label)}</dt>
                        <dd className="text-xl font-semibold">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </section>
              )}
              {seen.verdict === "check" ? (
                <div
                  role="status"
                  data-verdict="check"
                  className="rounded-md border border-border-strong bg-surface-warning-subtle p-3 text-sm text-fg-warning"
                >
                  <p className="font-semibold">
                    <span aria-hidden="true">{GLYPH.warning}</span>
                    {fm(lrm.check, { over: String(over), count: over })}
                  </p>
                  <p>
                    {fm(lrm.checkDetail, {
                      limit: seen.policy.negative_limit_days ?? "none",
                    })}
                  </p>
                </div>
              ) : null}
              {seen.verdict === "fix" ? (
                <div
                  role="alert"
                  data-verdict="fix"
                  className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-sm text-fg-danger"
                >
                  <p className="font-semibold">
                    <span aria-hidden="true">{GLYPH.fix}</span>
                    {fm(lrm.fix, { over: String(over), count: over })}
                  </p>
                  <p>
                    {seen.code === "leave.request.negative_limit"
                      ? fm(lrm.fixLimit, { limit: seen.policy.negative_limit_days ?? "0" })
                      : fm(lrm.fixBalance)}
                  </p>
                </div>
              ) : null}
            </>
          ) : null}
        </div>

        <label htmlFor={ids.note} className="grid gap-1 text-sm font-medium">
          {fm(lrm.note)}
          <input
            id={ids.note}
            value={form.note}
            maxLength={500}
            onChange={(event) => set("note")(event.target.value)}
            className={field}
          />
          {error("note")}
        </label>
        {seen ? (
          <p className="text-sm text-fg-muted" data-approver="">
            {fm(lrm.goesTo, { kind: seen.approver.kind, name: seen.approver.name ?? "" })}
          </p>
        ) : null}
        {errors.form ? (
          <p role="alert" className="text-sm text-fg-danger">
            {fm(lrm.failed, { reason: errors.form })}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}

/** Decorative glyphs (aria-hidden: the messages say it in words). */
const GLYPH = { warning: "⚠ ", fix: "✕ " } as const;
