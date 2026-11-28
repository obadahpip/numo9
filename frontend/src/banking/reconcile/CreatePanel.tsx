"use client";

/**
 * Create tab of the reconcile screen (F-05-T12, wireframe 61 marker 4): record the transaction a
 * statement line is — a spend / receive on an account, a transfer with another bank account, a
 * bank rule, or the coding a rule already left on the line — matched on creation
 * (`POST create-from-line`, F-05-T08). The bank's amount includes the tax, so a taxed line sends
 * the account's default code with its portions computed tax-inclusive (G-02-T09 tax default).
 */
import { AccountPicker, Button, RadioGroup } from "@numo9/ui";
import { useEffect, useId, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";

import { bankingApi, type BankAccount, type TaxDefault } from "../api";
import { rulesApi, type BankRule } from "../rules/api";
import type { CreateInput, ReconcileLine } from "./api";
import { rc } from "./messages";

export type CreateMode = "coding" | "transfer" | "rule" | "coded";

/** Money out of the account is a spend, money in a receive. */
export function lineKind(amount: string): "spend" | "receive" {
  return amount.trim().startsWith("-") ? "spend" : "receive";
}

export function absolute(amount: string): string {
  return amount.trim().replace(/^-/, "");
}

/**
 * The tax of an amount posted on `account`: the account's default code and its portions with the
 * tax included in `amount` (the bank's figure), or none. `null` while unknown.
 */
export function useTaxDefault(
  org: string,
  query: { kind: "spend" | "receive"; date: string; account: string; amount: string },
): TaxDefault | null {
  const [found, setFound] = useState<TaxDefault | null>(null);
  const { kind, date, account, amount } = query;
  useEffect(() => {
    setFound(null);
    if (!account || !amount || Number(amount) <= 0) return undefined;
    let cancelled = false;
    void bankingApi
      .taxDefault(org, { kind, date, account, amount, tax_mode: "inclusive" })
      .then((result) => {
        if (!cancelled && result.status === 200 && result.body.code) setFound(result.body);
      });
    return () => {
      cancelled = true;
    };
  }, [org, kind, date, account, amount]);
  return found;
}

export function TaxSelect({
  id,
  value,
  onChange,
  found,
}: {
  id: string;
  value: "none" | "default";
  onChange: (value: "none" | "default") => void;
  found: TaxDefault | null;
}) {
  const fm = useFormatMessage();
  return (
    <select
      id={id}
      value={found ? value : "none"}
      onChange={(event) => onChange(event.target.value === "default" ? "default" : "none")}
      className="h-10 rounded-md border border-border bg-surface px-3 text-sm text-fg"
    >
      <option value="none">{fm(rc.noTax)}</option>
      {found ? (
        <option value="default">{fm(rc.defaultTax, { code: found.code, name: found.name })}</option>
      ) : null}
    </select>
  );
}

export interface CreatePanelProps {
  org: string;
  account: string;
  line: ReconcileLine;
  busy: boolean;
  onCreate: (body: CreateInput) => void;
}

export function CreatePanel({ org, account, line, busy, onCreate }: CreatePanelProps) {
  const fm = useFormatMessage();
  const ids = useId();
  const kind = lineKind(line.amount);
  const { accountTypes, noAccounts } = useDocumentLinesLabels(
    kind === "spend" ? "purchase" : "sales",
  );
  const [mode, setMode] = useState<CreateMode>(line.status === "coded" ? "coded" : "coding");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [rules, setRules] = useState<BankRule[]>([]);
  const [target, setTarget] = useState("");
  const [description, setDescription] = useState(line.description);
  const [tax, setTax] = useState<"none" | "default">("default");
  const [other, setOther] = useState("");
  const [rule, setRule] = useState("");

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      accountsApi.list(org, "active"),
      bankingApi.accounts(org, "active"),
      rulesApi.list(org, { status: "active" }),
    ]).then(([chart, bankList, ruleList]) => {
      if (cancelled) return;
      if (chart.status === 200) setAccounts(chart.body.results ?? []);
      if (bankList.status === 200) setBanks(bankList.body.results ?? []);
      if (ruleList.status === 200) setRules(ruleList.body.results ?? []);
    });
    return () => {
      cancelled = true;
    };
  }, [org]);

  const found = useTaxDefault(org, {
    kind,
    date: line.date,
    account: mode === "coding" ? target : "",
    amount: absolute(line.amount),
  });
  const pickers = useMemo(() => accounts.map(pickerAccount), [accounts]);
  const others = banks.filter((bank) => bank.id !== account);
  const usable = rules.filter((r) => r.type === kind || r.type === "transfer");

  const options = [
    ...(line.status === "coded" ? [{ value: "coded", label: fm(rc.modeCoded) }] : []),
    { value: "coding", label: fm(rc.modeCoding, { kind }) },
    { value: "transfer", label: fm(rc.modeTransfer) },
    { value: "rule", label: fm(rc.modeRule) },
  ];

  const body = (): CreateInput | null => {
    if (mode === "coded") return { statement_line: line.id };
    if (mode === "transfer")
      return other ? { statement_line: line.id, transfer_account: other } : null;
    if (mode === "rule") return rule ? { statement_line: line.id, rule } : null;
    if (!target) return null;
    const taxed = tax === "default" && found !== null;
    return {
      statement_line: line.id,
      coding: {
        lines: [
          {
            account: target,
            amount: absolute(line.amount),
            description,
            ...(taxed ? { tax_code: found.code, taxes: found.taxes } : {}),
          },
        ],
        reference: line.reference,
        tax_mode: taxed ? "inclusive" : "no_tax",
      },
    };
  };
  const ready = body() !== null;

  return (
    <form
      className="flex flex-col gap-4"
      data-create-panel=""
      onSubmit={(event) => {
        event.preventDefault();
        const input = body();
        if (input) onCreate(input);
      }}
    >
      <p className="text-sm text-fg-muted">{fm(rc.createIntro)}</p>
      <RadioGroup
        aria-label={fm(rc.createMode)}
        className="sm:flex-row sm:flex-wrap sm:gap-x-6"
        value={mode}
        onValueChange={(value) => setMode(value as CreateMode)}
        options={options}
      />
      {mode === "coding" ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-account`} className="text-xs font-medium text-fg-muted">
              {fm(rc.account)}
            </label>
            <AccountPicker
              id={`${ids}-account`}
              accounts={pickers}
              context={kind === "spend" ? "purchase" : "sales"}
              value={target || null}
              onChange={(value) => setTarget(value ?? "")}
              typeLabels={accountTypes}
              emptyMessage={noAccounts}
              placeholder={fm(rc.chooseAccount)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-tax`} className="text-xs font-medium text-fg-muted">
              {fm(rc.tax)}
            </label>
            <TaxSelect id={`${ids}-tax`} value={tax} onChange={setTax} found={found} />
          </div>
          <div className="flex flex-col gap-1 sm:col-span-2">
            <label htmlFor={`${ids}-description`} className="text-xs font-medium text-fg-muted">
              {fm(rc.description)}
            </label>
            <input
              id={`${ids}-description`}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              className="h-10 rounded-md border border-border bg-surface px-3 text-sm text-fg"
            />
          </div>
        </div>
      ) : null}
      {mode === "transfer" ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-other`} className="text-xs font-medium text-fg-muted">
            {fm(rc.otherAccount, { direction: kind === "spend" ? "out" : "in" })}
          </label>
          <select
            id={`${ids}-other`}
            value={other}
            onChange={(event) => setOther(event.target.value)}
            className="h-10 rounded-md border border-border bg-surface px-3 text-sm text-fg"
          >
            <option value="">{fm(rc.chooseBank)}</option>
            {others.map((bank) => (
              <option key={bank.id} value={bank.id}>
                {bank.display_name}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      {mode === "rule" ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-rule`} className="text-xs font-medium text-fg-muted">
            {fm(rc.rule)}
          </label>
          <select
            id={`${ids}-rule`}
            value={rule}
            onChange={(event) => setRule(event.target.value)}
            className="h-10 rounded-md border border-border bg-surface px-3 text-sm text-fg"
          >
            <option value="">{fm(rc.chooseRule)}</option>
            {usable.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      {mode === "coded" ? <p className="text-sm">{fm(rc.codedOptionHelp)}</p> : null}
      <div>
        <Button type="submit" disabled={!ready} loading={busy}>
          {fm(rc.createAndMatch)}
        </Button>
      </div>
    </form>
  );
}
