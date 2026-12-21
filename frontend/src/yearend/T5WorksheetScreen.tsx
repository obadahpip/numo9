"use client";

/**
 * T5 worksheet (N-08-T11) at `/o/:org/payroll/year-end/t5`: the dividends and interest the
 * organisation paid in a tax year — from the flagged ledger accounts (Refresh from the ledger) or
 * entered here — each with its recipient (chosen per row), totals by income, the problems that
 * block the T5 slips (red "Fix", icon + word), the recipients with their masked SIN / BN and an
 * add-recipient form (SIN / BN are sent once and never shown again in full), and the flagged
 * accounts. Slips are built from the worksheet in N-08-T12.
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  RECIPIENT_TYPES,
  T5_KINDS,
  t5Api,
  type AccountOption,
  type RecipientRef,
  type RecipientType,
  type Refusal,
  type T5Kind,
  type Worksheet,
} from "./t5Api";
import { t5m } from "./t5Messages";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const CARD = "flex flex-col gap-3 rounded-lg border border-border bg-surface p-6";
/** Icon beside the word of a blocking problem (never colour alone). */
const FIX_ICON = "✕";
/** Separator between two facts on one line. */
const SEP = " \u00b7 ";

const KIND_MESSAGE = {
  eligible_dividend: t5m.kind_eligible_dividend,
  other_dividend: t5m.kind_other_dividend,
  interest: t5m.kind_interest,
} as const;
const TYPE_MESSAGE = {
  "1": t5m.type_1,
  "2": t5m.type_2,
  "3": t5m.type_3,
  "4": t5m.type_4,
  "5": t5m.type_5,
} as const;
const PERSON_TYPES = new Set<RecipientType>(["1", "2"]);

interface Props {
  org: string;
  /** The tax year shown first (default: last year). */
  year?: number;
}

function firstError(refusal: Refusal | null): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [field, messages] of Object.entries(refusal?.errors ?? {})) {
    if (messages?.[0]) found[field] = messages[0];
  }
  return found;
}

