"use client";

/**
 * "Looks like a payment on Vehicle loan — RBC (#14 of 60)" (FN-03-T15, wireframe FN-03.2): the
 * loan-payment suggestion of a bank line — on the Reconcile screen's Match tab and on the loan's
 * Postings tab. Evidence chips (amount, days from the due date, payee, reference — the scoring
 * parts of the matcher), the **split preview** (principal to the loan account, interest, the bank
 * credit) with the balance after, and — when the bank amount differs from the payment — the
 * **difference prompt**: extra principal (a new schedule version), a loan fee or a variance
 * account; nothing posts until one is chosen. "Confirm loan payment" posts the split instead of a
 * single expense line (`confirm-bank-match`); "Not a loan payment" hides the card for the line.
 */
import { AccountPicker, Badge, Button, RadioGroup, formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import {
  postingsApi,
  type Confirmation,
  type DifferenceChoice,
  type LoanSuggestion,
  type PreviewLine,
} from "./api";
import { cm } from "./cardMessages";

export interface LoanSuggestionCardProps {
  org: string;
  suggestion: LoanSuggestion;
  onConfirmed: (done: Confirmation, message: string) => void;
  onDismiss?: () => void;
}

const CHOICES: DifferenceChoice[] = ["extra", "fee", "variance"];

function accountLabel(row: PreviewLine): string {
  return `${row.account.code} ${row.account.name}`;
}

export function LoanSuggestionCard({
  org,
  suggestion,
  onConfirmed,
  onDismiss,
}: LoanSuggestionCardProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale });
  const { accountTypes, noAccounts } = useDocumentLinesLabels();
  const gap = Number(suggestion.difference);
  const more = gap > 0;
  const allowed = more ? CHOICES : (["variance"] as DifferenceChoice[]);
  const [choice, setChoice] = useState<DifferenceChoice | null>(null);
  const [account, setAccount] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState("");
  const { payment, loan, bank_line: line, reasons } = suggestion;

  useEffect(() => {
    if (choice !== "variance" || accounts.length) return;
    void accountsApi
      .list(org, "active")
      .then((answer) => {
        if (answer.status === 200) setAccounts(answer.body.results.filter((a) => !a.has_children));
      })
      .catch(() => undefined);
  }, [org, choice, accounts.length]);
  const pickerAccounts = useMemo(() => accounts.map(pickerAccount), [accounts]);

  const ready = gap === 0 || (choice !== null && (choice !== "variance" || account !== null));
  const confirm = async () => {
    setBusy(true);
    setRefusal("");
    const answer = await postingsApi.confirm(org, loan.id, {
      n: payment.n,
      [line.kind]: line.id,
      difference: gap === 0 ? null : choice,
      variance_account: choice === "variance" ? account : null,
    });
    setBusy(false);
    if (answer.status === 201) {
      onConfirmed(
        answer.body,
        fm(cm.confirmed, {
          n: payment.n,
          loan: loan.label,
          label: answer.body.posting.entry?.label ?? "",
        }),
      );
    } else setRefusal(answer.body.detail ?? fm(cm.failed));
  };

  const headingId = `loan-card-${line.id}`;
  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-3 rounded-md border-2 border-border-strong bg-surface p-4"
      data-testid="loan-suggestion"
    >
      <h3 id={headingId} className="text-base font-semibold">
        {fm(cm.title, { loan: loan.label, n: payment.n, count: payment.count })}
      </h3>
      <p className="text-sm text-fg-muted">
        {fm(cm.due, {
          date: formatDate(payment.date, { locale }),
          payment: money(payment.payment),
          days: suggestion.days,
        })}
      </p>
      <ul aria-label={fm(cm.evidence)} className="flex flex-wrap gap-2">
        {reasons.amount > 0 ? (
          <li>
            <Badge tone="success">
              {fm(reasons.amount >= 40 ? cm.amountEqual : cm.amountClose)}
            </Badge>
          </li>
        ) : null}
        {reasons.date > 0 ? (
          <li>
            <Badge tone="success">{fm(cm.dateClose, { days: suggestion.days })}</Badge>
          </li>
        ) : null}
        {reasons.contact > 0 ? (
          <li>
            <Badge tone="success">{fm(cm.payee)}</Badge>
          </li>
        ) : null}
        {reasons.reference > 0 ? (
          <li>
            <Badge tone="success">{fm(cm.reference, { reference: loan.reference })}</Badge>
          </li>
        ) : null}
      </ul>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" aria-label={fm(cm.willPost)}>
          <caption className="text-left text-sm font-semibold text-fg-muted">
            {fm(cm.willPost)}
          </caption>
          <thead>
            <tr className="border-b border-border text-left text-fg-muted">
              <th scope="col" className="p-1">
                {fm(cm.account)}
              </th>
              <th scope="col" className="p-1 text-right">
                {fm(cm.debit)}
              </th>
              <th scope="col" className="p-1 text-right">
                {fm(cm.credit)}
              </th>
            </tr>
          </thead>
          <tbody>
            {suggestion.preview.map((row) => (
              <tr
                key={`${row.account.id}-${row.debit}-${row.credit}`}
                className="border-b border-border"
              >
                <td className="p-1">{accountLabel(row)}</td>
                <td className="p-1 text-right tabular-nums">
                  {Number(row.debit) ? money(row.debit) : ""}
                </td>
                <td className="p-1 text-right tabular-nums">
                  {Number(row.credit) ? money(row.credit) : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm text-fg-success">
        {fm(cm.balanceAfter, { closing: money(payment.closing), n: payment.n })}
      </p>
      {Number(payment.late_fee) ? (
        <p className="text-sm text-fg-muted">{fm(cm.lateFee, { fee: money(payment.late_fee) })}</p>
      ) : null}
      {gap !== 0 ? (
        <div
          className="flex flex-col gap-2 rounded-md border border-border-danger p-3"
          data-testid="loan-difference"
        >
          <p className="text-sm font-semibold">
            {fm(cm.differs, {
              amount: money(line.amount),
              gap: money(String(Math.abs(gap))),
              more: String(more),
              n: payment.n,
              payment: money(payment.payment),
            })}
          </p>
          <p className="text-sm text-fg-muted">
            {fm(cm.where, { gap: money(String(Math.abs(gap))) })}
          </p>
          <RadioGroup
            aria-label={fm(cm.where, { gap: money(String(Math.abs(gap))) })}
            value={choice ?? ""}
            onValueChange={(value) => setChoice(value as DifferenceChoice)}
            options={allowed.map((value) => ({ value, label: fm(cm.choice, { choice: value }) }))}
          />
          {choice === "variance" ? (
            <AccountPicker
              aria-label={fm(cm.varianceAccount)}
              accounts={pickerAccounts}
              context="journal"
              value={account}
              onChange={(id) => setAccount(id)}
              typeLabels={accountTypes}
              emptyMessage={noAccounts}
              placeholder={fm(cm.chooseAccount)}
            />
          ) : null}
        </div>
      ) : null}
      {refusal ? (
        <p role="alert" className="text-sm text-fg-danger">
          {refusal}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => void confirm()} loading={busy} disabled={!ready}>
          {fm(cm.confirm)}
        </Button>
        {onDismiss ? (
          <Button variant="secondary" onClick={onDismiss}>
            {fm(cm.dismiss)}
          </Button>
        ) : null}
      </div>
    </section>
  );
}

/** The first loan-payment suggestion of a statement line (the Reconcile screen's Match tab). */
export function LineLoanSuggestion({
  org,
  statementLine,
  onConfirmed,
}: {
  org: string;
  statementLine: string;
  onConfirmed: (done: Confirmation, message: string) => void;
}) {
  const [found, setFound] = useState<LoanSuggestion | null>(null);
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setFound(null);
    setDismissed(false);
    void postingsApi
      .lineSuggestions(org, { statementLine })
      .then((answer) => {
        if (!cancelled && answer.status === 200) setFound(answer.body.results[0] ?? null);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [org, statementLine]);
  if (!found || dismissed) return null;
  return (
    <LoanSuggestionCard
      key={`${found.loan.id}-${found.payment.n}`}
      org={org}
      suggestion={found}
      onConfirmed={onConfirmed}
      onDismiss={() => setDismissed(true)}
    />
  );
}

/** The open bank lines that look like the loan's unposted payments (the Postings tab). */
export function LoanBankLines({
  org,
  id,
  onConfirmed,
}: {
  org: string;
  id: string;
  onConfirmed: () => void;
}) {
  const fm = useFormatMessage();
  const [found, setFound] = useState<LoanSuggestion[]>([]);
  const [message, setMessage] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    void postingsApi
      .loanSuggestions(org, id)
      .then((answer) => {
        if (!cancelled && answer.status === 200) setFound(answer.body.results);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [org, id, attempt]);
  return (
    <section
      aria-labelledby="loan-bank-lines"
      className="flex flex-col gap-3"
      data-testid="loan-bank-lines"
    >
      <h3 id="loan-bank-lines" className="text-base font-semibold">
        {fm(cm.bankLines)}
      </h3>
      <p role="status" aria-live="polite" className="text-sm">
        {message}
      </p>
      {found.length === 0 ? <p className="text-sm text-fg-muted">{fm(cm.noBankLines)}</p> : null}
      {found.map((suggestion) => (
        <LoanSuggestionCard
          key={suggestion.bank_line.id}
          org={org}
          suggestion={suggestion}
          onConfirmed={(_done, text) => {
            setMessage(text);
            setAttempt((n) => n + 1);
            onConfirmed();
          }}
        />
      ))}
    </section>
  );
}
