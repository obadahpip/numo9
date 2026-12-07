"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { leadSource, type LeadSource } from "@/auth/attribution";
import { useFormatMessage, type FormatMessage, type MessageDescriptor } from "@/i18n";

import { trackEvent } from "../analytics";
import { CheckboxInput, ErrorSummary, SelectInput, TextArea, TextInput } from "../funnel/fields";
import { PROVINCES } from "../funnel/provinces";
import { CONSENT_VERSION, leadFieldErrors, submitLead, type LeadType } from "./api";
import { Captcha } from "./Captcha";
import type { CaptchaConfig } from "./captchaConfig";
import { leadMessages as m } from "./messages";

/** Every value the four forms collect. */
export interface LeadValues {
  name: string;
  email: string;
  phone: string;
  company: string;
  province: string;
  message: string;
  client_count: string;
  preferred_time: string;
  preferred_date: string;
  consent_marketing: boolean;
  consent_newsletter: boolean;
}

type Field = keyof LeadValues;
export type LeadErrors = Partial<Record<Field | "captcha", string>>;

const EMPTY: LeadValues = {
  name: "",
  email: "",
  phone: "",
  company: "",
  province: "",
  message: "",
  client_count: "",
  preferred_time: "any",
  preferred_date: "",
  consent_marketing: false,
  consent_newsletter: false,
};

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE = /^[0-9+() .-]{7,32}$/;

interface FormSpec {
  title: MessageDescriptor;
  intro: MessageDescriptor;
  submit: MessageDescriptor;
  /** Fields shown, in order. */
  fields: Field[];
  /** Fields that must be filled (email always is). */
  required: Field[];
  labels: Partial<Record<Field, MessageDescriptor>>;
}

/** What each form shows and requires — the same rules as the server (Q-02-T03). */
export const FORMS: Record<LeadType, FormSpec> = {
  contact: {
    title: m.contactTitle,
    intro: m.contactIntro,
    submit: m.contactSubmit,
    fields: ["name", "email", "company", "province", "message", "consent_marketing"],
    required: ["name", "email", "message"],
    labels: { company: m.company, message: m.message },
  },
  demo: {
    title: m.demoTitle,
    intro: m.demoIntro,
    submit: m.demoSubmit,
    fields: [
      "name",
      "email",
      "phone",
      "company",
      "province",
      "preferred_time",
      "preferred_date",
      "message",
      "consent_marketing",
    ],
    required: ["name", "email", "company", "province"],
    labels: { email: m.workEmail, company: m.business, message: m.messageOptional },
  },
  partner: {
    title: m.partnerTitle,
    intro: m.partnerIntro,
    submit: m.partnerSubmit,
    fields: [
      "name",
      "email",
      "company",
      "province",
      "client_count",
      "message",
      "consent_marketing",
    ],
    required: ["name", "email", "company", "province"],
    labels: { company: m.firm, message: m.messageOptional },
  },
  newsletter: {
    title: m.newsletterTitle,
    intro: m.newsletterIntro,
    submit: m.newsletterSubmit,
    fields: ["email", "consent_newsletter"],
    required: ["email", "consent_newsletter"],
    labels: {},
  },
};

const BASE_LABELS: Record<Field, MessageDescriptor> = {
  name: m.name,
  email: m.email,
  phone: m.phone,
  company: m.company,
  province: m.province,
  message: m.message,
  client_count: m.clients,
  preferred_time: m.preferredTime,
  preferred_date: m.preferredDate,
  consent_marketing: m.consentMarketing,
  consent_newsletter: m.consentNewsletter,
};

