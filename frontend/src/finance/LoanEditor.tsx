"use client";

/**
 * Loan editor (FN-01-T14), `/o/:org/finance/loans/new` (`?existing=1`: existing-loan mode) and
 * `/o/:org/finance/loans/:id`. Flow F4 (phase plan §3.4): type → lender and the five numbers from
 * the lender's paper → schedule → accounts → save.
 *
 * - **Type cards** (radio cards with a plain description); a type sets sensible defaults — a
 *   mortgage compounds semi-annually, a line of credit is revolving with interest on the daily
 *   balance, interest only and no term.
 * - **Quick form**: direction, lender or borrower, reference, then amount, annual rate ("6.99",
 *   "6.99%" or "0.0699"), term, payment frequency and first payment date.
 * - **Schedule card**: the payment count and first date now; FN-02 plugs the live schedule
 *   preview (payment, total interest, payoff date) into the `schedulePreview` slot.
 * - **More terms** (collapsed): disbursement date, compounding, payment type and stated payment,
 *   rate type, amortization, balloon, currency, rate-change basis, business-day roll, revolving
 *   and daily-balance flags, security, the financed asset (disabled until Fixed assets, I-01), and
 *   fees once the loan is saved.
 * - **Existing loan** toggle: balance owed as at a date, next payment, payments left and the
 *   account that holds the balance today; saved through `opening-balance` after the loan.
 * - **Accounts card**: what the loan will use or create (the server's preview, refreshed as the
 *   type, direction, lender or reference change) and the bank account payments come from; saving
 *   sends `provision_accounts: true`, so the card is the confirmation.
 * - **Inline validation**: the obvious checks while typing (amount, first payment before the
 *   disbursement, balloon not below the amount), then every server rule on its field.
 *
 * An active (or closed) loan shows its terms read-only (they change through events). Unsaved
 * changes are guarded; Ctrl+Enter saves, Esc cancels.
 */
