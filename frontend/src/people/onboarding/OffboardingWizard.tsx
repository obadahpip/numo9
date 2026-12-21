"use client";

/**
 * Offboarding wizard (M-04-T09, wireframe m04-472), `/o/:org/people/employees/:id/offboarding`:
 *
 * 1. **Last day and reason** — the last day of work and the ROE reason code (block 16, Service
 *    Canada list from the API), a note (required for reasons that need a comment, e.g. K00);
 * 2. **Final pay** — the off-cycle run draft (pay date: the schedule's, editable), where the
 *    regular earnings to the last day are paid, the vacation pay balance it pays out, severance /
 *    pay in lieu of notice, the "Check" for timesheet hours after the last day;
 * 3. **Access and equipment** — tick the checklist tasks done now; when self-service ends (last
 *    day + 90 days, slips stay);
 * 4. **ROE and documents** — start the ROE draft (on by default) or keep the one in progress;
 * 5. **Review** — what completing creates and the completion rule; **Complete offboarding**
 *    (`POST …/people/offboarding`) then links to the final run and the ROE draft — or to the ROE
 *    form (`newRoeScreenUrl`) when the ROE couldn't be prefilled.
 *
 * The stepper announces "Step n of 5: name" politely; refusals show under their fields.
 */
import { Button, formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState, type FormEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";
import { newRoeScreenUrl, roeScreenUrl } from "@/payroll/roe/roeApi";

import {
  onboardingApi,
  type FieldErrors,
  type FinalPayStep,
  type OffboardingInput,
  type OffboardingState,
} from "./api";
import { obm } from "./messages";

export const OFFBOARDING_STEPS = ["last_day", "final_pay", "access", "roe", "review"] as const;
type Step = (typeof OFFBOARDING_STEPS)[number];

const FIELD = "min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm text-fg";
const LINK = "font-medium text-fg underline underline-offset-2";

function Labelled({
  label,
  hint,
  errors,
  children,
  name,
}: {
  label: string;
  hint?: ReactNode;
  errors?: string[];
  name: string;
  children: (props: { id: string; describedBy?: string; invalid?: boolean }) => ReactNode;
}) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = errors?.length ? `${id}-error` : undefined;
  return (
    <div className="grid gap-1" data-field={name}>
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      {children({
        id,
        describedBy: [hintId, errorId].filter(Boolean).join(" ") || undefined,
        invalid: errors?.length ? true : undefined,
      })}
      {hint ? (
        <p id={hintId} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
      {errors?.length ? (
        <p id={errorId} className="text-sm font-medium text-fg-danger">
          {errors.join(" ")}
        </p>
      ) : null}
    </div>
  );
}

function Tick({
  label,
  checked,
  onChange,
  name,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  name: string;
}) {
  return (
    <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
      <input
        type="checkbox"
        name={name}
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="size-4"
      />
      {label}
    </label>
  );
}

function messages(errors: FieldErrors | undefined, key: string): string[] | undefined {
  const found = errors?.[key];
  if (!found) return undefined;
  return found.map((m) =>
    typeof m === "string" ? m : String((m as { message?: string }).message),
  );
}

export interface OffboardingWizardProps {
  org: string;
  workerId: string;
  /** Today in the organisation (the default last day); tests pass a fixed date. */
  today?: string;
}

export function OffboardingWizard({ org, workerId, today }: OffboardingWizardProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [state, setState] = useState<OffboardingState | null>(null);
  const [failed, setFailed] = useState(false);
  const [step, setStep] = useState<Step>("last_day");
  const [form, setForm] = useState<OffboardingInput>({
    worker: workerId,
    last_day: today ?? new Date().toISOString().slice(0, 10),
    reason_code: "",
    note: "",
    pay_date: null,
    severance: "",
    pay_in_lieu: "",
    access_revoked: false,
    equipment_returned: false,
    create_roe: true,
  });
  const [finalPay, setFinalPay] = useState<FinalPayStep | null>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<OffboardingState | null>(null);

  useEffect(() => {
    let cancelled = false;
    void onboardingApi.offboarding(org, workerId).then((answer) => {
      if (cancelled) return;
      if (answer.status !== 200) {
        setFailed(true);
        return;
      }
      setState(answer.body);
      if (answer.body.last_day) {
        const lastDay = answer.body.last_day;
        setForm((current) => ({ ...current, last_day: lastDay }));
      }
      if (answer.body.roe?.reason) {
        const code = answer.body.roe.reason;
        setForm((current) => ({ ...current, reason_code: code }));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [org, workerId]);

  const loadFinalPay = useCallback(async () => {
    const answer = await onboardingApi.finalPay(org, workerId, form.last_day);
    if (answer.status === 200) {
      setFinalPay(answer.body);
      setForm((current) => ({ ...current, pay_date: current.pay_date ?? answer.body.pay_date }));
      return true;
    }
    setErrors(answer.body as unknown as FieldErrors);
    return false;
  }, [org, workerId, form.last_day]);

  const set =
    <K extends keyof OffboardingInput>(key: K) =>
    (value: OffboardingInput[K]) =>
      setForm((current) => ({ ...current, [key]: value }));

  if (failed) return <p role="alert">{fm(obm.failed)}</p>;
  if (!state) return <p role="status">{fm(obm.loading)}</p>;
  const name = state.worker.name;
  if (!state.wizard_available) return <p>{fm(obm.unavailable, { name })}</p>;

  const index = OFFBOARDING_STEPS.indexOf(step);
  const reason = state.reasons.find((r) => r.code === form.reason_code);
  const day = (value: string) => formatDate(value, { locale });
  const contractor = state.worker.type === "contractor";

  const go = (target: Step) => {
    setErrors({});
    setNotice("");
    setStep(target);
  };

  const next = async (event?: FormEvent) => {
    event?.preventDefault();
    if (step === "last_day") {
      if (!form.last_day || !reason) {
        setErrors({ reason_code: [fm(obm.required)] });
        return;
      }
      if (reason.needs_comment && !form.note.trim()) {
        setErrors({ note: [fm(obm.noteRequired, { code: reason.code })] });
        return;
      }
      setFinalPay(null);
      setForm((current) => ({ ...current, pay_date: null }));
      if (await loadFinalPay()) go("final_pay");
      return;
    }
    const following = OFFBOARDING_STEPS[index + 1];
    if (following) go(following);
  };

  const complete = async () => {
    setBusy(true);
    setNotice("");
    const answer = await onboardingApi.offboard(org, {
      ...form,
      severance: form.severance || "0",
      pay_in_lieu: form.pay_in_lieu || "0",
    });
    setBusy(false);
    if (answer.status === 201) {
      setDone(answer.body as OffboardingState);
      return;
    }
    setErrors(answer.status === 400 ? (answer.body as FieldErrors) : {});
    setNotice(fm(obm.refused));
  };

  if (done?.result) {
    const result = done.result;
    return (
      <section className="flex max-w-3xl flex-col gap-4" aria-labelledby="offboarding-done">
        <h1
          id="offboarding-done"
          className="text-2xl font-semibold tracking-tight text-fg"
          tabIndex={-1}
        >
          {fm(obm.done, { name })}
        </h1>
        <ul className="flex flex-col gap-2 text-sm text-fg">
          {result.final_run ? (
            <li>
              <Link className={LINK} href={`/o/${org}/payroll/runs/${result.final_run.id}`}>
                {fm(obm.doneRun, { number: result.final_run.number })}
              </Link>
            </li>
          ) : null}
          {result.roe ? (
            <li>
              <Link className={LINK} href={roeScreenUrl(org, result.roe.id)}>
                {fm(obm.doneRoe)}
              </Link>
            </li>
          ) : null}
          {result.roe_missing.length ? (
            <li className="flex flex-wrap gap-1">
              <span>{fm(obm.roeMissing, { blocks: result.roe_missing.join(", ") })}</span>
              <Link className={LINK} href={newRoeScreenUrl(org, workerId)}>
                {fm(obm.startRoe)}
              </Link>
            </li>
          ) : null}
          {Object.entries(result.skipped).map(([part, why]) => (
            <li key={part} data-skipped={part}>
              {fm(obm.skipped, { part, why })}
            </li>
          ))}
          {done.self_service_ends_on ? (
            <li>
              {fm(obm.selfService, {
                date: day(done.self_service_ends_on),
                days: done.self_service_days,
              })}
            </li>
          ) : null}
        </ul>
        <Link className={LINK} href={`/o/${org}/people/employees/${workerId}?tab=onboarding`}>
          {fm(obm.backToProfile)}
        </Link>
      </section>
    );
  }

  const summary = reason ? (
    <p className="text-sm text-fg-muted" data-offboarding-summary="">
      {fm(obm.summary, { day: day(form.last_day), code: `${reason.code} — ${reason.name}` })}
    </p>
  ) : null;

  return (
    <form
      className="flex max-w-4xl flex-col gap-6"
      onSubmit={(event) => void next(event)}
      noValidate
    >
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(obm.title, { name })}</h1>
      <ol aria-label={fm(obm.steps)} className="grid gap-2 sm:grid-cols-5">
        {OFFBOARDING_STEPS.map((key, position) => (
          <li
            key={key}
            aria-current={key === step ? "step" : undefined}
            className={`rounded-md border px-3 py-2 text-center text-sm ${
              key === step
                ? "border-border-strong bg-accent font-semibold text-fg"
                : "border-border text-fg-muted"
            }`}
          >
            {fm(obm.stepItem, {
              done: position < index ? "yes" : "no",
              position: position + 1,
              name: fm(obm.step, { step: key }),
            })}
          </li>
        ))}
      </ol>
      <p role="status" aria-live="polite" className="sr-only">
        {fm(obm.progress, {
          current: index + 1,
          total: OFFBOARDING_STEPS.length,
          name: fm(obm.step, { step }),
        })}
      </p>

      {step === "last_day" ? (
        <section className="grid gap-4 sm:grid-cols-2" aria-label={fm(obm.step, { step })}>
          <Labelled
            name="last_day"
            label={fm(obm.lastDay)}
            hint={fm(obm.lastDayHint)}
            errors={messages(errors, "last_day")}
          >
            {(props) => (
              <input
                id={props.id}
                type="date"
                required
                value={form.last_day}
                min={state.worker.hire_date}
                aria-describedby={props.describedBy}
                aria-invalid={props.invalid}
                onChange={(event) => set("last_day")(event.target.value)}
                className={FIELD}
              />
            )}
          </Labelled>
          <Labelled
            name="reason_code"
            label={fm(obm.reason)}
            errors={messages(errors, "reason_code")}
          >
            {(props) => (
              <select
                id={props.id}
                required
                value={form.reason_code}
                aria-describedby={props.describedBy}
                aria-invalid={props.invalid}
                onChange={(event) => set("reason_code")(event.target.value)}
                className={FIELD}
              >
                <option value="">{fm(obm.reasonPlaceholder)}</option>
                {state.reasons.map((r) => (
                  <option key={r.code} value={r.code}>
                    {fm(obm.reasonOption, { code: r.code, name: r.name })}
                  </option>
                ))}
              </select>
            )}
          </Labelled>
          <div className="sm:col-span-2">
            <Labelled name="note" label={fm(obm.note)} errors={messages(errors, "note")}>
              {(props) => (
                <input
                  id={props.id}
                  value={form.note}
                  maxLength={200}
                  aria-describedby={props.describedBy}
                  aria-invalid={props.invalid}
                  onChange={(event) => set("note")(event.target.value)}
                  className={FIELD}
                />
              )}
            </Labelled>
          </div>
        </section>
      ) : null}

      {step === "final_pay" ? (
        <section className="flex flex-col gap-4" aria-label={fm(obm.step, { step })}>
          {summary}
          {contractor || finalPay?.employee === false ? (
            <p className="text-sm text-fg">{fm(obm.contractor)}</p>
          ) : (
            <>
              {finalPay?.final_run ? (
                <p className="text-sm text-fg">
                  {fm(obm.existingRun, {
                    number: finalPay.final_run.number,
                    status: finalPay.final_run.status,
                  })}
                </p>
              ) : (
                <p className="text-sm font-medium text-fg">
                  {fm(obm.finalRun, {
                    date: day(form.pay_date ?? finalPay?.pay_date ?? form.last_day),
                  })}
                </p>
              )}
              <ul className="flex flex-col gap-1 text-sm text-fg">
                <li>{fm(obm.regularPay, { run: finalPay?.regular_run?.number ?? "none" })}</li>
                <li data-vacation="">
                  {finalPay?.vacation
                    ? fm(obm.vacation, {
                        amount: formatMoney(finalPay.vacation.amount, { locale }),
                        days: finalPay.vacation.days,
                        policy: finalPay.vacation.policy,
                      })
                    : fm(obm.noVacation)}
                </li>
                <li className="text-fg-muted">{fm(obm.deductions)}</li>
              </ul>
              <div className="grid gap-4 sm:grid-cols-3">
                <Labelled
                  name="pay_date"
                  label={fm(obm.payDate)}
                  errors={messages(errors, "pay_date")}
                >
                  {(props) => (
                    <input
                      id={props.id}
                      type="date"
                      value={form.pay_date ?? ""}
                      min={form.last_day}
                      aria-describedby={props.describedBy}
                      aria-invalid={props.invalid}
                      onChange={(event) => set("pay_date")(event.target.value || null)}
                      className={FIELD}
                    />
                  )}
                </Labelled>
                <Labelled
                  name="severance"
                  label={fm(obm.severance)}
                  errors={messages(errors, "severance")}
                >
                  {(props) => (
                    <input
                      id={props.id}
                      inputMode="decimal"
                      value={form.severance}
                      aria-describedby={props.describedBy}
                      aria-invalid={props.invalid}
                      onChange={(event) => set("severance")(event.target.value)}
                      className={FIELD}
                    />
                  )}
                </Labelled>
                <Labelled
                  name="pay_in_lieu"
                  label={fm(obm.payInLieu)}
                  errors={messages(errors, "pay_in_lieu")}
                >
                  {(props) => (
                    <input
                      id={props.id}
                      inputMode="decimal"
                      value={form.pay_in_lieu}
                      aria-describedby={props.describedBy}
                      aria-invalid={props.invalid}
                      onChange={(event) => set("pay_in_lieu")(event.target.value)}
                      className={FIELD}
                    />
                  )}
                </Labelled>
              </div>
              {finalPay && Number(finalPay.hours_after_last_day) > 0 ? (
                <p className="text-sm font-medium text-fg" role="note" data-hours-after="">
                  {fm(obm.hoursAfter, { hours: finalPay.hours_after_last_day })}
                </p>
              ) : null}
              <p className="text-xs text-fg-muted">{fm(obm.terminatedRule)}</p>
            </>
          )}
        </section>
      ) : null}

      {step === "access" ? (
        <section className="flex flex-col gap-3" aria-label={fm(obm.step, { step })}>
          {summary}
          <Tick
            name="access_revoked"
            label={fm(obm.accessRevoked)}
            checked={form.access_revoked}
            onChange={set("access_revoked")}
          />
          <Tick
            name="equipment_returned"
            label={fm(obm.equipmentReturned)}
            checked={form.equipment_returned}
            onChange={set("equipment_returned")}
          />
          <p className="text-sm text-fg" data-self-service="">
            {fm(obm.selfService, {
              date: day(finalPay?.self_service_ends_on ?? form.last_day),
              days: state.self_service_days,
            })}
          </p>
        </section>
      ) : null}

      {step === "roe" ? (
        <section className="flex flex-col gap-3" aria-label={fm(obm.step, { step })}>
          {summary}
          {contractor ? (
            <p className="text-sm text-fg">{fm(obm.contractor)}</p>
          ) : state.roe ? (
            <p className="text-sm text-fg">{fm(obm.existingRoe, { code: state.roe.reason })}</p>
          ) : (
            <>
              <Tick
                name="create_roe"
                label={fm(obm.createRoe, { code: form.reason_code })}
                checked={form.create_roe}
                onChange={set("create_roe")}
              />
              <p className="text-xs text-fg-muted">{fm(obm.roeHint)}</p>
            </>
          )}
        </section>
      ) : null}

      {step === "review" ? (
        <section className="flex flex-col gap-3" aria-label={fm(obm.step, { step })}>
          {summary}
          <h2 className="text-lg font-semibold text-fg">{fm(obm.creates)}</h2>
          <ul className="flex list-disc flex-col gap-1 ps-5 text-sm text-fg">
            {contractor ? null : <li>{fm(obm.createsRun)}</li>}
            {contractor || !form.create_roe ? null : (
              <li>{fm(obm.createsRoe, { code: form.reason_code })}</li>
            )}
            <li>{fm(obm.createsChecklist)}</li>
            <li>{fm(obm.createsStatus, { day: day(form.last_day) })}</li>
            <li>
              {fm(obm.selfService, {
                date: day(finalPay?.self_service_ends_on ?? form.last_day),
                days: state.self_service_days,
              })}
            </li>
          </ul>
          <p className="text-sm text-fg-muted">{fm(obm.completionRule)}</p>
          {Object.keys(errors).length ? (
            <ul className="text-sm font-medium text-fg-danger" data-errors="">
              {Object.keys(errors).map((key) => (
                <li key={key}>{messages(errors, key)?.join(" ")}</li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      {notice ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {notice}
        </p>
      ) : null}
      <div className="flex justify-between gap-2">
        <Button
          type="button"
          variant="secondary"
          disabled={index === 0}
          onClick={() => go(OFFBOARDING_STEPS[Math.max(index - 1, 0)] ?? "last_day")}
        >
          {fm(obm.back)}
        </Button>
        {step === "review" ? (
          <Button type="button" variant="primary" disabled={busy} onClick={() => void complete()}>
            {busy ? fm(obm.completing) : fm(obm.complete)}
          </Button>
        ) : (
          <Button type="submit" variant="primary">
            {fm(obm.next, {
              name: fm(obm.step, { step: OFFBOARDING_STEPS[index + 1] ?? "review" }),
            })}
          </Button>
        )}
      </div>
    </form>
  );
}

/** The profile's Onboarding tab entry point: "Offboard…" or the wizard's outcome. */
export function OffboardingEntry({ org, workerId }: { org: string; workerId: string }) {
  const fm = useFormatMessage();
  const [state, setState] = useState<OffboardingState | null>(null);
  useEffect(() => {
    let cancelled = false;
    void onboardingApi.offboarding(org, workerId).then((answer) => {
      if (!cancelled && answer.status === 200) setState(answer.body);
    });
    return () => {
      cancelled = true;
    };
  }, [org, workerId]);
  if (!state?.wizard_available) return null;
  return (
    <p className="flex flex-wrap items-center gap-3 text-sm text-fg" data-offboarding-entry="">
      {state.final_run || state.roe ? (
        <span>
          {fm(obm.entryDone, {
            run: state.final_run?.number ?? "—",
            roe: state.roe?.status ?? "—",
          })}
        </span>
      ) : null}
      <Link className={LINK} href={`/o/${org}/people/employees/${workerId}/offboarding`}>
        {fm(obm.entry)}
      </Link>
    </p>
  );
}
