"use client";

/**
 * Assisted route panel (G-09-T30, wireframe G-09.2 marker 5, flow F2) — always available, with
 * or without a provider:
 *
 * - copy buttons for the Business Number, program account, period end, amount and remittance
 *   reference (each says "Copied" in a live region);
 * - the deep link to CRA My Payment / Revenu Québec's online payment, opened in a new tab
 *   (`rel="noopener noreferrer"`, the link says it opens a new tab);
 * - "I've paid — record it": payment date (today by default), confirmation number, the bank
 *   account it left from, amount (the balance by default) → `POST obligations/<id>/record` —
 *   confirmed at once with the same posting as the provider route. The server's duplicate check
 *   (same obligation and amount within 7 days) is shown with "This is another payment" to
 *   confirm.
 */
import { Button, Checkbox, cn, INPUT_BASE, parseMoney } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { firstError, taxPaymentsApi, type ObligationDetail, type PaymentDetail } from "./api";
import { agencyShort, formatDay, formatMoney } from "./format";
import { am } from "./assistedMessages";

const SPACE = " ";

export interface AssistedPanelProps {
  org: string;
  detail: ObligationDetail;
  onRecorded: (payment: PaymentDetail) => void;
  /** Today in the organisation (tests pin it). */
  today?: string;
}

function localToday(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export function AssistedPanel({ org, detail, onRecorded, today }: Readonly<AssistedPanelProps>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const payload = detail.assisted;
  const [copied, setCopied] = useState("");
  const [paidOn, setPaidOn] = useState(today ?? localToday());
  const [number, setNumber] = useState("");
  const [account, setAccount] = useState(
    detail.route.default_source_account?.id ?? detail.bank_accounts[0]?.id ?? "",
  );
  const [amountText, setAmountText] = useState(detail.balance);
  const [duplicate, setDuplicate] = useState("");
  const [another, setAnother] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [recorded, setRecorded] = useState<PaymentDetail | null>(null);

  const rows: { key: string; label: string; value: string }[] = [
    { key: "bn", label: fm(am.businessNumber), value: payload.business_number },
    { key: "account", label: fm(am.programAccount), value: payload.program_account },
    {
      key: "period",
      label: fm(am.periodEnd),
      value: payload.period_end ?? "",
    },
    { key: "amount", label: fm(am.amount), value: payload.amount },
    { key: "reference", label: fm(am.reference), value: payload.reference },
  ].filter((row) => row.value);

  async function copy(label: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(fm(am.copied, { label }));
    } catch {
      setCopied(fm(am.copyFailed, { label }));
    }
  }

  const amount = parseMoney(amountText, { locale: locale.startsWith("fr") ? "fr-CA" : "en-CA" });

  async function record() {
    if (busy) return;
    setBusy(true);
    setError("");
    const answer = await taxPaymentsApi.record(org, detail.id, {
      paid_on: paidOn,
      confirmation_no: number,
      source_account: account || null,
      amount: amount ?? amountText,
      confirm_duplicate: another,
    });
    setBusy(false);
    if (answer.status === 201) {
      const payment = answer.body as PaymentDetail;
      setRecorded(payment);
      onRecorded(payment);
      return;
    }
    const message = firstError(answer.body) ?? fm(am.failed);
    if (message.includes("?") && (answer.body as Record<string, unknown>)?.obligation) {
      setDuplicate(message);
      return;
    }
    setError(message);
  }

  return (
    <section
      aria-labelledby={`${ids}-assisted`}
      className="flex flex-col gap-4 rounded-lg border border-border p-4"
      data-assisted=""
    >
      <h3 id={`${ids}-assisted`} className="font-semibold text-fg">
        {fm(am.title, { agency: agencyShort(detail.agency, locale) })}
      </h3>
      <p className="text-fg-muted">{fm(am.intro, { agency: payload.agency_label })}</p>
      <dl className="grid grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-2">
        {rows.map((row) => (
          <div key={row.key} className="contents">
            <dt className="text-fg-muted">{row.label}</dt>
            <dd className="font-mono tabular-nums">
              {row.key === "period" ? formatDay(locale, row.value) : row.value}
            </dd>
            <dd>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void copy(row.label, row.value)}
                aria-label={fm(am.copyLabel, { label: row.label })}
              >
                {fm(am.copy)}
              </Button>
            </dd>
          </div>
        ))}
      </dl>
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {copied}
      </p>
      <a
        href={payload.link}
        target="_blank"
        rel="noopener noreferrer"
        className="n9-press inline-flex min-h-touch-target items-center self-start rounded-[0.8125rem] bg-surface-accent px-4 font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        data-deep-link=""
      >
        {fm(payload.agency === "rq" ? am.openRq : am.openCra)}
        <span className="sr-only">{fm(am.newTab)}</span>
      </a>
      {recorded ? (
        <p role="status" className="font-medium text-fg-success" data-recorded="">
          {fm(am.recorded, {
            amount: formatMoney(locale, recorded.amount),
            number: recorded.confirmation_no,
          })}
          {SPACE}
          <Link className="underline" href={`/o/${org}/tax/payments/${recorded.id}`}>
            {fm(am.openPayment)}
          </Link>
        </p>
      ) : detail.can.initiate && Number(detail.balance) > 0 ? (
        <form
          aria-labelledby={`${ids}-record`}
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void record();
          }}
        >
          <h4 id={`${ids}-record`} className="font-semibold">
            {fm(am.recordTitle)}
          </h4>
          <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-paid-on`}>
            {fm(am.paidOn)}
            <input
              id={`${ids}-paid-on`}
              type="date"
              required
              value={paidOn}
              onChange={(event) => setPaidOn(event.target.value)}
              className={cn(INPUT_BASE, "max-w-xs")}
            />
          </label>
          <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-number`}>
            {fm(am.confirmationNo)}
            <input
              id={`${ids}-number`}
              required
              value={number}
              onChange={(event) => setNumber(event.target.value)}
              className={cn(INPUT_BASE, "max-w-xs")}
            />
          </label>
          <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-account`}>
            {fm(am.paidFrom)}
            <select
              id={`${ids}-account`}
              value={account}
              required
              onChange={(event) => setAccount(event.target.value)}
              className={cn(INPUT_BASE, "max-w-md")}
            >
              <option value="" disabled>
                {fm(am.chooseAccount)}
              </option>
              {detail.bank_accounts.map((bank) => (
                <option key={bank.id} value={bank.id}>
                  {bank.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-amount`}>
            {fm(am.amountPaid)}
            <input
              id={`${ids}-amount`}
              inputMode="decimal"
              value={amountText}
              onChange={(event) => setAmountText(event.target.value)}
              className={cn(INPUT_BASE, "max-w-xs tabular-nums")}
            />
          </label>
          {duplicate ? (
            <div
              role="alert"
              className="flex flex-col gap-2 rounded-md bg-surface-warning-subtle p-3"
            >
              <p className="text-fg-warning">{duplicate}</p>
              <Checkbox
                label={fm(am.another)}
                checked={another}
                onCheckedChange={(value) => setAnother(value === true)}
              />
            </div>
          ) : null}
          {error ? (
            <p role="alert" className="text-fg-danger">
              {error}
            </p>
          ) : null}
          <Button
            type="submit"
            disabled={busy || (Boolean(duplicate) && !another)}
            className="self-start"
          >
            {fm(am.recordButton)}
          </Button>
        </form>
      ) : null}
    </section>
  );
}