/** The inline error of an empty required field (company: business or firm, by form). */
const REQUIRED: Partial<Record<Field, MessageDescriptor>> = {
  name: m.nameRequired,
  province: m.chooseProvince,
  message: m.messageRequired,
};

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** Client checks of one field (the server checks again). */
export function checkField(
  type: LeadType,
  field: Field,
  values: LeadValues,
  fm: FormatMessage,
): string | undefined {
  const spec = FORMS[type];
  const value = values[field];
  if (field === "email") {
    if (!EMAIL.test(values.email.trim())) return fm(m.emailInvalid);
    return undefined;
  }
  if (field === "consent_newsletter") {
    return spec.required.includes(field) && !values.consent_newsletter
      ? fm(m.newsletterConsentRequired)
      : undefined;
  }
  if (field === "phone" && values.phone.trim() && !PHONE.test(values.phone.trim())) {
    return fm(m.phoneInvalid);
  }
  if (field === "preferred_date" && values.preferred_date && values.preferred_date < today()) {
    return fm(m.dateInPast);
  }
  if (spec.required.includes(field) && typeof value === "string" && !value.trim()) {
    return fm(REQUIRED[field] ?? (type === "partner" ? m.firmRequired : m.businessRequired));
  }
  return undefined;
}

export function checkAll(type: LeadType, values: LeadValues, fm: FormatMessage): LeadErrors {
  const errors: LeadErrors = {};
  for (const field of FORMS[type].fields) {
    const problem = checkField(type, field, values, fm);
    if (problem) errors[field] = problem;
  }
  return errors;
}

/** "en-CA" | "fr-CA" | "en-XA" → the API's locale. */
const apiLocale = (locale: string) => (locale.toLowerCase().startsWith("fr") ? "fr-ca" : "en-ca");

/**
 * One website lead form (Q-02-T07): Contact, Book a guided demo (preferred time), Accountant
 * partnership or Newsletter — labels above fields, inline errors on blur and on submit with an
 * error summary (focused, linking to fields), one primary button disabled while sending, CASL
 * consent boxes unticked, the honeypot `website` (hidden from people and assistive technology),
 * the first-touch source as hidden fields (Q-02-T06) and the CAPTCHA widget when configured. One
 * request (`POST /api/public/v1/leads/`); success replaces the form (heading focused); failures
 * keep what was typed. A `lead_submitted` analytics event (type only) on success.
 */
