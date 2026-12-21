"use client";

/**
 * Add-employee wizard (M-01-T14, wireframe m01-302), `/o/:org/people/employees/new`:
 *
 * 1. **Essentials** — legal first / last name, type, email, province of employment, hire date and
 *    the SIN (optional now; formats as typed, check digit checked inline; a temporary SIN asks for
 *    its expiry). Next saves the worker as a **Draft** (`POST …/workers`), so leaving later keeps
 *    it; server errors (duplicate SIN, postal code…) show under their fields.
 * 2. **TD1 (placeholder)** — basic personal amount until N-03.
 * 3. **Bank (optional)** — institution / transit / account (`PATCH`, pay method → direct
 *    deposit); Skip keeps cheque.
 * 4. **Invite to self-service** — invitation with the Employee role to the email; Add employee
 *    activates the worker (`POST …/status activate`) and opens the profile.
 *
 * The stepper announces "Step n of 4" politely; Enter in a field goes to the next step.
 * `resumeId` opens a draft at step 2.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import {
  PROVINCES,
  workerUrl,
  workersApi,
  type FieldErrors,
  type Province,
  type Worker,
  type WorkerType,
} from "./api";
import { pm, prm, wzm } from "./messages";
import { checkSin, formatSinInput, isTemporarySin, sinDigits } from "./sin";

export const STEPS = ["essentials", "td1", "bank", "invite"] as const;
type Step = (typeof STEPS)[number];

interface Essentials {
  legal_first_name: string;
  legal_last_name: string;
  type: WorkerType;
  email: string;
  province_of_employment: Province | "";
  hire_date: string;
  sin: string;
  sin_expiry: string;
}

function Input({
  label,
  value,
  onChange,
  errors,
  hint,
  type = "text",
  required = false,
  autoComplete,
  inputMode,
  name,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  errors?: string[];
  hint?: ReactNode;
  type?: string;
  required?: boolean;
  autoComplete?: string;
  inputMode?: "numeric" | "text" | "email";
  name: string;
}) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = errors?.length ? `${id}-error` : undefined;
  return (
    <div className="grid gap-1" data-field={name}>
      <label
        htmlFor={id}
        className={`text-sm font-medium text-fg ${
          required ? "after:ms-0.5 after:text-fg-danger after:content-['*']" : ""
        }`}
      >
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        required={required}
        autoComplete={autoComplete}
        inputMode={inputMode}
        aria-invalid={errors?.length ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(" ") || undefined}
        onChange={(event) => onChange(event.target.value)}
        className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm text-fg"
      />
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

export interface AddWorkerWizardProps {
  org: string;
  /** A draft to continue (from the list's Resume), opened at step 2. */
  resumeId?: string;
  navigate?: (href: string) => void;
}