import {
  Badge,
  Button,
  Checkbox,
  Combobox,
  ErrorState,
  Input,
  RadioGroup,
  Skeleton,
  UnsavedChangesDialog,
  formatDate,
  formatMoney,
  type AppLocale,
  useUnsavedChangesGuard,
  type ComboboxOption,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { useFormLabels } from "@/components/useFormLabels";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";

import {
  COMPOUNDINGS,
  FREQUENCIES,
  LOAN_TYPES,
  PAYMENT_TYPES,
  loanUrl,
  loansApi,
  type Compounding,
  type Loan,
  type LoanAccountPreview,
  type LoanDirection,
  type LoanInput,
  type LoanRefusal,
  type LoanType,
  type PaymentFrequency,
  type PaymentType,
  type RateChangeBasis,
} from "./api";
import { lem } from "./editorMessages";
import { loanLabels } from "./messages";

/** What the editor holds: text as typed, references as ids. */
export interface LoanValues {
  type: LoanType;
  direction: LoanDirection;
  contact: string | null;
  reference: string;
  principal: string;
  rate: string;
  term_months: string;
  payment_frequency: PaymentFrequency;
  first_payment_date: string;
  disbursement_date: string;
  compounding: Compounding;
  payment_type: PaymentType;
  payment_amount: string;
  rate_type: "fixed" | "variable";
  amortisation_months: string;
  balloon_amount: string;
  currency: string;
  rate_change_basis: RateChangeBasis;
  roll_to_business_day: boolean;
  is_revolving: boolean;
  daily_balance_basis: boolean;
  security_note: string;
  bank_account: string | null;
}

export const EMPTY_LOAN: LoanValues = {
  type: "vehicle",
  direction: "borrowed",
  contact: null,
  reference: "",
  principal: "",
  rate: "",
  term_months: "",
  payment_frequency: "monthly",
  first_payment_date: "",
  disbursement_date: "",
  compounding: "monthly",
  payment_type: "blended",
  payment_amount: "",
  rate_type: "fixed",
  amortisation_months: "",
  balloon_amount: "",
  currency: "CAD",
  rate_change_basis: "next_period",
  roll_to_business_day: false,
  is_revolving: false,
  daily_balance_basis: false,
  security_note: "",
  bank_account: null,
};

/** The existing-loan fields (FN-01-T08). */
export interface OpeningValues {
  balance: string;
  as_of: string;
  next_payment_date: string;
  remaining_payments: string;
  offset_account: string | null;
}

const EMPTY_OPENING: OpeningValues = {
  balance: "",
  as_of: "",
  next_payment_date: "",
  remaining_payments: "",
  offset_account: null,
};

/** Defaults a type brings (the person can change them under More terms). */
export function typeDefaults(type: LoanType): Partial<LoanValues> {
  if (type === "line_of_credit")
    return {
      is_revolving: true,
      daily_balance_basis: true,
      compounding: "daily",
      payment_type: "interest_only",
      term_months: "",
    };
  const base: Partial<LoanValues> = {
    is_revolving: false,
    daily_balance_basis: false,
    payment_type: "blended",
  };
  return { ...base, compounding: type === "mortgage" ? "semi_annual" : "monthly" };
}

const num = (value: string | null) => (value === null ? "" : String(Number(value)));

export function valuesOf(loan: Loan): LoanValues {
  return {
    type: loan.type,
    direction: loan.direction,
    contact: loan.contact?.id ?? null,
    reference: loan.reference,
    principal: num(loan.principal),
    rate: num(loan.nominal_annual_rate),
    term_months: loan.term_months === null ? "" : String(loan.term_months),
    payment_frequency: loan.payment_frequency,
    first_payment_date: loan.first_payment_date ?? "",
    disbursement_date: loan.disbursement_date ?? "",
    compounding: loan.compounding,
    payment_type: loan.payment_type,
    payment_amount: num(loan.payment_amount),
    rate_type: loan.rate_type,
    amortisation_months: loan.amortisation_months === null ? "" : String(loan.amortisation_months),
    balloon_amount: num(loan.balloon_amount),
    currency: loan.currency,
    rate_change_basis: loan.rate_change_basis,
    roll_to_business_day: loan.roll_to_business_day,
    is_revolving: loan.is_revolving,
    daily_balance_basis: loan.daily_balance_basis,
    security_note: loan.security_note,
    bank_account: loan.bank_account?.id ?? null,
  };
}

/** The editor's values as the API takes them (empty text → null). */
export function inputOf(values: LoanValues): LoanInput {
  const text = (value: string) => (value.trim() ? value.trim().replace(/[\s,]/g, "") : null);
  const whole = (value: string) => (value.trim() ? Number.parseInt(value, 10) : null);
  return {
    type: values.type,
    direction: values.direction,
    contact: values.contact,
    reference: values.reference.trim(),
    principal: text(values.principal),
    nominal_annual_rate: values.rate.trim() || "0",
    term_months: whole(values.term_months),
    payment_frequency: values.payment_frequency,
    first_payment_date: values.first_payment_date || null,
    disbursement_date: values.disbursement_date || null,
    compounding: values.compounding,
    payment_type: values.payment_type,
    payment_amount: values.payment_type === "custom" ? text(values.payment_amount) : null,
    rate_type: values.rate_type,
    amortisation_months: whole(values.amortisation_months),
    balloon_amount: text(values.balloon_amount),
    currency: values.currency.trim().toUpperCase() || "CAD",
    rate_change_basis: values.rate_change_basis,
    roll_to_business_day: values.roll_to_business_day,
    is_revolving: values.is_revolving,
    daily_balance_basis: values.daily_balance_basis,
    security_note: values.security_note,
    bank_account: values.bank_account,
  };
}

/** Field errors of a refusal: `{field: [message]}` (400) or `{code, detail}` (409). */
export function fieldErrors(body: LoanRefusal | null): Record<string, string> {
  if (!body) return {};
  const out: Record<string, string> = {};
  if (typeof body.detail === "string" && body.code) out._form = body.detail;
  for (const [field, value] of Object.entries(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") out[field] = value[0];
  }
  if (out.nominal_annual_rate) out.rate = out.nominal_annual_rate;
  return out;
}

/** The inline checks shown while typing (the server checks everything again). */
export function inlineChecks(values: LoanValues): Record<string, "amount" | "first" | "balloon"> {
  const out: Record<string, "amount" | "first" | "balloon"> = {};
  const amount = Number(values.principal.replace(/[\s,]/g, ""));
  if (values.principal.trim() && !(amount > 0)) out.principal = "amount";
  if (
    values.disbursement_date &&
    values.first_payment_date &&
    values.first_payment_date < values.disbursement_date
  )
    out.first_payment_date = "first";
  const balloon = Number(values.balloon_amount.replace(/[\s,]/g, ""));
  if (values.balloon_amount.trim() && amount > 0 && balloon >= amount)
    out.balloon_amount = "balloon";
  return out;
}

const PER_YEAR: Record<PaymentFrequency, number> = {
  weekly: 52,
  bi_weekly: 26,
  semi_monthly: 24,
  monthly: 12,
  quarterly: 4,
  annual: 1,
};

/** Payments over the amortization (or term) months, null when not whole. */
export function paymentCount(values: LoanValues): number | null {
  const months = Number.parseInt(values.amortisation_months || values.term_months, 10);
  if (!(months > 0)) return null;
  const total = months * PER_YEAR[values.payment_frequency];
  return total % 12 === 0 ? total / 12 : null;
}

function FieldBox({
  label,
  htmlFor,
  error,
  hint,
  children,
  wide,
}: {
  label: string;
  htmlFor: string;
  error?: string;
  hint?: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className={`flex flex-col gap-1 ${wide ? "md:col-span-2" : ""}`}>
      <label htmlFor={htmlFor} className="text-sm font-semibold text-fg">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${htmlFor}-hint`} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${htmlFor}-error`} className="text-sm text-fg-danger" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

const SELECT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

export function LoanAccountsCard({ preview }: { preview: LoanAccountPreview }) {
  const fm = useFormatMessage();
  return (
    <section
      aria-labelledby="loan-account-preview"
      className="rounded-md bg-tone-note p-4"
      data-account-preview=""
    >
      <h2 id="loan-account-preview" className="text-base font-semibold text-fg">
        {fm(lem.accountsTitle)}
      </h2>
      <p className="text-sm text-fg">
        {fm(preview.needs_confirmation ? lem.accountsCreate : lem.accountsExisting)}
      </p>
      <ul className="mt-2 flex flex-col gap-1">
        {preview.accounts.map((account) => (
          <li
            key={`${account.role}-${account.code}`}
            className="flex flex-wrap items-center gap-2 text-sm text-fg"
          >
            <span className="text-fg-muted">{fm(lem.accountRole, { role: account.role })}</span>
            <span className="font-semibold">
              {fm(lem.accountRow, { code: account.code, name: account.name })}
            </span>
            {account.parent_code ? (
              <span className="text-fg-muted">
                {fm(lem.accountUnder, { code: account.parent_code })}
              </span>
            ) : null}
            {account.action === "create" ? (
              <Badge tone="accent">{fm(lem.accountNew, { gifi: account.gifi })}</Badge>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export interface LoanEditorProps {
  org: string;
  /** An existing loan; empty for a new one. */
  id?: string;
  /** Open in existing-loan mode (`?existing=1`). */
  existing?: boolean;
  /** Given by a page that shows the title itself, above its tabs: told the loan when it is loaded
   * and after each save. */
  onLoan?: (loan: Loan) => void;
  /** FN-02's live schedule preview (payment, total interest, payoff date) for these values. */
  schedulePreview?: (input: LoanInput) => ReactNode;
  navigate?: (href: string) => void;
}

/** The name of a loan and the way back to the list. */
export function LoanHeader({ org, title }: Readonly<{ org: string; title: string }>) {
  const fm = useFormatMessage();
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="page-title">{title}</h1>
      <Link href={`/o/${org}/finance/loans`} className="text-sm text-fg-link underline">
        {fm(lem.backToList)}
      </Link>
    </div>
  );
}

export function LoanEditor({
  org,
  id,
  existing = false,
  onLoan,
  schedulePreview,
  navigate = (href) => window.location.assign(href),
}: Readonly<LoanEditorProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const formLabels = useFormLabels();
  const [loan, setLoan] = useState<Loan | null>(null);
  const [values, setValues] = useState<LoanValues>(EMPTY_LOAN);
  const [initial, setInitial] = useState<LoanValues>(EMPTY_LOAN);
  const [isExisting, setIsExisting] = useState(existing);
  const [opening, setOpening] = useState<OpeningValues>(EMPTY_OPENING);
  const [loading, setLoading] = useState(Boolean(id));
  const [failed, setFailed] = useState(false);
  const [contacts, setContacts] = useState<ContactSummary[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [preview, setPreview] = useState<LoanAccountPreview | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [fee, setFee] = useState({ description: "", amount: "", date: "", treatment: "expense" });
  const dirty = JSON.stringify(values) !== JSON.stringify(initial);
  const guard = useUnsavedChangesGuard(dirty && !busy, navigate);
  const locked = loan?.terms_locked ?? false;

  useEffect(() => {
    void contactsApi
      .list(org, { status: "active" })
      .then((r) => setContacts(r.status === 200 ? r.body.results : []))
      .catch(() => setContacts([]));
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results : []))
      .catch(() => setAccounts([]));
  }, [org]);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    void loansApi.get(org, id).then((result) => {
      setLoading(false);
      if (result.status === 200 && result.body.id) {
        setLoan(result.body);
        setValues(valuesOf(result.body));
        setInitial(valuesOf(result.body));
        setIsExisting(result.body.is_existing);
      } else setFailed(true);
    });
  }, [org, id]);

  useEffect(() => {
    if (loan) onLoan?.(loan);
  }, [loan, onLoan]);

  // The accounts card: refreshed when what names or places the loan account changes.
  const needsAccounts = !loan?.loan_account;
  const previewKey = JSON.stringify([
    values.type,
    values.direction,
    values.contact,
    values.reference,
  ]);
  useEffect(() => {
    if (!needsAccounts) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    const [type, direction, contact, reference] = JSON.parse(previewKey) as [
      LoanType,
      LoanDirection,
      string | null,
      string,
    ];
    const timer = setTimeout(() => {
      void loansApi
        .accountPreview(org, { type, direction, contact, reference })
        .then((r) => !cancelled && setPreview(r.status === 200 ? r.body : null))
        .catch(() => !cancelled && setPreview(null));
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, needsAccounts, previewKey]);

  const set = <K extends keyof LoanValues>(key: K, value: LoanValues[K]) =>
    setValues((current) => ({ ...current, [key]: value }));
  const chooseType = (type: LoanType) =>
    setValues((current) => ({ ...current, type, ...typeDefaults(type) }));

  const contactOptions = useMemo<ComboboxOption[]>(
    () =>
      contacts.map((c) => ({
        value: c.id,
        label: c.display_name,
        description: c.email || undefined,
        keywords: c.legal_name,
      })),
    [contacts],
  );
  const banks = useMemo(() => accounts.filter((a) => a.is_bank), [accounts]);
  const postable = useMemo(() => accounts.filter((a) => !a.has_children), [accounts]);

  const checks = inlineChecks(values);
  const checkText: Record<string, string> = {
    amount: fm(lem.amountRequired),
    first: fm(lem.firstBeforeDisbursement),
    balloon: fm(lem.balloonTooHigh),
  };
  const errorOf = (field: string): string | undefined => {
    const inline = checks[field];
    return errors[field] ?? (inline ? checkText[inline] : undefined);
  };

  const save = useCallback(async () => {
    setBusy(true);
    setNotice("");
    const body: LoanInput = inputOf(values);
    if (needsAccounts) body.provision_accounts = true;
    if (locked) {
      // Terms are fixed: only what an active loan may still change.
      for (const key of Object.keys(body) as (keyof LoanInput)[]) {
        if (!["security_note", "bank_account", "reference"].includes(key)) delete body[key];
      }
    }
    const result = loan
      ? await loansApi.update(org, loan.id, body)
      : await loansApi.create(org, body);
    if (!((result.status === 200 || result.status === 201) && result.body.id)) {
      setBusy(false);
      setErrors({ _form: fm(lem.failed), ...fieldErrors(result.body) });
      return;
    }
    let saved = result.body;
    let problem = "";
    if (isExisting && !saved.is_existing && opening.balance.trim()) {
      const opened = await loansApi.opening(org, saved.id, {
        balance: opening.balance.replace(/[\s,]/g, ""),
        as_of: opening.as_of,
        next_payment_date: opening.next_payment_date || null,
        remaining_payments: opening.remaining_payments
          ? Number.parseInt(opening.remaining_payments, 10)
          : null,
        offset_account: opening.offset_account,
      });
      if (opened.status === 200 && opened.body.id) saved = opened.body;
      else {
        const detail =
          (opened.body as LoanRefusal | null)?.detail ??
          Object.values(fieldErrors(opened.body as LoanRefusal))[0] ??
          "";
        problem = fm(lem.openingFailed, { detail });
      }
    }
    setBusy(false);
    setLoan(saved);
    const next = valuesOf(saved);
    setValues(next);
    setInitial(next);
    setErrors(problem ? { _form: problem } : {});
    setNotice(fm(lem.saved));
    if (!loan && !problem) navigate(loanUrl(org, saved.id));
  }, [values, needsAccounts, locked, loan, org, fm, isExisting, opening, navigate]);

  const cancel = useCallback(() => {
    if (loan) {
      setValues(initial);
      setErrors({});
    } else navigate(`/o/${org}/finance/loans`);
  }, [loan, initial, navigate, org]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        if (!busy) void save();
      } else if (event.key === "Escape" && !guard.pending) {
        const target = event.target as HTMLElement | null;
        if (target?.closest('[role="listbox"], [role="dialog"]')) return;
        cancel();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [save, cancel, busy, guard.pending]);

  const addFee = async () => {
    if (!loan) return;
    const result = await loansApi.addEvent(org, loan.id, {
      kind: "fee",
      description: fee.description,
      amount: fee.amount.replace(/[\s,]/g, "") || null,
      date: fee.date,
      treatment: fee.treatment,
    });
    if (result.status === 201) {
      const fresh = await loansApi.get(org, loan.id);
      if (fresh.status === 200) setLoan(fresh.body);
      setFee({ description: "", amount: "", date: "", treatment: "expense" });
      setErrors((current) => ({ ...current, fee: "" }));
    } else {
      const found = fieldErrors(result.body);
      setErrors((current) => ({ ...current, fee: Object.values(found)[0] ?? "" }));
    }
  };

  if (loading) return <Skeleton className="h-96" />;
  if (failed)
    return (
      <ErrorState
        title={fm(lem.loadFailed)}
        retryLabel={fm(lem.retry)}
        onRetry={() => window.location.reload()}
      />
    );

  const fid = (name: string) => `${ids}-${name}`;
  const described = (name: string, hint = false) =>
    [hint ? `${fid(name)}-hint` : "", errorOf(name) ? `${fid(name)}-error` : ""]
      .filter(Boolean)
      .join(" ") || undefined;
  const count = paymentCount(values);
  const quickReady =
    Number(values.principal.replace(/[\s,]/g, "")) > 0 &&
    values.rate.trim() !== "" &&
    (values.is_revolving || (count !== null && values.first_payment_date !== ""));
  const input = (
    name: keyof LoanValues,
    label: string,
    options: {
      hint?: string;
      type?: string;
      inputMode?: "decimal" | "numeric";
      wide?: boolean;
    } = {},
  ) => (
    <FieldBox
      label={label}
      htmlFor={fid(name)}
      error={errorOf(name === "rate" ? "rate" : name)}
      hint={options.hint}
      wide={options.wide}
    >
      <Input
        id={fid(name)}
        type={options.type ?? "text"}
        inputMode={options.inputMode}
        value={String(values[name] ?? "")}
        disabled={locked}
        aria-invalid={errorOf(name) ? true : undefined}
        aria-describedby={described(name, Boolean(options.hint))}
        onChange={(e) => set(name, e.target.value as never)}
      />
    </FieldBox>
  );

  return (
    <form
      className="flex max-w-5xl flex-col gap-5"
      data-loan-editor=""
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      {onLoan ? null : (
        <LoanHeader
          org={org}
          title={loan ? loan.label : fm(isExisting ? lem.newExistingTitle : lem.newTitle)}
        />
      )}
      {locked && loan ? (
        <p className="rounded-md bg-surface-muted p-3 text-sm text-fg" data-terms-locked="">
          {fm(lem.termsLocked, {
            status: fm(loanLabels.status, { status: loan.status }).toLowerCase(),
          })}
        </p>
      ) : null}
      {errors._form ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
        >
          {errors._form}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}

      <fieldset className="flex flex-col gap-2" data-type-cards="" disabled={locked}>
        <legend className="text-base font-semibold text-fg">{fm(lem.kind)}</legend>
        <RadioGroup
          aria-label={fm(lem.kind)}
          className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4"
          options={LOAN_TYPES.map((type) => ({
            value: type,
            label: fm(loanLabels.type, { type }),
            description: fm(lem.typeHelp, { type }),
          }))}
          value={values.type}
          invalid={Boolean(errors.type)}
          onValueChange={(value) => chooseType(value as LoanType)}
        />
      </fieldset>

      <section aria-labelledby={fid("paper")} className="rounded-md border border-border p-4">
        <h2 id={fid("paper")} className="text-base font-semibold text-fg">
          {fm(lem.paper)}
        </h2>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <fieldset className="flex flex-col gap-2" disabled={locked}>
            <legend className="text-sm font-semibold text-fg">{fm(lem.direction)}</legend>
            <RadioGroup
              aria-label={fm(lem.direction)}
              options={[
                { value: "borrowed", label: fm(lem.borrowed) },
                { value: "lent", label: fm(lem.lent) },
              ]}
              value={values.direction}
              onValueChange={(value) => set("direction", value as LoanDirection)}
            />
          </fieldset>
          <FieldBox
            label={fm(lem.lender, { direction: values.direction })}
            htmlFor={fid("contact")}
            error={errorOf("contact")}
          >
            <Combobox
              id={fid("contact")}
              options={contactOptions}
              value={values.contact}
              onChange={(value) => set("contact", value)}
              emptyMessage={fm(lem.noContacts)}
              placeholder={fm(lem.contactSearch)}
              disabled={locked}
              invalid={Boolean(errorOf("contact"))}
            />
          </FieldBox>
          {input("reference", fm(lem.reference))}
          <div />
          {input("principal", fm(values.is_revolving ? lem.limit : lem.amount), {
            inputMode: "decimal",
          })}
          {input("rate", fm(lem.rate), { hint: fm(lem.rateHint), inputMode: "decimal" })}
          {values.is_revolving
            ? null
            : input("term_months", fm(lem.term), { inputMode: "numeric" })}
          <FieldBox
            label={fm(lem.frequency)}
            htmlFor={fid("payment_frequency")}
            error={errorOf("payment_frequency")}
          >
            <select
              id={fid("payment_frequency")}
              className={SELECT}
              value={values.payment_frequency}
              disabled={locked}
              onChange={(e) => set("payment_frequency", e.target.value as PaymentFrequency)}
            >
              {FREQUENCIES.map((frequency) => (
                <option key={frequency} value={frequency}>
                  {fm(loanLabels.frequency, { frequency })}
                </option>
              ))}
            </select>
          </FieldBox>
          {input("first_payment_date", fm(lem.firstPayment), { type: "date" })}
        </div>
      </section>

      <section
        aria-labelledby={fid("summary")}
        className="rounded-md border border-border-strong p-4"
        data-schedule-summary=""
      >
        <h2 id={fid("summary")} className="text-base font-semibold text-fg">
          {fm(lem.summaryTitle)}
        </h2>
        {values.is_revolving ? (
          <p className="text-sm text-fg">{fm(lem.summaryRevolving)}</p>
        ) : quickReady && count !== null ? (
          <>
            <p className="text-sm text-fg" data-payment-count="">
              {fm(lem.summaryCount, {
                count,
                frequency: fm(loanLabels.frequency, { frequency: values.payment_frequency }),
              })}
            </p>
            <p className="text-sm text-fg">
              {fm(lem.summaryFirst, { date: formatDate(values.first_payment_date, { locale }) })}
            </p>
            {schedulePreview ? schedulePreview(inputOf(values)) : null}
          </>
        ) : (
          <p className="text-sm text-fg-muted">{fm(lem.summaryPending)}</p>
        )}
      </section>

      <details className="rounded-md border border-border p-4" data-section="more-terms">
        <summary className="cursor-pointer text-base font-semibold text-fg">
          {fm(lem.moreTerms)}
        </summary>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {input("disbursement_date", fm(lem.disbursementDate), {
            type: "date",
            hint: fm(lem.disbursementHint),
          })}
          <FieldBox
            label={fm(lem.compounding)}
            htmlFor={fid("compounding")}
            error={errorOf("compounding")}
            hint={fm(lem.compoundingHint)}
          >
            <select
              id={fid("compounding")}
              className={SELECT}
              value={values.compounding}
              disabled={locked}
              aria-describedby={described("compounding", true)}
              onChange={(e) => set("compounding", e.target.value as Compounding)}
            >
              {COMPOUNDINGS.map((compounding) => (
                <option key={compounding} value={compounding}>
                  {fm(loanLabels.compounding, { compounding })}
                </option>
              ))}
            </select>
          </FieldBox>
          <FieldBox
            label={fm(lem.paymentType)}
            htmlFor={fid("payment_type")}
            error={errorOf("payment_type")}
          >
            <select
              id={fid("payment_type")}
              className={SELECT}
              value={values.payment_type}
              disabled={locked}
              onChange={(e) => set("payment_type", e.target.value as PaymentType)}
            >
              {PAYMENT_TYPES.map((type) => (
                <option key={type} value={type}>
                  {fm(loanLabels.paymentType, { type })}
                </option>
              ))}
            </select>
          </FieldBox>
          {values.payment_type === "custom"
            ? input("payment_amount", fm(lem.paymentAmount), { inputMode: "decimal" })
            : null}
          <FieldBox
            label={fm(lem.rateType)}
            htmlFor={fid("rate_type")}
            error={errorOf("rate_type")}
          >
            <select
              id={fid("rate_type")}
              className={SELECT}
              value={values.rate_type}
              disabled={locked}
              onChange={(e) => set("rate_type", e.target.value as "fixed" | "variable")}
            >
              {(["fixed", "variable"] as const).map((type) => (
                <option key={type} value={type}>
                  {fm(lem.rateTypeOption, { type })}
                </option>
              ))}
            </select>
          </FieldBox>
          {input("amortisation_months", fm(lem.amortisation), {
            inputMode: "numeric",
            hint: fm(lem.amortisationHint),
          })}
          {input("balloon_amount", fm(lem.balloon), { inputMode: "decimal" })}
          {input("currency", fm(lem.currency))}
          <FieldBox
            label={fm(lem.rateChange)}
            htmlFor={fid("rate_change_basis")}
            error={errorOf("rate_change_basis")}
          >
            <select
              id={fid("rate_change_basis")}
              className={SELECT}
              value={values.rate_change_basis}
              disabled={locked}
              onChange={(e) => set("rate_change_basis", e.target.value as RateChangeBasis)}
            >
              {(["next_period", "split_by_days"] as const).map((basis) => (
                <option key={basis} value={basis}>
                  {fm(lem.rateChangeOption, { basis })}
                </option>
              ))}
            </select>
          </FieldBox>
          <div className="flex flex-col gap-2 md:col-span-3">
            <Checkbox
              label={fm(lem.rollBusinessDay)}
              checked={values.roll_to_business_day}
              disabled={locked}
              onCheckedChange={(checked) => set("roll_to_business_day", checked === true)}
            />
            <Checkbox
              label={fm(lem.revolving)}
              checked={values.is_revolving}
              disabled={locked}
              onCheckedChange={(checked) => set("is_revolving", checked === true)}
            />
            <Checkbox
              label={fm(lem.dailyBasis)}
              checked={values.daily_balance_basis}
              disabled={locked}
              onCheckedChange={(checked) => set("daily_balance_basis", checked === true)}
            />
          </div>
          <FieldBox label={fm(lem.security)} htmlFor={fid("security_note")} wide>
            <textarea
              id={fid("security_note")}
              value={values.security_note}
              rows={2}
              onChange={(e) => set("security_note", e.target.value)}
              className="rounded-md border border-border bg-surface p-2 text-sm text-fg"
            />
          </FieldBox>
          <FieldBox
            label={fm(lem.asset)}
            htmlFor={fid("asset")}
            hint={loan?.assets_available ? undefined : fm(lem.assetUnavailable)}
          >
            <select
              id={fid("asset")}
              className={SELECT}
              disabled={!loan?.assets_available}
              aria-describedby={`${fid("asset")}-hint`}
              value=""
              onChange={() => undefined}
            >
              <option value="">{loan?.financed_asset?.label ?? fm(lem.assetNone)}</option>
            </select>
          </FieldBox>
        </div>
        <section aria-labelledby={fid("fees")} className="mt-4 flex flex-col gap-2">
          <h3 id={fid("fees")} className="text-sm font-semibold text-fg">
            {fm(lem.fees)}
          </h3>
          {loan ? (
            <>
              <ul className="flex flex-col gap-1 text-sm text-fg" data-fees="">
                {loan.fees.map((f) => (
                  <li key={f.id}>
                    {fm(lem.feeRow, {
                      description: f.description,
                      amount: formatMoney(f.amount, { locale, currency: loan.currency }),
                      date: formatDate(f.date, { locale }),
                      treatment: fm(lem.feeTreatmentOption, { treatment: f.treatment }),
                    })}
                  </li>
                ))}
              </ul>
              <div className="grid gap-2 md:grid-cols-5">
                <Input
                  aria-label={fm(lem.feeDescription)}
                  value={fee.description}
                  onChange={(e) => setFee({ ...fee, description: e.target.value })}
                />
                <Input
                  aria-label={fm(lem.feeAmount)}
                  inputMode="decimal"
                  value={fee.amount}
                  onChange={(e) => setFee({ ...fee, amount: e.target.value })}
                />
                <Input
                  aria-label={fm(lem.feeDate)}
                  type="date"
                  value={fee.date}
                  onChange={(e) => setFee({ ...fee, date: e.target.value })}
                />
                <select
                  aria-label={fm(lem.feeTreatment)}
                  className={SELECT}
                  value={fee.treatment}
                  onChange={(e) => setFee({ ...fee, treatment: e.target.value })}
                >
                  {(["capitalise", "expense"] as const).map((treatment) => (
                    <option key={treatment} value={treatment}>
                      {fm(lem.feeTreatmentOption, { treatment })}
                    </option>
                  ))}
                </select>
                <Button type="button" onClick={() => void addFee()}>
                  {fm(lem.addFee)}
                </Button>
              </div>
              {errors.fee ? (
                <p className="text-sm text-fg-danger" role="alert">
                  {errors.fee}
                </p>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-fg-muted">{fm(lem.feesAfterSave)}</p>
          )}
        </section>
      </details>

      {!loan || !loan.is_existing ? (
        <section className="rounded-md border border-border p-4" data-existing-loan="">
          <Checkbox
            label={fm(lem.existingToggle)}
            checked={isExisting}
            disabled={Boolean(loan && loan.status !== "draft")}
            onCheckedChange={(checked) => setIsExisting(checked === true)}
          />
          {isExisting ? (
            <div className="mt-4 grid gap-4 md:grid-cols-3">
              <h2 className="text-base font-semibold text-fg md:col-span-3">
                {fm(lem.whereItStands)}
              </h2>
              {(
                [
                  ["balance", fm(lem.balanceOwed), "text"],
                  ["as_of", fm(lem.asOf), "date"],
                  ["next_payment_date", fm(lem.nextPayment), "date"],
                  ["remaining_payments", fm(lem.paymentsLeft), "text"],
                ] as const
              ).map(([name, label, type]) => (
                <FieldBox key={name} label={label} htmlFor={fid(`opening-${name}`)}>
                  <Input
                    id={fid(`opening-${name}`)}
                    type={type}
                    inputMode={type === "text" ? "decimal" : undefined}
                    value={opening[name]}
                    onChange={(e) => setOpening({ ...opening, [name]: e.target.value })}
                  />
                </FieldBox>
              ))}
              <FieldBox
                label={fm(lem.offsetAccount)}
                htmlFor={fid("offset")}
                hint={fm(lem.offsetHint)}
                wide
              >
                <select
                  id={fid("offset")}
                  className={SELECT}
                  value={opening.offset_account ?? ""}
                  aria-describedby={`${fid("offset")}-hint`}
                  onChange={(e) =>
                    setOpening({ ...opening, offset_account: e.target.value || null })
                  }
                >
                  <option value="">{fm(lem.noOffset)}</option>
                  {postable.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.code} {a.name}
                    </option>
                  ))}
                </select>
              </FieldBox>
            </div>
          ) : null}
        </section>
      ) : null}

      {preview && needsAccounts ? <LoanAccountsCard preview={preview} /> : null}
      <FieldBox
        label={fm(lem.bankAccount)}
        htmlFor={fid("bank_account")}
        error={errorOf("bank_account")}
      >
        <select
          id={fid("bank_account")}
          className={SELECT}
          value={values.bank_account ?? ""}
          onChange={(e) => set("bank_account", e.target.value || null)}
        >
          <option value="">{fm(lem.noBank)}</option>
          {banks.map((a) => (
            <option key={a.id} value={a.id}>
              {a.code} {a.name}
            </option>
          ))}
        </select>
      </FieldBox>

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" disabled={busy} aria-keyshortcuts="Control+Enter">
          {busy ? fm(lem.saving) : fm(lem.save)}
        </Button>
        <Button type="button" onClick={cancel} disabled={busy} aria-keyshortcuts="Escape">
          {fm(lem.cancel)}
        </Button>
        <span className="text-xs text-fg-muted">{fm(lem.keyboardHint)}</span>
      </div>
      <UnsavedChangesDialog guard={guard} labels={formLabels} />
    </form>
  );
}
