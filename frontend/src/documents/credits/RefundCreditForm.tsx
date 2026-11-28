"use client";

/**
 * The refund form of an approved credit — a customer credit note paid back from a bank account
 * (D-06-T09) or a supplier credit paid back into one (E-03-T09): the bank account, the date, the
 * amount (what is left, to start with) and a reference. The words come from the caller.
 */
import { Button, Input } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { bankingApi, type BankAccount } from "@/banking/api";

export interface RefundCreditLabels {
  title: string;
  bank: string;
  chooseBank: string;
  date: string;
  amount: string;
  reference: string;
  button: string;
  busy: string;
  done: string;
}

export interface RefundInput {
  bank_account: string;
  date: string;
  amount: string;
  reference: string;
}

const today = () => new Date().toISOString().slice(0, 10);

export function RefundCreditForm({
  org,
  remaining,
  submit,
  labels,
}: Readonly<{
  org: string;
  /** What the credit has left: the amount to start with. */
  remaining: string;
  /** Record it; the error to show, or null when done. */
  submit: (body: RefundInput) => Promise<string | null>;
  labels: RefundCreditLabels;
}>) {
  const ids = useId();
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [bank, setBank] = useState("");
  const [date, setDate] = useState(today);
  const [amount, setAmount] = useState(remaining);
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    void bankingApi
      .accounts(org)
      .then((r) => setBanks(r.status === 200 ? r.body.results : []))
      .catch(() => setBanks([]));
  }, [org]);
  useEffect(() => setAmount(remaining), [remaining]);
  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  const send = async () => {
    if (!bank || busy) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const failed = await submit({ bank_account: bank, date, amount, reference });
    setBusy(false);
    if (failed === null) setNotice(labels.done);
    else setError(failed);
  };
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-refund-form=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {labels.title}
      </h2>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {labels.bank}
          <select
            value={bank}
            onChange={(e) => setBank(e.target.value)}
            className="min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg"
          >
            <option value="">{labels.chooseBank}</option>
            {banks.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {labels.date}
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className={field}>
          {labels.amount}
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <label className={field}>
          {labels.reference}
          <Input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <Button
          type="button"
          variant="secondary"
          disabled={busy || !bank}
          onClick={() => void send()}
        >
          {busy ? labels.busy : labels.button}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
    </section>
  );
}
