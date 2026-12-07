"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { currentAttribution } from "@/auth/attribution";
import { authRequest, fieldErrors, isAuthenticated, pendingFlow } from "@/auth/client";
import { requestFailureMessage } from "@/auth/messages";
import {
  defineMessages,
  useFormatMessage,
  type FormatMessage,
  type MessageDescriptor,
} from "@/i18n";

import { trackEvent } from "../analytics";
import { rememberLanguage } from "../languageChoice";
import { segmentForLocale } from "../locale";
import { ErrorSummary, PasswordInput, TextInput } from "./fields";
import { funnelMessages as m } from "./messages";

/** Every value the funnels collect (Q-01-T15 accountant, Q-01-T16 trial). */
export interface FunnelValues {
  name: string;
  email: string;
  password: string;
  practiceName: string;
  organisationName: string;
  province: string;
  businessNumber: string;
  package: string;
  interval: "month" | "year";
}

export type FunnelErrors = Partial<Record<keyof FunnelValues, string>>;

export interface StepProps {
  values: FunnelValues;
  set: <K extends keyof FunnelValues>(key: K, value: FunnelValues[K]) => void;
  errors: FunnelErrors;
}

/** One step of a funnel: its label, heading, fields (for server errors), checks and body. */
export interface FunnelStep {
  id: string;
  label: MessageDescriptor;
  title: MessageDescriptor;
  fields: (keyof FunnelValues)[];
  validate: (values: FunnelValues, fm: FormatMessage) => FunnelErrors;
  render: (props: StepProps) => ReactNode;
  /** Button text on this step (default Continue; the last step's button sends the request). */
  submit?: MessageDescriptor;
  note?: MessageDescriptor;
}

export interface FunnelConfig {
  path: "accountant" | "organisation";
  steps: FunnelStep[];
  /** Label of the confirmation shown as the last position of the progress list (if any). */
  verifyLabel?: MessageDescriptor;
  sentNext: MessageDescriptor;
  /** Body fields of the sign-up request beyond name / email / password. */
  body: (values: FunnelValues) => Record<string, string>;
  /** API field (allauth `param`) → funnel field. */
  params: Record<string, keyof FunnelValues>;
}

const CHECK = "✓";
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Step 1 of both funnels: your account. */
export function accountStep(title: MessageDescriptor): FunnelStep {
  return {
    id: "account",
    label: m.stepAccount,
    title,
    fields: ["name", "email", "password"],
    validate: (values, fm) => ({
      ...(values.name.trim() ? {} : { name: fm(m.nameRequired) }),
      ...(EMAIL.test(values.email.trim()) ? {} : { email: fm(m.emailInvalid) }),
      ...([...values.password].length >= 12 ? {} : { password: fm(m.passwordTooShort) }),
    }),
    render: ({ values, set, errors }) => (
      <AccountFields values={values} set={set} errors={errors} />
    ),
  };
}

function AccountFields({ values, set, errors }: StepProps) {
  const fm = useFormatMessage();
  return (
    <>
      <TextInput
        id="name"
        label={fm(m.name)}
        value={values.name}
        onChange={(v) => set("name", v)}
        error={errors.name}
        autoComplete="name"
      />
      <TextInput
        id="email"
        type="email"
        inputMode="email"
        label={fm(m.email)}
        value={values.email}
        onChange={(v) => set("email", v)}
        error={errors.email}
        autoComplete="email"
      />
      <PasswordInput
        id="password"
        label={fm(m.password)}
        value={values.password}
        onChange={(v) => set("password", v)}
        error={errors.password}
      />
    </>
  );
}

/** "en-CA" | "fr-CA" | "en-XA" → the sign-up API's locale (`fr-ca` from the French site, X-03-T10). */
const apiLocale = (locale: string) => (locale.toLowerCase().startsWith("fr") ? "fr-ca" : "en-ca");

const local = defineMessages({
  signInLink: {
    id: "web.funnel.signInLink",
    defaultMessage: "Sign in instead",
    description: "Link when an account already exists or is signed in",
  },
});