export function AddWorkerWizard({
  org,
  resumeId,
  navigate = (href) => window.location.assign(href),
}: Readonly<AddWorkerWizardProps>) {
  const fm = useFormatMessage();
  const typeId = useId();
  const provinceId = useId();
  const [step, setStep] = useState<Step>(resumeId ? "td1" : "essentials");
  const [worker, setWorker] = useState<Worker | null>(null);
  const [form, setForm] = useState<Essentials>({
    legal_first_name: "",
    legal_last_name: "",
    type: "employee",
    email: "",
    province_of_employment: "",
    hire_date: "",
    sin: "",
    sin_expiry: "",
  });
  const [bank, setBank] = useState({ institution: "", transit: "", account: "" });
  const [invite, setInvite] = useState(true);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!resumeId) return;
    void workersApi.get(org, resumeId).then((result) => {
      if (result.status === 200) setWorker(result.body);
    });
  }, [org, resumeId]);

  const index = STEPS.indexOf(step);
  const set = (key: keyof Essentials) => (value: string) =>
    setForm((current) => ({ ...current, [key]: value }));
  const sinState = checkSin(form.sin);
  const temporary = isTemporarySin(form.sin);

  const saveEssentials = async (): Promise<boolean> => {
    const body = {
      legal_first_name: form.legal_first_name,
      legal_last_name: form.legal_last_name,
      type: form.type,
      email: form.email,
      province_of_employment: form.province_of_employment || undefined,
      hire_date: form.hire_date || undefined,
      ...(form.sin ? { sin: sinDigits(form.sin) } : {}),
      ...(temporary && form.sin_expiry ? { sin_expiry: form.sin_expiry } : {}),
    } as Parameters<typeof workersApi.create>[1];
    const result = worker
      ? await workersApi.update(org, worker.id, body)
      : await workersApi.create(org, body);
    if (result.status === 200 || result.status === 201) {
      setWorker(result.body);
      setErrors({});
      setNotice(fm(wzm.draftNote));
      return true;
    }
    setErrors(result.status === 400 ? (result.body as unknown as FieldErrors) : {});
    setNotice(fm(wzm.failed));
    return false;
  };

  const saveBank = async (): Promise<boolean> => {
    if (!worker || !(bank.institution || bank.transit || bank.account)) return true;
    const result = await workersApi.update(org, worker.id, { bank });
    if (result.status === 200) {
      setWorker(result.body);
      setErrors({});
      return true;
    }
    setErrors(result.body as unknown as FieldErrors);
    setNotice(fm(wzm.failed));
    return false;
  };

  const finish = async () => {
    if (!worker) return;
    const activated = await workersApi.status(org, worker.id, { action: "activate" });
    if (activated.status !== 200) {
      setErrors(activated.body as unknown as FieldErrors);
      setNotice(fm(wzm.failed));
      return;
    }
    if (invite && worker.email) {
      const sent = await apiRequest("/api/v1/invitations", {
        method: "POST",
        body: {
          kind: "organisation_user",
          email: worker.email,
          role: "employee",
          organisation: org,
        },
      });
      if (sent.status !== 201) {
        setNotice(fm(wzm.inviteFailed));
        return;
      }
    }
    navigate(workerUrl(org, worker.id));
  };

  const next = async (event?: FormEvent) => {
    event?.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      if (step === "essentials") {
        if (sinState === "invalid") {
          setErrors({ sin: [fm(wzm.sinInvalid)] });
          return;
        }
        if (await saveEssentials()) setStep("td1");
      } else if (step === "td1") setStep("bank");
      else if (step === "bank") {
        if (await saveBank()) setStep("invite");
      } else await finish();
    } finally {
      setBusy(false);
    }
  };

  const provinceOptions = PROVINCES.map((code) => ({ code, label: fm(pm.province, { code }) }));

  return (
    <form
      className="flex max-w-5xl flex-col gap-6"
      onSubmit={(event) => void next(event)}
      noValidate
    >
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(wzm.title)}</h1>
      <ol aria-label={fm(wzm.steps)} className="grid gap-2 md:grid-cols-4">
        {STEPS.map((key, position) => (
          <li
            key={key}
            aria-current={key === step ? "step" : undefined}
            className={`rounded-md border px-3 py-2 text-center text-sm ${
              key === step
                ? "border-border-strong bg-accent font-semibold text-fg"
                : "border-border text-fg-muted"
            }`}
          >
            {position + 1} {fm(wzm.step, { step: key })}
          </li>
        ))}
      </ol>
      <p role="status" aria-live="polite" className="sr-only">
        {fm(wzm.progress, {
          current: index + 1,
          total: STEPS.length,
          name: fm(wzm.step, { step }),
        })}
      </p>
      {notice ? (
        <p className="text-sm text-fg" data-wizard-notice="">
          {notice}
        </p>
      ) : null}

      {step === "essentials" ? (
        <section className="flex flex-col gap-4" aria-label={fm(wzm.step, { step })}>
          <p className="text-sm text-fg-muted">{fm(wzm.intro)}</p>
          <div className="grid gap-4 md:grid-cols-3">
            <Input
              name="legal_first_name"
              label={fm(prm.legalFirst)}
              value={form.legal_first_name}
              onChange={set("legal_first_name")}
              errors={errors.legal_first_name}
              required
              autoComplete="off"
            />
            <Input
              name="legal_last_name"
              label={fm(prm.legalLast)}
              value={form.legal_last_name}
              onChange={set("legal_last_name")}
              errors={errors.legal_last_name}
              required
              autoComplete="off"
            />
            <div className="grid gap-1" data-field="type">
              <label htmlFor={typeId} className="text-sm font-medium text-fg">
                {fm(wzm.type)}
              </label>
              <select
                id={typeId}
                value={form.type}
                onChange={(event) => set("type")(event.target.value)}
                className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm"
              >
                {(["employee", "contractor"] as const).map((type) => (
                  <option key={type} value={type}>
                    {fm(pm.type, { type })}
                  </option>
                ))}
              </select>
            </div>
            <Input
              name="email"
              type="email"
              inputMode="email"
              label={fm(prm.email)}
              value={form.email}
              onChange={set("email")}
              errors={errors.email}
              required
              autoComplete="off"
            />
            <div className="grid gap-1" data-field="province_of_employment">
              <label
                htmlFor={provinceId}
                className="text-sm font-medium text-fg after:ms-0.5 after:text-fg-danger after:content-['*']"
              >
                {fm(prm.provinceOfEmployment)}
              </label>
              <select
                id={provinceId}
                value={form.province_of_employment}
                aria-invalid={errors.province_of_employment?.length ? true : undefined}
                onChange={(event) => set("province_of_employment")(event.target.value)}
                className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm"
              >
                <option value="">{fm(prm.noProvince)}</option>
                {provinceOptions.map((option) => (
                  <option key={option.code} value={option.code}>
                    {option.label}
                  </option>
                ))}
              </select>
              {errors.province_of_employment?.length ? (
                <p className="text-sm font-medium text-fg-danger">
                  {errors.province_of_employment.join(" ")}
                </p>
              ) : null}
            </div>
            <Input
              name="hire_date"
              type="date"
              label={fm(prm.hireDate)}
              value={form.hire_date}
              onChange={set("hire_date")}
              errors={errors.hire_date}
              required
            />
            <Input
              name="sin"
              label={fm(prm.sin)}
              value={form.sin}
              onChange={(value) => set("sin")(formatSinInput(value))}
              inputMode="numeric"
              autoComplete="off"
              hint={sinState === "valid" ? fm(wzm.sinValid) : fm(wzm.sinHint)}
              errors={sinState === "invalid" ? [fm(wzm.sinInvalid)] : (errors.sin ?? undefined)}
            />
            {temporary ? (
              <Input
                name="sin_expiry"
                type="date"
                label={fm(wzm.sinExpiry)}
                value={form.sin_expiry}
                onChange={set("sin_expiry")}
                hint={fm(wzm.sinExpiryHint)}
                errors={errors.sin_expiry}
                required
              />
            ) : null}
          </div>
        </section>
      ) : null}

      {step === "td1" ? (
        <section aria-label={fm(wzm.step, { step })}>
          <p className="max-w-2xl text-sm text-fg">{fm(wzm.td1Body)}</p>
        </section>
      ) : null}

      {step === "bank" ? (
        <section className="flex flex-col gap-4" aria-label={fm(wzm.step, { step })}>
          <p className="max-w-2xl text-sm text-fg-muted">{fm(wzm.bankBody)}</p>
          <div className="grid gap-4 md:grid-cols-3">
            <Input
              name="bank_institution"
              label={fm(prm.bankInstitution)}
              value={bank.institution}
              onChange={(value) => setBank((b) => ({ ...b, institution: value }))}
              errors={errors.bank_institution}
              inputMode="numeric"
              autoComplete="off"
            />
            <Input
              name="bank_transit"
              label={fm(prm.bankTransit)}
              value={bank.transit}
              onChange={(value) => setBank((b) => ({ ...b, transit: value }))}
              errors={errors.bank_transit}
              inputMode="numeric"
              autoComplete="off"
            />
            <Input
              name="bank_account"
              label={fm(prm.bankAccountNumber)}
              value={bank.account}
              onChange={(value) => setBank((b) => ({ ...b, account: value }))}
              errors={errors.bank_account}
              inputMode="numeric"
              autoComplete="off"
            />
          </div>
        </section>
      ) : null}

      {step === "invite" ? (
        <section aria-label={fm(wzm.step, { step })}>
          {worker?.email ? (
            <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={invite}
                onChange={(event) => setInvite(event.target.checked)}
              />
              {fm(wzm.inviteLabel, { email: worker.email })}
            </label>
          ) : (
            <p className="text-sm text-fg-muted">{fm(wzm.inviteNoEmail)}</p>
          )}
        </section>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
        <Link href={`/o/${org}/people/employees`} className="text-sm text-fg underline">
          {fm(wzm.cancel)}
        </Link>
        <div className="flex gap-2">
          {index > 0 ? (
            <Button variant="secondary" onClick={() => setStep(STEPS[index - 1] ?? "essentials")}>
              {fm(wzm.back)}
            </Button>
          ) : null}
          {step === "bank" ? (
            <Button variant="secondary" onClick={() => setStep("invite")}>
              {fm(wzm.skip)}
            </Button>
          ) : null}
          <Button variant="primary" type="submit" disabled={busy} aria-keyshortcuts="Enter">
            {step === "invite" ? fm(wzm.finish) : fm(wzm.next)}
          </Button>
        </div>
      </div>
    </form>
  );
}
