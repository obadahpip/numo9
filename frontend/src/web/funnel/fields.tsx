"use client";

import { useState, type ChangeEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import { passwordStrength, strengthScore } from "@/auth/passwordStrength";

import { funnelMessages as m } from "./messages";

const input =
  "mt-1.5 block min-h-12 w-full rounded-lg border bg-web-paper px-3 text-base text-web-text focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-web-focus";

function describedBy(id: string, hint?: ReactNode, error?: string): string | undefined {
  return (
    [hint ? `${id}-hint` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined
  );
}

function FieldFrame({
  id,
  label,
  hint,
  error,
  optional,
  children,
}: {
  id: string;
  label: string;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
  children: ReactNode;
}) {
  const fm = useFormatMessage();
  return (
    <div>
      <label htmlFor={id} className="block font-semibold">
        {label}
        {optional ? (
          <span className="ms-1 font-normal text-web-text-muted">{fm(m.optional)}</span>
        ) : null}
      </label>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className="mt-1 text-sm text-web-text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="mt-1 text-sm font-semibold text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function TextInput({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  optional,
  type = "text",
  autoComplete,
  inputMode,
  min,
  onBlur,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  hint?: ReactNode;
  optional?: boolean;
  type?: "text" | "email" | "tel" | "date";
  autoComplete?: string;
  inputMode?: "text" | "email" | "numeric" | "tel";
  /** Smallest value of a date field (`YYYY-MM-DD`). */
  min?: string;
  onBlur?: () => void;
}) {
  return (
    <FieldFrame id={id} label={label} hint={hint} error={error} optional={optional}>
      <input
        id={id}
        name={id}
        type={type}
        value={value}
        autoComplete={autoComplete}
        inputMode={inputMode}
        spellCheck={type === "email" ? false : undefined}
        min={min}
        required={!optional}
        onBlur={onBlur}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event: ChangeEvent<HTMLInputElement>) => onChange(event.target.value)}
        className={`${input} ${error ? "border-border-danger" : "border-border-strong"}`}
      />
    </FieldFrame>
  );
}

export function SelectInput({
  id,
  label,
  value,
  onChange,
  options,
  placeholder,
  error,
  optional,
  onBlur,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  placeholder: string;
  error?: string;
  optional?: boolean;
  onBlur?: () => void;
}) {
  return (
    <FieldFrame id={id} label={label} error={error} optional={optional}>
      <select
        id={id}
        name={id}
        value={value}
        required={!optional}
        onBlur={onBlur}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, undefined, error)}
        onChange={(event) => onChange(event.target.value)}
        className={`${input} ${error ? "border-border-danger" : "border-border-strong"}`}
      >
        <option value="">{placeholder}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FieldFrame>
  );
}

/** Multi-line text (lead forms, Q-02-T07). */
export function TextArea({
  id,
  label,
  value,
  onChange,
  error,
  optional,
  maxLength = 5000,
  onBlur,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  optional?: boolean;
  maxLength?: number;
  onBlur?: () => void;
}) {
  return (
    <FieldFrame id={id} label={label} error={error} optional={optional}>
      <textarea
        id={id}
        name={id}
        value={value}
        rows={5}
        maxLength={maxLength}
        required={!optional}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, undefined, error)}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        className={`${input} py-2 ${error ? "border-border-danger" : "border-border-strong"}`}
      />
    </FieldFrame>
  );
}

/** A checkbox with its label to the right and an error under it (consent boxes, Q-02-T07). */
export function CheckboxInput({
  id,
  label,
  checked,
  onChange,
  error,
  hint,
  tag,
}: {
  id: string;
  label: string;
  /** Muted text after the label, e.g. "(optional)". */
  tag?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  error?: string;
  hint?: ReactNode;
}) {
  return (
    <div>
      <div className="flex items-start gap-3">
        <input
          id={id}
          name={id}
          type="checkbox"
          checked={checked}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(id, hint, error)}
          onChange={(event) => onChange(event.target.checked)}
          className="mt-1 size-5 shrink-0 accent-web-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
        />
        <label htmlFor={id} className="text-base">
          {label}
          {tag ? <span className="ms-1 text-web-text-muted">{tag}</span> : null}
        </label>
      </div>
      {hint ? (
        <p id={`${id}-hint`} className="mt-1 ms-8 text-sm text-web-text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="mt-1 ms-8 text-sm font-semibold text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

const STRENGTH_MESSAGES = {
  empty: m.strengthEmpty,
  tooShort: m.strengthTooShort,
  fair: m.strengthFair,
  good: m.strengthGood,
  strong: m.strengthStrong,
} as const;

/** Password with show / hide and the strength meter of the app's sign-up (A-02-T10 rules). */
export function PasswordInput({
  id,
  label,
  value,
  onChange,
  error,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
}) {
  const fm = useFormatMessage();
  const [shown, setShown] = useState(false);
  const strength = passwordStrength(value);
  const score = strengthScore(strength);
  return (
    <FieldFrame id={id} label={label} error={error} hint={fm(STRENGTH_MESSAGES[strength])}>
      <div className="relative">
        <input
          id={id}
          name={id}
          type={shown ? "text" : "password"}
          value={value}
          autoComplete="new-password"
          required
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(id, true, error)}
          onChange={(event) => onChange(event.target.value)}
          className={`${input} pe-24 ${error ? "border-border-danger" : "border-border-strong"}`}
        />
        <button
          type="button"
          onClick={() => setShown((s) => !s)}
          aria-pressed={shown}
          className="absolute end-1 top-1/2 mt-[3px] min-h-10 -translate-y-1/2 rounded-md px-3 text-sm font-semibold text-web-link focus-visible:outline-2 focus-visible:outline-web-focus"
        >
          {fm(shown ? m.hidePassword : m.showPassword)}
        </button>
      </div>
      <div aria-hidden="true" className="mt-2 grid grid-cols-4 gap-1">
        {[1, 2, 3, 4].map((bar) => (
          <span
            key={bar}
            className={`h-1.5 rounded-full ${bar <= score ? "bg-web-text" : "bg-web-rule"}`}
          />
        ))}
      </div>
    </FieldFrame>
  );
}

/** Error summary at the top of a step (focus moves here on a failed submit). */
export function ErrorSummary({
  errors,
  labels,
  summaryRef,
}: {
  errors: Record<string, string>;
  labels: Record<string, string>;
  summaryRef: React.RefObject<HTMLDivElement | null>;
}) {
  const fm = useFormatMessage();
  const entries = Object.entries(errors).filter(([field]) => field in labels);
  if (entries.length === 0) return null;
  return (
    <div
      ref={summaryRef}
      tabIndex={-1}
      role="alert"
      className="rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-4 outline-none"
    >
      <p className="font-bold">{fm(m.errorSummary, { count: entries.length })}</p>
      <ul className="mt-2 list-disc ps-5">
        {entries.map(([field, message]) => (
          <li key={field}>
            <a href={`#${field}`} className="text-web-link underline">
              {fm(m.errorLink, { field: labels[field] ?? field, message })}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