/**
 * The website's sign-up funnel engine (Q-01-T15/T16): at most three steps, values kept when going
 * back, focus on each step's heading, client checks with an error summary, and **one** sign-up
 * request (`POST /_allauth/browser/v1/auth/signup`, A-02) on the last step — nothing is created
 * before. Server errors land on their field, on the step that holds it. Success = the pending
 * email verification (allauth answers 401 `verify_email`, also for an address that already has
 * an account: no enumeration) → "Check your email". Funnel steps are sent as cookie-less
 * analytics events (`signup_step`, `signup_completed`).
 */
export function SignupFunnel({
  config,
  locale,
  initial = {},
  onSent,
}: {
  config: FunnelConfig;
  locale: string;
  initial?: Partial<FunnelValues>;
  onSent?: (values: FunnelValues) => void;
}) {
  const fm = useFormatMessage();
  const [values, setValues] = useState<FunnelValues>({
    name: "",
    email: "",
    password: "",
    practiceName: "",
    organisationName: "",
    province: "",
    businessNumber: "",
    package: "",
    interval: "month",
    ...initial,
  });
  const [index, setIndex] = useState(0);
  const [errors, setErrors] = useState<FunnelErrors>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const summary = useRef<HTMLDivElement>(null);
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    heading.current?.focus();
  }, [index, sent]);

  useEffect(() => {
    trackEvent("signup_step", { path: config.path, step: index + 1 });
  }, [config.path, index]);

  const step = config.steps[index]!;
  const last = index === config.steps.length - 1;
  const set: StepProps["set"] = (key, value) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!(key in current)) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const labels: Record<string, string> = {
    name: fm(m.name),
    email: fm(m.email),
    password: fm(m.password),
    practiceName: fm(m.practiceName),
    province: fm(m.province),
  };

  const send = async () => {
    setBusy(true);
    setProblem(null);
    const result = await authRequest("/auth/signup", {
      method: "POST",
      body: {
        path: config.path,
        name: values.name.trim(),
        email: values.email.trim(),
        password: values.password,
        ...config.body(values),
        locale: apiLocale(locale),
        ...currentAttribution(),
      },
    });
    setBusy(false);
    if (
      (result.status === 401 && pendingFlow(result.body) === "verify_email") ||
      (result.status === 200 && isAuthenticated(result.body))
    ) {
      trackEvent("signup_completed", { path: config.path });
      // Analytics goals (Q-04-T09): trial started / accountant sign-up.
      trackEvent(config.path === "organisation" ? "trial_started" : "accountant_signup");
      // The funnel's language is the visitor's choice (X-03-T10): the verify / sign-in pages and
      // the first app screen open in it before the profile is read.
      if (locale === "fr-CA" || locale === "en-CA") rememberLanguage(segmentForLocale(locale));
      onSent?.(values);
      setSent(values.email.trim());
      return;
    }
    if (result.status === 409) {
      setProblem(fm(m.alreadySignedIn));
      return;
    }
    if (result.status === 400) {
      const byField: FunnelErrors = {};
      const general: string[] = [];
      for (const [param, list] of Object.entries(fieldErrors(result.body))) {
        const field = config.params[param];
        const message = list.map((e) => e.message).join(" ");
        if (field) byField[field] = message;
        else general.push(message);
      }
      setErrors(byField);
      if (general.length) setProblem(general.join(" "));
      const target = config.steps.findIndex((s) => s.fields.some((f) => f in byField));
      if (target >= 0 && target !== index) setIndex(target);
      else requestAnimationFrame(() => summary.current?.focus());
      return;
    }
    setProblem(requestFailureMessage(fm, result.status, result.retryAfter));
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found = step.validate(values, fm);
    setErrors(found);
    if (Object.keys(found).length) {
      requestAnimationFrame(() => summary.current?.focus());
      return;
    }
    if (last) void send();
    else setIndex(index + 1);
  };

  const positions = [
    ...config.steps.map((s) => s.label),
    ...(config.verifyLabel ? [config.verifyLabel] : []),
  ];
  const current = sent ? positions.length - 1 : index;

  return (
    <div data-testid="signup-funnel" data-path={config.path}>
      <ol aria-label={fm(m.progress)} className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
        {positions.map((label, i) => {
          const state = i < current ? "done" : i === current ? "current" : "next";
          return (
            <li
              key={label.id}
              className="flex items-center gap-2"
              aria-current={state === "current" ? "step" : undefined}
            >
              <span
                aria-hidden="true"
                className={`inline-flex size-7 items-center justify-center rounded-full border-2 text-xs font-extrabold ${state === "next" ? "border-web-rule text-web-text-muted" : "border-web-text bg-web-sun text-web-text-on-sun"}`}
              >
                {state === "done" ? CHECK : i + 1}
              </span>
              <span className={state === "current" ? "font-bold" : "text-web-text-muted"}>
                <span aria-hidden="true">{fm(label)}</span>
                <span className="sr-only">
                  {state === "done"
                    ? fm(m.stepDone, { label: fm(label) })
                    : state === "current"
                      ? fm(m.stepCurrent, { label: fm(label) })
                      : fm(label)}
                </span>
              </span>
            </li>
          );
        })}
      </ol>

      {sent ? (
        <div className="mt-8">
          <h1
            ref={heading}
            tabIndex={-1}
            className="text-web-display-sm font-extrabold outline-none"
          >
            {fm(m.sentTitle)}
          </h1>
          <p className="mt-4 text-lg" data-testid="funnel-sent">
            {fm(m.sentBody, { email: sent })}
          </p>
          <p className="mt-3 text-web-text-muted">{fm(config.sentNext)}</p>
          <p className="mt-3 text-sm text-web-text-muted">{fm(m.sentSpam)}</p>
          <button
            type="button"
            onClick={() => {
              setSent(null);
              setIndex(0);
            }}
            className="mt-6 min-h-11 font-semibold text-web-link underline focus-visible:outline-2 focus-visible:outline-web-focus"
          >
            {fm(m.sentRetry)}
          </button>
        </div>
      ) : (
        <form
          noValidate
          onSubmit={onSubmit}
          className="mt-8 grid gap-5"
          aria-labelledby="funnel-heading"
        >
          <div>
            <h1
              id="funnel-heading"
              ref={heading}
              tabIndex={-1}
              className="text-web-display-sm font-extrabold outline-none"
            >
              {fm(step.title)}
            </h1>
            <p className="mt-1 text-sm text-web-text-muted">
              {fm(m.stepOf, { step: index + 1, total: config.steps.length })}
            </p>
          </div>
          {problem ? (
            <div
              role="alert"
              className="rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-4"
            >
              {problem}
            </div>
          ) : null}
          <ErrorSummary
            errors={errors as Record<string, string>}
            labels={labels}
            summaryRef={summary}
          />
          {step.render({ values, set, errors })}
          {step.note ? <p className="text-sm text-web-text-muted">{fm(step.note)}</p> : null}
          <button
            type="submit"
            disabled={busy}
            aria-busy={busy || undefined}
            className="inline-flex min-h-12 items-center justify-center rounded-[10px] bg-web-sun px-6 text-base font-bold text-web-text-on-sun hover:bg-web-sun-hover disabled:opacity-70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
          >
            {busy ? fm(m.working) : fm(step.submit ?? m.continue)}
          </button>
          {index > 0 ? (
            <button
              type="button"
              onClick={() => {
                setErrors({});
                setIndex(index - 1);
              }}
              className="min-h-11 justify-self-start font-semibold text-web-link underline focus-visible:outline-2 focus-visible:outline-web-focus"
            >
              {fm(m.back)}
            </button>
          ) : (
            <p className="text-sm">
              {fm(m.haveAccount)}
              <Link href="/login" className="ms-1 font-semibold text-web-link underline">
                {fm(local.signInLink)}
              </Link>
            </p>
          )}
        </form>
      )}
    </div>
  );
}