export function LeadForm({
  type,
  locale,
  captcha = null,
  headingLevel = 2,
  headingId,
}: {
  type: LeadType;
  locale: string;
  captcha?: CaptchaConfig | null;
  headingLevel?: 2 | 3;
  /** Id of the form's heading (for a page section labelled by it). */
  headingId?: string;
}) {
  const fm = useFormatMessage();
  const spec = FORMS[type];
  const uid = useId().replace(/:/g, "");
  const id = (field: string) => `${type}-${field}-${uid}`;
  const [values, setValues] = useState<LeadValues>(EMPTY);
  const [errors, setErrors] = useState<LeadErrors>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<string | null>(null);
  const [honeypot, setHoneypot] = useState("");
  const [token, setToken] = useState("");
  const [captchaReset, setCaptchaReset] = useState(0);
  const [source, setSource] = useState<LeadSource>({});
  const summary = useRef<HTMLDivElement>(null);
  const done = useRef<HTMLHeadingElement>(null);
  const sending = useRef(false);
  const Heading = headingLevel === 2 ? "h2" : "h3";
  const titleId = headingId ?? id("heading");

  useEffect(() => setSource(leadSource()), []);
  useEffect(() => {
    if (sent !== null) done.current?.focus();
  }, [sent]);

  const set = <K extends Field>(field: K, value: LeadValues[K]) => {
    setValues((current) => ({ ...current, [field]: value }));
    if (errors[field]) {
      setErrors((current) => {
        const next = { ...current };
        delete next[field];
        return next;
      });
    }
  };
  const blur = (field: Field) => () => {
    const found = checkField(type, field, values, fm);
    setErrors((current) => {
      const next = { ...current };
      if (found) next[field] = found;
      else delete next[field];
      return next;
    });
  };

  const labelOf = (field: Field) =>
    fm((spec.labels[field] ?? BASE_LABELS[field]) as MessageDescriptor);
  const labels: Record<string, string> = Object.fromEntries(
    spec.fields.map((field) => [id(field), labelOf(field)]),
  );
  const summaryErrors: Record<string, string> = Object.fromEntries(
    Object.entries(errors)
      .filter(([field]) => field !== "captcha")
      .map(([field, message]) => [id(field), message as string]),
  );

  const send = async () => {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setProblem(null);
    const body: Record<string, unknown> = {
      type,
      locale: apiLocale(locale),
      website: honeypot,
      captcha: token,
      consent_text_version: CONSENT_VERSION,
      ...source,
    };
    for (const field of spec.fields) {
      const value = values[field];
      body[field] = typeof value === "string" ? value.trim() : value;
    }
    if (type === "demo" && !values.preferred_date) body.preferred_date = null;
    const result = await submitLead(body);
    sending.current = false;
    setBusy(false);
    if (result.status === 202) {
      trackEvent("lead_submitted", { type });
      setSent(values.email.trim());
      return;
    }
    if (result.status === 429) {
      setProblem(fm(m.tooMany));
      return;
    }
    if (result.status === 400 && result.body.code === "leads.captcha_failed") {
      setProblem(fm(m.captchaFailed));
      setCaptchaReset((n) => n + 1);
      return;
    }
    if (result.status === 400) {
      const byField = leadFieldErrors(result.body);
      const known: LeadErrors = {};
      const other: string[] = [];
      for (const [field, message] of Object.entries(byField)) {
        if ((spec.fields as string[]).includes(field)) known[field as Field] = message;
        else other.push(message);
      }
      setErrors(known);
      if (other.length) setProblem(other.join(" "));
      requestAnimationFrame(() => summary.current?.focus());
      return;
    }
    setProblem(fm(m.failed));
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found = checkAll(type, values, fm);
    setErrors(found);
    if (Object.keys(found).length) {
      requestAnimationFrame(() => summary.current?.focus());
      return;
    }
    void send();
  };

  if (sent !== null) {
    return (
      <div
        role="status"
        data-testid={`lead-sent-${type}`}
        className="rounded-web-card bg-web-paper"
      >
        <Heading ref={done} tabIndex={-1} className="text-2xl font-extrabold outline-none">
          {fm(type === "newsletter" ? m.sentNewsletterTitle : m.sentTitle)}
        </Heading>
        <p className="mt-3 text-lg">{fm(m.sentBody, { email: sent })}</p>
        {type === "newsletter" ? null : (
          <button
            type="button"
            onClick={() => {
              setValues(EMPTY);
              setSent(null);
              setCaptchaReset((n) => n + 1);
            }}
            className="mt-5 min-h-11 font-semibold text-web-link underline focus-visible:outline-2 focus-visible:outline-web-focus"
          >
            {fm(m.sendAnother)}
          </button>
        )}
      </div>
    );
  }

  const optional = (field: Field) => !spec.required.includes(field);
  const text = (
    field: "name" | "email" | "phone" | "company" | "preferred_date",
    extra: Partial<Parameters<typeof TextInput>[0]> = {},
  ) => (
    <TextInput
      key={field}
      id={id(field)}
      label={labelOf(field)}
      value={values[field]}
      onChange={(v) => set(field, v)}
      onBlur={blur(field)}
      error={errors[field]}
      optional={optional(field)}
      {...extra}
    />
  );

  const render = (field: Field) => {
    switch (field) {
      case "name":
        return text("name", { autoComplete: "name" });
      case "email":
        return text("email", { type: "email", inputMode: "email", autoComplete: "email" });
      case "phone":
        return text("phone", { type: "tel", inputMode: "tel", autoComplete: "tel" });
      case "company":
        return text("company", { autoComplete: "organization" });
      case "preferred_date":
        return text("preferred_date", { type: "date", min: today() });
      case "province":
        return (
          <SelectInput
            key={field}
            id={id(field)}
            label={labelOf(field)}
            value={values.province}
            onChange={(v) => set("province", v)}
            onBlur={blur("province")}
            options={PROVINCES.map((p) => ({ value: p.code, label: fm(p.name) }))}
            placeholder={fm(m.provincePlaceholder)}
            error={errors.province}
            optional={optional("province")}
          />
        );
      case "client_count":
        return (
          <SelectInput
            key={field}
            id={id(field)}
            label={labelOf(field)}
            value={values.client_count}
            onChange={(v) => set("client_count", v)}
            options={[
              { value: "<25", label: fm(m.clientsSmall) },
              { value: "25-100", label: fm(m.clientsMedium) },
              { value: ">100", label: fm(m.clientsLarge) },
            ]}
            placeholder={fm(m.provincePlaceholder)}
            optional
          />
        );
      case "message":
        return (
          <TextArea
            key={field}
            id={id(field)}
            label={labelOf(field)}
            value={values.message}
            onChange={(v) => set("message", v)}
            onBlur={blur("message")}
            error={errors.message}
            optional={optional("message")}
          />
        );
      case "preferred_time":
        return (
          <fieldset key={field}>
            <legend className="font-semibold">{labelOf(field)}</legend>
            <div className="mt-2 flex flex-wrap gap-3">
              {(
                [
                  ["morning", m.morning],
                  ["afternoon", m.afternoon],
                  ["any", m.anyTime],
                ] as const
              ).map(([value, label]) => (
                <label
                  key={value}
                  className="inline-flex min-h-11 items-center gap-2 rounded-full border border-web-rule px-4 has-[:checked]:border-web-text has-[:checked]:bg-web-sun-soft"
                >
                  <input
                    type="radio"
                    name={id("preferred_time")}
                    value={value}
                    checked={values.preferred_time === value}
                    onChange={() => set("preferred_time", value)}
                    className="accent-web-text"
                  />
                  {fm(label)}
                </label>
              ))}
            </div>
          </fieldset>
        );
      case "consent_marketing":
        return (
          <CheckboxInput
            key={field}
            id={id(field)}
            label={fm(m.consentMarketing)}
            tag={fm(m.optional)}
            checked={values.consent_marketing}
            onChange={(v) => set("consent_marketing", v)}
          />
        );
      case "consent_newsletter":
        return (
          <CheckboxInput
            key={field}
            id={id(field)}
            label={fm(m.consentNewsletter)}
            checked={values.consent_newsletter}
            onChange={(v) => set("consent_newsletter", v)}
            error={errors.consent_newsletter}
            hint={fm(m.consentNote)}
          />
        );
    }
  };

  return (
    <form
      noValidate
      onSubmit={onSubmit}
      aria-labelledby={titleId}
      data-testid={`lead-form-${type}`}
      className="grid gap-5"
    >
      <div>
        <Heading id={titleId} className="text-2xl font-extrabold">
          {fm(spec.title)}
        </Heading>
        <p className="mt-1 text-web-text-muted">{fm(spec.intro)}</p>
      </div>
      {problem ? (
        <div
          role="alert"
          className="rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-4"
        >
          {problem}
        </div>
      ) : null}
      <ErrorSummary errors={summaryErrors} labels={labels} summaryRef={summary} />
      {spec.fields.map(render)}
      {/* Honeypot: hidden from people and assistive technology; bots fill it (Q-02-T03). */}
      <div aria-hidden="true" className="absolute -left-[10000px] h-px w-px overflow-hidden">
        <label htmlFor={id("website")}>{fm(m.honeypot)}</label>
        <input
          id={id("website")}
          name="website"
          type="text"
          tabIndex={-1}
          autoComplete="off"
          value={honeypot}
          onChange={(event) => setHoneypot(event.target.value)}
        />
      </div>
      {Object.entries(source).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <Captcha
        config={captcha}
        language={apiLocale(locale).slice(0, 2)}
        onToken={setToken}
        resetKey={captchaReset}
      />
      <button
        type="submit"
        disabled={busy}
        aria-busy={busy || undefined}
        className="inline-flex min-h-12 items-center justify-center justify-self-start rounded-[10px] bg-web-sun px-6 text-base font-bold text-web-text-on-sun hover:bg-web-sun-hover disabled:opacity-70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
      >
        {busy ? fm(m.sending) : fm(spec.submit)}
      </button>
    </form>
  );
}
