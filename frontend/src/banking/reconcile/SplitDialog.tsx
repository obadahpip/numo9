"use client";

/**
 * Split a statement line (F-05-T13, wireframe 63): part of the line is matched to documents or
 * transactions (picked as in Find & match), the rest is created on an account — a bank fee netted
 * from a deposit creates a fee line (`POST split`, F-05-T07). The created part is signed like the
 * line (negative = money out); **Split and match is enabled only at 0.00 left to split**. The
 * remainder's tax is the account's default code, included in the amount, or none.
 */
import { AccountPicker, Button, Dialog, Input, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";

import { fromCents, toCents, type ReconcileLine, type Remainder, type Targets } from "./api";
import { TaxSelect, useTaxDefault } from "./CreatePanel";
import { CandidatePicker, Totals, targetsOf, type Candidate } from "./FindMatchDialog";
import { fd, rc, sp } from "./messages";

export interface SplitDialogProps {
  org: string;
  account: string;
  line: ReconcileLine;
  currency: string;
  window: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSplit: (body: Targets & { remainder: Remainder }) => Promise<boolean>;
  busy: boolean;
  refusal: string | null;
}

export function SplitDialog({
  org,
  account,
  line,
  currency,
  window: days,
  open,
  onOpenChange,
  onSplit,
  busy,
  refusal,
}: SplitDialogProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [selected, setSelected] = useState<Map<string, Candidate>>(new Map());
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [target, setTarget] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [edited, setEdited] = useState(false);
  const [tax, setTax] = useState<"none" | "default">("none");

  useEffect(() => {
    if (!open) return;
    setSelected(new Map());
    setTarget("");
    setDescription("");
    setAmount("");
    setEdited(false);
    setTax("none");
  }, [open, line.id]);

  useEffect(() => {
    if (!open || accounts.length) return undefined;
    let cancelled = false;
    void accountsApi.list(org, "active").then((result) => {
      if (!cancelled && result.status === 200) setAccounts(result.body.results ?? []);
    });
    return () => {
      cancelled = true;
    };
  }, [open, org, accounts.length]);

  const lineCents = toCents(line.amount) ?? 0;
  const picked = [...selected.values()];
  const matched = picked.reduce((sum, row) => sum + row.cents, 0);
  // Until edited, the created part is what the matched parts leave.
  useEffect(() => {
    if (!edited) setAmount(picked.length ? fromCents(lineCents - matched) : "");
  }, [edited, lineCents, matched, picked.length]);

  const created = toCents(amount);
  const parts = matched + (created ?? 0);
  const left = lineCents - parts;
  const kind = (created ?? 0) < 0 ? "spend" : "receive";
  const { accountTypes, noAccounts } = useDocumentLinesLabels(
    kind === "spend" ? "purchase" : "sales",
  );
  const pickers = useMemo(() => accounts.map(pickerAccount), [accounts]);
  const found = useTaxDefault(org, {
    kind,
    date: line.date,
    account: target,
    amount: created ? fromCents(Math.abs(created)) : "",
  });
  const ready = picked.length > 0 && created !== null && created !== 0 && left === 0 && !!target;
  const money = (cents: number) => formatMoney(fromCents(cents), { locale, currency });

  const submit = async () => {
    if (!ready) return;
    const taxed = tax === "default" && found !== null;
    const done = await onSplit({
      ...targetsOf(picked),
      remainder: {
        account: target,
        description,
        ...(taxed ? { tax_code: found.code, taxes: found.taxes } : {}),
      },
    });
    if (done) onOpenChange(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      size="lg"
      title={fm(sp.title, {
        description: line.description,
        amount: formatMoney(line.amount, { locale, currency }),
      })}
      description={fm(sp.intro)}
      closeLabel={fm(fd.close)}
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {fm(fd.cancel)}
          </Button>
          <Button onClick={() => void submit()} disabled={!ready} loading={busy}>
            {fm(sp.submit)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5" data-split="">
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">{fm(sp.matchedParts)}</h3>
          <CandidatePicker
            org={org}
            account={account}
            line={line}
            currency={currency}
            window={days}
            selected={selected}
            onChange={setSelected}
          />
        </section>
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">{fm(sp.createdPart)}</h3>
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
              <label htmlFor={`${ids}-amount`} className="text-xs font-medium text-fg-muted">
                {fm(sp.amount)}
              </label>
              <Input
                id={`${ids}-amount`}
                inputMode="decimal"
                value={amount}
                aria-describedby={`${ids}-amount-help`}
                onChange={(event) => {
                  setEdited(true);
                  setAmount(event.target.value);
                }}
              />
              <p id={`${ids}-amount-help`} className="text-xs text-fg-muted">
                {fm(sp.amountHelp)}
              </p>
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={`${ids}-description`} className="text-xs font-medium text-fg-muted">
                {fm(rc.description)}
              </label>
              <Input
                id={`${ids}-description`}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1">
              <label htmlFor={`${ids}-tax`} className="text-xs font-medium text-fg-muted">
                {fm(rc.tax)}
              </label>
              <TaxSelect id={`${ids}-tax`} value={tax} onChange={setTax} found={found} />
            </div>
          </div>
        </section>
        <Totals
          rows={[
            { label: fm(sp.parts), value: money(parts) },
            { label: fm(fd.line), value: money(lineCents) },
            { label: fm(sp.left), value: money(left), strong: true, zero: left === 0 },
          ]}
        />
        <p className="text-end text-xs text-fg-muted">{fm(sp.leftRule)}</p>
        {refusal ? (
          <p role="alert" className="text-sm text-fg-danger">
            {refusal}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
