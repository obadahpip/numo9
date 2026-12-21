"use client";

/**
 * New Record of Employment (N-09-T09), `/o/:org/payroll/roe/new?worker=<id>` — the entry point of
 * the offboarding checklist task "Record of Employment data prepared" (M-04 task code `roe`) and
 * of the ROE list. The blocks arrive prefilled (`GET …/roe/prefill`: employee profile, position,
 * pay schedule, organisation, previous ROE, payroll history when available), each with where it
 * came from; the person chooses the reason (block 16) and completes what couldn't be prefilled,
 * then creates the draft and continues on the ROE form.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { roem } from "./messages";
import {
  refusalMessage,
  roeApi,
  roeScreenUrl,
  type Prefill,
  type Reference,
  type RoeDetail,
  type RoeInput,
} from "./roeApi";

const SPACE = " ";
const SEP_CODE = " \u2014 ";
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

const SOURCES = {
  worker: roem.sourceWorker,
  position: roem.sourcePosition,
  pay_schedule: roem.sourcePaySchedule,
  organisation: roem.sourceOrganisation,
  user: roem.sourceUser,
  previous_roe: roem.sourcePreviousRoe,
  payroll: roem.sourcePayroll,
} as const;

type Key = keyof RoeInput;

export function RoeNewScreen({ org, worker }: Readonly<{ org: string; worker: string }>) {
  const fm = useFormatMessage();
  const [prefill, setPrefill] = useState<Prefill | null>(null);
  const [reference, setReference] = useState<Reference | null>(null);
  const [values, setValues] = useState<RoeInput>({});
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [created, setCreated] = useState<RoeDetail | null>(null);

  const load = useCallback(async () => {
    if (!worker) return;
    const [answer, ref] = await Promise.all([roeApi.prefill(org, worker), roeApi.reference(org)]);
    if (answer.status !== 200 || ref.status !== 200) {
      setFailed(true);
      return;
    }
    setPrefill(answer.body);
    setReference(ref.body);
    setValues({ recall_code: "U", ...answer.body.values });
  }, [org, worker]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!worker) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(roem.missingWorker)}
      </p>
    );
  }
  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(roem.unavailable)}
      </p>
    );
  }
  if (!prefill || !reference) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(roem.loading)}
      </p>
    );
  }
  const set = (key: Key, value: string) => setValues((now) => ({ ...now, [key]: value }));
  const hint = (key: Key) => {
    const source = prefill.sources[key] as keyof typeof SOURCES | undefined;
    if (!source || !(source in SOURCES)) return null;
    return (
      <span className="text-xs text-fg-muted">
        {fm(roem.prefilledFrom, { source: fm(SOURCES[source]) })}
      </span>
    );
  };
  const text = (key: Key, label: string, type = "text") => (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1 text-sm text-fg">
        {label}
        <input
          type={type}
          className={FIELD}
          value={(values[key] as string | null | undefined) ?? ""}
          onChange={(e) => set(key, e.target.value)}
        />
      </label>
      {hint(key)}
    </div>
  );
  const reason = reference.reasons.find((r) => r.code === values.reason);

  const create = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    const body: RoeInput & { worker: string } = { worker };
    for (const [key, value] of Object.entries(values)) {
      if (value !== "" && value !== null && value !== undefined) {
        (body as Record<string, unknown>)[key] = value;
      }
    }
    const answer = await roeApi.create(org, body);
    setBusy(false);
    if (answer.status === 201) {
      setCreated(answer.body as RoeDetail);
      return;
    }
    setError(refusalMessage(answer.body) || fm(roem.unavailable));
  };

  return (
    <div className="flex max-w-3xl flex-col gap-4 p-6">
      <Link className="text-sm underline" href={roeScreenUrl(org)}>
        {fm(roem.back)}
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {fm(roem.newTitle, { name: prefill.worker.name })}
      </h1>
      {prefill.payroll_history ? null : (
        <p className="text-sm text-fg-muted">{fm(roem.noPayrollHistory)}</p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-sm text-fg">
          {fm(roem.reason)}
          <select
            className={FIELD}
            value={values.reason ?? ""}
            onChange={(e) => set("reason", e.target.value)}
          >
            <option value="">{fm(roem.chooseReason)}</option>
            {reference.reasons.map((r) => (
              <option key={r.code} value={r.code}>
                {r.code + SEP_CODE + r.name}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-col gap-1">
          <label className="flex flex-col gap-1 text-sm text-fg">
            {fm(roem.payPeriodType)}
            <select
              className={FIELD}
              value={values.pay_period_type ?? ""}
              onChange={(e) => set("pay_period_type", e.target.value)}
            >
              <option value="">{fm(roem.chooseType)}</option>
              {reference.pay_period_types.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          {hint("pay_period_type")}
        </div>
        {text("first_day_worked", fm(roem.firstDay), "date")}
        {text("last_day_paid", fm(roem.lastDay), "date")}
        {text("final_pay_period_end", fm(roem.finalPeriod), "date")}
        {text("occupation", fm(roem.occupation))}
        {text("payroll_reference", fm(roem.payrollReference))}
        {text("contact_name", fm(roem.contactName))}
        {text("contact_phone", fm(roem.contactPhone), "tel")}
      </div>
      {reason?.needs_comment ? (
        <label className="flex flex-col gap-1 text-sm text-fg">
          {fm(roem.comments)}
          <textarea
            className={`${FIELD} min-h-20`}
            value={values.comments ?? ""}
            onChange={(e) => set("comments", e.target.value)}
          />
          <span className="text-xs text-fg-muted">{fm(roem.commentRequired)}</span>
        </label>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {created ? (
        <p role="status" className="text-sm text-fg">
          {fm(roem.created)}
          {SPACE}
          <Link className="font-bold underline" href={roeScreenUrl(org, created.id)}>
            {fm(roem.openRoe)}
          </Link>
        </p>
      ) : (
        <div>
          <Button onClick={() => void create()} disabled={busy || !values.reason}>
            {busy ? fm(roem.creating) : fm(roem.create)}
          </Button>
        </div>
      )}
    </div>
  );
}