export function T5WorksheetScreen({ org, year: initialYear }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [year, setYear] = useState(initialYear ?? new Date().getFullYear() - 1);
  const [sheet, setSheet] = useState<Worksheet | null>(null);
  const [recipients, setRecipients] = useState<RecipientRef[]>([]);
  const [accounts, setAccounts] = useState<AccountOption[]>([]);
  const [failed, setFailed] = useState("");
  const [status, setStatus] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [payment, setPayment] = useState({
    date: "",
    kind: "eligible_dividend" as T5Kind,
    amount: "",
    recipient: "",
    description: "",
  });
  const [person, setPerson] = useState({
    recipient_type: "1" as RecipientType,
    last_name: "",
    first_name: "",
    second_holder: "",
    business_name: "",
    sin: "",
    bn: "",
  });
  const [flag, setFlag] = useState({ account: "", kind: "eligible_dividend" as T5Kind });

  const money = (value: string) =>
    new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(Number(value));
  const day = (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" }).format(
      new Date(`${value}T00:00:00Z`),
    );

  const load = useCallback(async () => {
    const [w, r] = await Promise.all([t5Api.worksheet(org, year), t5Api.recipients(org)]);
    if (w.status !== 200 || r.status !== 200) {
      setFailed(fm(t5m.unavailable));
      return;
    }
    setFailed("");
    setSheet(w.body);
    setRecipients(r.body.results);
  }, [org, year, fm]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void t5Api.accounts(org).then((r) => {
      if (r.status === 200) setAccounts(r.body.results);
    });
  }, [org]);

  const after = async (ok: boolean, refusal: Refusal | null) => {
    if (ok) {
      setErrors({});
      setStatus(fm(t5m.saved));
      await load();
      return true;
    }
    setErrors(firstError(refusal));
    setStatus(refusal?.detail || fm(t5m.failed));
    return false;
  };

  const refresh = async () => {
    const r = await t5Api.refresh(org, year);
    if (r.status === 200 && r.body.refreshed) {
      setSheet(r.body);
      setStatus(
        fm(t5m.refreshed, { added: r.body.refreshed.added, removed: r.body.refreshed.removed }),
      );
    }
  };

  const addPayment = async (e: FormEvent) => {
    e.preventDefault();
    const r = await t5Api.addPayment(org, year, {
      ...payment,
      recipient: payment.recipient || null,
    });
    if (await after(r.status === 201, r.body as Refusal | null))
      setPayment({ ...payment, date: "", amount: "", description: "" });
  };

  const addRecipient = async (e: FormEvent) => {
    e.preventDefault();
    const isPerson = PERSON_TYPES.has(person.recipient_type);
    const body = isPerson
      ? {
          recipient_type: person.recipient_type,
          last_name: person.last_name,
          first_name: person.first_name,
          second_holder: person.second_holder,
          sin: person.sin,
        }
      : {
          recipient_type: person.recipient_type,
          business_name: person.business_name,
          bn: person.bn,
        };
    const r = await t5Api.addRecipient(org, body);
    if (await after(r.status === 201, r.body as Refusal | null))
      setPerson({
        ...person,
        last_name: "",
        first_name: "",
        second_holder: "",
        business_name: "",
        sin: "",
        bn: "",
      });
  };

  const addFlag = async (e: FormEvent) => {
    e.preventDefault();
    const r = await t5Api.flagAccount(org, flag.account, flag.kind);
    if (await after(r.status === 201, r.body as Refusal | null)) setFlag({ ...flag, account: "" });
  };

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {failed}
      </p>
    );
  }
  if (!sheet) return null;

  const isPerson = PERSON_TYPES.has(person.recipient_type);
  const years = [0, 1, 2, 3].map((n) => new Date().getFullYear() - n);
  if (!years.includes(year)) years.push(year);

  const field = (name: string, label: string, input: React.ReactNode, hint?: string) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={`${ids}-${name}`} className="text-sm font-semibold text-fg">
        {label}
      </label>
      {input}
      {hint ? (
        <p id={`${ids}-${name}-hint`} className="text-sm text-fg-muted">
          {hint}
        </p>
      ) : null}
      {errors[name] ? (
        <p id={`${ids}-${name}-error`} className="text-sm text-fg-danger">
          {errors[name]}
        </p>
      ) : null}
    </div>
  );
  const described = (name: string, hint = false) =>
    [errors[name] ? `${ids}-${name}-error` : "", hint ? `${ids}-${name}-hint` : ""]
      .filter(Boolean)
      .join(" ") || undefined;

  return (
    <div className="flex flex-col gap-6 p-6" data-t5-worksheet="">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-3xl flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            {fm(t5m.title, { year })}
          </h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(t5m.intro)}</p>
        </div>
        <div className="flex items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-year`} className="text-sm font-semibold text-fg">
              {fm(t5m.taxYear)}
            </label>
            <select
              id={`${ids}-year`}
              className={FIELD}
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>
          <Button variant="primary" onClick={() => void refresh()}>
            {fm(t5m.refresh)}
          </Button>
        </div>
      </div>

      {status ? (
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
      ) : null}

      {sheet.problems.length ? (
        <section aria-labelledby={`${ids}-problems`} className={CARD} data-t5-problems="">
          <h2 id={`${ids}-problems`} className="text-lg font-semibold text-fg">
            {fm(t5m.problems)}
          </h2>
          <ul className="flex flex-col gap-2">
            {sheet.problems.map((p) => (
              <li
                key={`${p.code}-${p.payment ?? p.recipient}`}
                className="flex items-start gap-3 text-sm text-fg"
              >
                <span className="rounded-full border border-border px-2 py-0.5 text-xs font-semibold text-fg-danger">
                  <span aria-hidden="true">{FIX_ICON} </span>
                  {fm(t5m.fix)}
                </span>
                <span>{p.message}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-labelledby={`${ids}-payments`} className={CARD}>
        <h2 id={`${ids}-payments`} className="text-lg font-semibold text-fg">
          {fm(t5m.payments)}
        </h2>
        {sheet.payments.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(t5m.noPayments)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-fg-muted">
                  <th scope="col" className="py-2 pr-3">
                    {fm(t5m.date)}
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    {fm(t5m.recipient)}
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    {fm(t5m.income)}
                  </th>
                  <th scope="col" className="py-2 pr-3 text-right">
                    {fm(t5m.amount)}
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    {fm(t5m.source)}
                  </th>
                  <th scope="col" className="py-2">
                    <span className="sr-only">{fm(t5m.remove)}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {sheet.payments.map((p) => (
                  <tr key={p.id} className="border-b border-border" data-payment={p.id}>
                    <td className="py-2 pr-3">{day(p.date)}</td>
                    <td className="py-2 pr-3">
                      <select
                        className={FIELD}
                        aria-label={fm(t5m.recipientFor, {
                          amount: money(p.amount),
                          date: day(p.date),
                        })}
                        value={p.recipient?.id ?? ""}
                        onChange={(e) =>
                          void t5Api
                            .setRecipient(org, year, p.id, e.target.value || null)
                            .then((r) => after(r.status === 200, r.body as Refusal | null))
                        }
                      >
                        <option value="">{fm(t5m.chooseRecipient)}</option>
                        {recipients.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-2 pr-3">{fm(KIND_MESSAGE[p.kind])}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{money(p.amount)}</td>
                    <td className="py-2 pr-3">
                      {p.source === "ledger"
                        ? fm(t5m.ledgerSource, { number: p.journal?.number ?? "" })
                        : fm(t5m.manualSource)}
                    </td>
                    <td className="py-2">
                      {p.source === "manual" ? (
                        <Button
                          variant="secondary"
                          aria-label={fm(t5m.removePayment, {
                            amount: money(p.amount),
                            date: day(p.date),
                          })}
                          onClick={() =>
                            void t5Api
                              .deletePayment(org, year, p.id)
                              .then((r) => after(r.status === 204, r.body as Refusal | null))
                          }
                        >
                          {fm(t5m.remove)}
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <dl className="flex flex-wrap gap-6 text-sm" data-t5-totals="">
          {T5_KINDS.filter((k) => sheet.totals[k]).map((k) => (
            <div key={k} className="flex flex-col">
              <dt className="text-fg-muted">{fm(KIND_MESSAGE[k])}</dt>
              <dd className="font-semibold tabular-nums text-fg">
                {money(sheet.totals[k] ?? "0")}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          aria-labelledby={`${ids}-add-payment`}
          className={CARD}
          onSubmit={(e) => void addPayment(e)}
        >
          <h2 id={`${ids}-add-payment`} className="text-lg font-semibold text-fg">
            {fm(t5m.addPayment)}
          </h2>
          {field(
            "date",
            fm(t5m.date),
            <input
              id={`${ids}-date`}
              type="date"
              className={FIELD}
              value={payment.date}
              required
              aria-invalid={errors.date ? true : undefined}
              aria-describedby={described("date")}
              onChange={(e) => setPayment({ ...payment, date: e.target.value })}
            />,
          )}
          {field(
            "kind",
            fm(t5m.income),
            <select
              id={`${ids}-kind`}
              className={FIELD}
              value={payment.kind}
              onChange={(e) => setPayment({ ...payment, kind: e.target.value as T5Kind })}
            >
              {T5_KINDS.map((k) => (
                <option key={k} value={k}>
                  {fm(KIND_MESSAGE[k])}
                </option>
              ))}
            </select>,
          )}
          {field(
            "amount",
            fm(t5m.amount),
            <input
              id={`${ids}-amount`}
              inputMode="decimal"
              className={FIELD}
              value={payment.amount}
              required
              aria-invalid={errors.amount ? true : undefined}
              aria-describedby={described("amount")}
              onChange={(e) => setPayment({ ...payment, amount: e.target.value })}
            />,
          )}
          {field(
            "recipient",
            fm(t5m.recipient),
            <select
              id={`${ids}-recipient`}
              className={FIELD}
              value={payment.recipient}
              onChange={(e) => setPayment({ ...payment, recipient: e.target.value })}
            >
              <option value="">{fm(t5m.chooseRecipient)}</option>
              {recipients.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>,
          )}
          {field(
            "description",
            fm(t5m.description),
            <input
              id={`${ids}-description`}
              className={FIELD}
              value={payment.description}
              maxLength={200}
              onChange={(e) => setPayment({ ...payment, description: e.target.value })}
            />,
          )}
          <div className="flex justify-end">
            <Button variant="primary" type="submit">
              {fm(t5m.add)}
            </Button>
          </div>
        </form>

        <section aria-labelledby={`${ids}-recipients`} className={CARD}>
          <h2 id={`${ids}-recipients`} className="text-lg font-semibold text-fg">
            {fm(t5m.recipients)}
          </h2>
          {recipients.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(t5m.noRecipients)}</p>
          ) : (
            <ul className="flex flex-col gap-1 text-sm" data-t5-recipients="">
              {recipients.map((r) => (
                <li key={r.id} className="flex flex-wrap justify-between gap-2">
                  <span className="font-semibold text-fg">{r.name}</span>
                  <span className="text-fg-muted">
                    {fm(TYPE_MESSAGE[r.recipient_type])}
                    {SEP}
                    {r.identifier || fm(t5m.noIdentifier)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <form
            aria-labelledby={`${ids}-add-recipient`}
            className="flex flex-col gap-3 border-t border-border pt-3"
            onSubmit={(e) => void addRecipient(e)}
          >
            <h3 id={`${ids}-add-recipient`} className="text-base font-semibold text-fg">
              {fm(t5m.addRecipient)}
            </h3>
            {field(
              "recipient_type",
              fm(t5m.recipientType),
              <select
                id={`${ids}-recipient_type`}
                className={FIELD}
                value={person.recipient_type}
                onChange={(e) =>
                  setPerson({ ...person, recipient_type: e.target.value as RecipientType })
                }
              >
                {RECIPIENT_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {fm(TYPE_MESSAGE[t])}
                  </option>
                ))}
              </select>,
            )}
            {isPerson ? (
              <>
                {field(
                  "last_name",
                  fm(t5m.lastName),
                  <input
                    id={`${ids}-last_name`}
                    className={FIELD}
                    value={person.last_name}
                    autoComplete="off"
                    aria-invalid={errors.last_name ? true : undefined}
                    aria-describedby={described("last_name")}
                    onChange={(e) => setPerson({ ...person, last_name: e.target.value })}
                  />,
                )}
                {field(
                  "first_name",
                  fm(t5m.firstName),
                  <input
                    id={`${ids}-first_name`}
                    className={FIELD}
                    value={person.first_name}
                    autoComplete="off"
                    onChange={(e) => setPerson({ ...person, first_name: e.target.value })}
                  />,
                )}
                {person.recipient_type === "2"
                  ? field(
                      "second_holder",
                      fm(t5m.secondHolder),
                      <input
                        id={`${ids}-second_holder`}
                        className={FIELD}
                        value={person.second_holder}
                        autoComplete="off"
                        onChange={(e) => setPerson({ ...person, second_holder: e.target.value })}
                      />,
                    )
                  : null}
                {field(
                  "sin",
                  fm(t5m.sin),
                  <input
                    id={`${ids}-sin`}
                    className={FIELD}
                    value={person.sin}
                    inputMode="numeric"
                    autoComplete="off"
                    aria-invalid={errors.sin ? true : undefined}
                    aria-describedby={described("sin", true)}
                    onChange={(e) => setPerson({ ...person, sin: e.target.value })}
                  />,
                  fm(t5m.identifierHint),
                )}
              </>
            ) : (
              <>
                {field(
                  "business_name",
                  fm(t5m.businessName),
                  <input
                    id={`${ids}-business_name`}
                    className={FIELD}
                    value={person.business_name}
                    autoComplete="off"
                    aria-invalid={errors.business_name ? true : undefined}
                    aria-describedby={described("business_name")}
                    onChange={(e) => setPerson({ ...person, business_name: e.target.value })}
                  />,
                )}
                {field(
                  "bn",
                  fm(t5m.bn),
                  <input
                    id={`${ids}-bn`}
                    className={FIELD}
                    value={person.bn}
                    autoComplete="off"
                    aria-invalid={errors.bn ? true : undefined}
                    aria-describedby={described("bn", true)}
                    onChange={(e) => setPerson({ ...person, bn: e.target.value })}
                  />,
                  fm(t5m.identifierHint),
                )}
              </>
            )}
            <div className="flex justify-end">
              <Button variant="primary" type="submit">
                {fm(t5m.add)}
              </Button>
            </div>
          </form>
        </section>
      </div>

      <section aria-labelledby={`${ids}-accounts`} className={CARD}>
        <h2 id={`${ids}-accounts`} className="text-lg font-semibold text-fg">
          {fm(t5m.accounts)}
        </h2>
        <p className="text-sm text-fg-muted">{fm(t5m.accountsHint)}</p>
        {sheet.accounts.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(t5m.noAccounts)}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm" data-t5-accounts="">
            {sheet.accounts.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <span className="font-semibold text-fg">
                    {a.account.code} {a.account.name}
                  </span>
                  <span className="text-fg-muted">
                    {SEP}
                    {fm(KIND_MESSAGE[a.kind])}
                  </span>
                </span>
                <Button
                  variant="secondary"
                  aria-label={fm(t5m.unflag, { account: `${a.account.code} ${a.account.name}` })}
                  onClick={() =>
                    void t5Api
                      .unflagAccount(org, a.id)
                      .then((r) => after(r.status === 204, r.body as Refusal | null))
                  }
                >
                  {fm(t5m.remove)}
                </Button>
              </li>
            ))}
          </ul>
        )}
        <form
          className="flex flex-wrap items-end gap-3"
          aria-label={fm(t5m.flag)}
          onSubmit={(e) => void addFlag(e)}
        >
          {field(
            "account",
            fm(t5m.account),
            <select
              id={`${ids}-account`}
              className={FIELD}
              value={flag.account}
              required
              aria-invalid={errors.account ? true : undefined}
              aria-describedby={described("account")}
              onChange={(e) => setFlag({ ...flag, account: e.target.value })}
            >
              <option value="">{fm(t5m.chooseAccount)}</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.code} {a.name}
                </option>
              ))}
            </select>,
          )}
          {field(
            "flag_kind",
            fm(t5m.income),
            <select
              id={`${ids}-flag_kind`}
              className={FIELD}
              value={flag.kind}
              onChange={(e) => setFlag({ ...flag, kind: e.target.value as T5Kind })}
            >
              {T5_KINDS.map((k) => (
                <option key={k} value={k}>
                  {fm(KIND_MESSAGE[k])}
                </option>
              ))}
            </select>,
          )}
          <Button variant="primary" type="submit">
            {fm(t5m.flag)}
          </Button>
        </form>
      </section>
    </div>
  );
}
