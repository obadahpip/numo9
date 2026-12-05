"use client";

/**
 * "Insert ledger value" (L-02-T07): picks an account (or a range of codes), dates from a preset
 * and the book, shows the formula it will write and inserts it into the active cell — people
 * never have to type GL syntax. The server evaluates the formula when the cell is saved.
 */
import { AccountPicker, Button, Dialog, RadioGroup } from "@numo9/ui";
import { useEffect, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";

import {
  ledgerFormula,
  presetRange,
  type DatePreset,
  type LedgerBook,
  type LedgerKind,
} from "./ledger";
import { lm } from "./ledgerMessages";

const PRESETS: DatePreset[] = ["this_month", "last_month", "this_year", "last_year", "custom"];
const FIELD = "min-h-9 rounded-sm border border-border bg-surface px-2";

export interface LedgerDialogProps {
  org: string;
  open: boolean;
  /** The active cell, e.g. "B3". */
  cell: string;
  onClose: () => void;
  onInsert: (formula: string) => void;
  /** Today (tests pin it). */
  today?: Date;
}

export function LedgerDialog({ org, open, cell, onClose, onInsert, today }: LedgerDialogProps) {
  const fm = useFormatMessage();
  const { accountTypes } = useDocumentLinesLabels();
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [kind, setKind] = useState<LedgerKind>("movement");
  const [accountId, setAccountId] = useState<string | null>(null);
  const [low, setLow] = useState("");
  const [high, setHigh] = useState("");
  const [preset, setPreset] = useState<DatePreset>("this_year");
  const initial = presetRange("this_year", today ?? new Date())!;
  const [from, setFrom] = useState(initial.from);
  const [to, setTo] = useState(initial.to);
  const [book, setBook] = useState<LedgerBook>("accounting");

  useEffect(() => {
    if (!open || accounts) return;
    let cancelled = false;
    void accountsApi.list(org, "all").then((result) => {
      if (cancelled) return;
      if (result.status === 200) setAccounts(result.body.results);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [open, org, accounts]);

  const pickerAccounts = useMemo(() => (accounts ?? []).map(pickerAccount), [accounts]);
  const code = accounts?.find((a) => a.id === accountId)?.code;
  const formula = ledgerFormula({ kind, code, low, high, from, to, book });

  const choosePreset = (next: DatePreset) => {
    setPreset(next);
    const range = presetRange(next, today ?? new Date());
    if (range) {
      setFrom(range.from);
      setTo(range.to);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title={fm(lm.title, { cell })}
      closeLabel={fm(lm.cancel)}
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(lm.cancel)}
          </Button>
          <Button
            disabled={!formula}
            onClick={() => {
              if (formula) onInsert(formula);
            }}
          >
            {fm(lm.insertButton)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-ledger-dialog="">
        <div>
          <p id="ledger-kind" className="text-sm font-medium">
            {fm(lm.kind)}
          </p>
          <RadioGroup
            aria-labelledby="ledger-kind"
            value={kind}
            onValueChange={(value) => setKind(value as LedgerKind)}
            options={[
              { value: "movement", label: fm(lm.kindMovement) },
              { value: "balance", label: fm(lm.kindBalance) },
              { value: "range", label: fm(lm.kindRange) },
            ]}
          />
        </div>
        {failed ? (
          <p role="alert" className="text-sm text-fg-danger">
            {fm(lm.accountsFailed)}
          </p>
        ) : null}
        {kind === "range" ? (
          <div className="flex flex-wrap gap-3">
            <label className="flex flex-col gap-1 text-sm font-medium">
              {fm(lm.low)}
              <input
                className={FIELD}
                value={low}
                maxLength={10}
                onChange={(event) => setLow(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium">
              {fm(lm.high)}
              <input
                className={FIELD}
                value={high}
                maxLength={10}
                onChange={(event) => setHigh(event.target.value)}
              />
            </label>
          </div>
        ) : (
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(lm.account)}
            <AccountPicker
              aria-label={fm(lm.account)}
              accounts={pickerAccounts}
              value={accountId}
              onChange={(id) => setAccountId(id)}
              typeLabels={accountTypes}
              emptyMessage={fm(lm.noAccounts)}
              placeholder={fm(lm.chooseAccount)}
            />
          </label>
        )}
        <div className="flex flex-wrap items-end gap-3">
          {kind === "movement" ? (
            <label className="flex flex-col gap-1 text-sm font-medium">
              {fm(lm.period)}
              <select
                className={FIELD}
                value={preset}
                onChange={(event) => choosePreset(event.target.value as DatePreset)}
              >
                {PRESETS.map((value) => (
                  <option key={value} value={value}>
                    {fm(lm.preset, { preset: value })}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {kind === "movement" ? (
            <label className="flex flex-col gap-1 text-sm font-medium">
              {fm(lm.from)}
              <input
                type="date"
                className={FIELD}
                value={from}
                onChange={(event) => {
                  setPreset("custom");
                  setFrom(event.target.value);
                }}
              />
            </label>
          ) : null}
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(kind === "movement" ? lm.to : lm.asOf)}
            <input
              type="date"
              className={FIELD}
              value={to}
              onChange={(event) => {
                setPreset("custom");
                setTo(event.target.value);
              }}
            />
          </label>
        </div>
        <div>
          <p id="ledger-book" className="text-sm font-medium">
            {fm(lm.book)}
          </p>
          <RadioGroup
            aria-labelledby="ledger-book"
            value={book}
            onValueChange={(value) => setBook(value as LedgerBook)}
            options={(["accounting", "tax", "both"] as const).map((value) => ({
              value,
              label: fm(lm.bookOption, { book: value }),
            }))}
          />
        </div>
        <div className="rounded-sm border border-border bg-surface-subtle p-2 text-sm">
          <span className="me-2 font-medium">{fm(lm.preview)}</span>
          {formula ? (
            <code data-ledger-formula="">{formula}</code>
          ) : (
            <span className="text-fg-muted">{fm(lm.incomplete)}</span>
          )}
        </div>
      </div>
    </Dialog>
  );
}
