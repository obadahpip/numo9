"use client";

/**
 * The adjustment drawer (K-10-T07, wireframe K-10.2): opened from a trial balance row (its
 * account prefilled on the second line), from an AJE chip (that adjustment) or from New
 * adjustment. Date, journal type (Adjusting · Reclass · Tax adjustment), book (Both books ·
 * Accounting only · Tax only — Tax only means a Tax adjustment, K-07), description, the lines
 * (account, debit or credit, line note and, in the tax book, the Schedule 1 category) with a live
 * balance meter, and the server's problems for a saved draft (K-10-T04): a draft with problems
 * may be saved, it can't be posted. Save draft · Save & next · Discard. Posted, discarded and
 * awaiting-approval adjustments open read-only.
 */
import {
  AccountPicker,
  Button,
  CloseIcon,
  Drawer,
  formatMoney,
  Input,
  Select,
  type AppLocale,
  type PickerAccount,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type FormEvent } from "react";

import { useDocumentLinesLabels } from "@/documents/labels";
import type { TaxCategory } from "@/journals/api";
import { useFormatMessage } from "@/i18n";

import { journalHref } from "../aging/ControlCard";
import {
  ADJUSTMENT_BOOKS,
  ADJUSTMENT_TYPES,
  adjustedApi,
  bookForType,
  filled,
  lineTotals,
  typeForBook,
  type Adjustment,
  type AdjustmentBook,
  type AdjustmentInput,
  type AdjustmentLineInput,
  type AdjustmentType,
  type Refusal,
} from "./api";
import { adj, drawer as m } from "./messages";
import { useLabels } from "./labels";

const blank = (account = ""): AdjustmentLineInput => ({
  account,
  debit: "",
  credit: "",
  description: "",
  tax_category: null,
});

function fromAdjustment(item: Adjustment): AdjustmentInput {
  return {
    date: item.date,
    description: item.description,
    book: item.book,
    journal_type: item.journal_type,
    lines: item.lines.map((line) => ({
      account: line.account.id,
      debit: Number(line.debit) ? line.debit : "",
      credit: Number(line.credit) ? line.credit : "",
      description: line.description,
      tax_category: line.tax_category,
    })),
  };
}

export function freshInput(date: string, account?: string): AdjustmentInput {
  return {
    date,
    description: "",
    book: "both",
    journal_type: "adjusting",
    // the row's account goes on the second line: the first is usually the other side
    lines: account ? [blank(), blank(account)] : [blank(), blank()],
  };
}

export function refusalText(body: Refusal | undefined, fallback: string): string {
  if (!body) return fallback;
  if (typeof body.detail === "string" && body.detail) return body.detail;
  const parts: string[] = [];
  const walk = (value: unknown) => {
    if (typeof value === "string") parts.push(value);
    else if (Array.isArray(value)) value.forEach(walk);
    else if (value && typeof value === "object") Object.values(value).forEach(walk);
  };
  walk(body);
  return parts.length ? parts.join(" ") : fallback;
}

export interface AdjustmentDrawerProps {
  org: string;
  /** The adjustment to open, or null for a new one. */
  adjustment: Adjustment | null;
  /** A new adjustment's date (the period end) and prefilled account (the row's). */
  date: string;
  account?: string;
  accounts: PickerAccount[];
  categories: TaxCategory[];
  onClose: () => void;
  /** Saved (or discarded); `next` asks for a blank drawer. */
  onSaved: (item: Adjustment, next: boolean) => void;
}

export function AdjustmentDrawer({
  org,
  adjustment,
  date,
  account,
  accounts,
  categories,
  onClose,
  onSaved,
}: AdjustmentDrawerProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const labels = useLabels();
  const { accountTypes, noAccounts } = useDocumentLinesLabels();
  const id = useId();
  const [input, setInput] = useState<AdjustmentInput>(() =>
    adjustment ? fromAdjustment(adjustment) : freshInput(date, account),
  );
  const [saved, setSaved] = useState<Adjustment | null>(adjustment);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setInput(adjustment ? fromAdjustment(adjustment) : freshInput(date, account));
    setSaved(adjustment);
    setError(null);
  }, [adjustment, date, account]);

  const editable = !saved || saved.state === "draft";
  const totals = lineTotals(input.lines);
  const money = (cents: number) => formatMoney((cents / 100).toFixed(2), { locale });
  const balancedNow = totals.debit === totals.credit && totals.debit > 0;
  const taxBook = input.book === "tax";

  const setLine = (index: number, change: Partial<AdjustmentLineInput>) =>
    setInput((current) => ({
      ...current,
      lines: current.lines.map((line, i) => (i === index ? { ...line, ...change } : line)),
    }));

  async function save(next: boolean) {
    setBusy(true);
    setError(null);
    const body = { ...input, lines: filled(input.lines) };
    const result = saved
      ? await adjustedApi.update(org, saved.id, body)
      : await adjustedApi.create(org, body);
    setBusy(false);
    if (result.status === 200 || result.status === 201) {
      setSaved(result.body);
      onSaved(result.body, next);
      return;
    }
    setError(fm(adj.actionFailed, { reason: refusalText(result.body, fm(adj.unknownError)) }));
  }

  async function remove() {
    if (!saved) {
      onClose();
      return;
    }
    setBusy(true);
    const result = await adjustedApi.discard(org, saved.id);
    setBusy(false);
    if (result.status === 200) {
      onSaved(result.body, false);
      return;
    }
    setError(fm(adj.actionFailed, { reason: refusalText(result.body, fm(adj.unknownError)) }));
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void save(false);
  };

  const title = saved
    ? fm(m.editTitle, { label: saved.label, state: labels.state(saved.state) })
    : fm(m.newTitle);

  return (
    <Drawer
      open
      size="lg"
      title={title}
      closeLabel={fm(adj.close)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      footer={
        editable ? (
          <>
            <Button variant="secondary" onClick={() => void remove()} disabled={busy}>
              {fm(m.discard)}
            </Button>
            <Button variant="secondary" type="submit" form={`${id}-form`} disabled={busy}>
              {fm(m.save)}
            </Button>
            <Button onClick={() => void save(true)} disabled={busy}>
              {fm(m.saveNext)}
            </Button>
          </>
        ) : null
      }
    >
      <form
        id={`${id}-form`}
        onSubmit={onSubmit}
        className="flex flex-col gap-4"
        data-aje-drawer=""
      >
        {!editable && saved ? (
          <p role="note" className="rounded-md bg-surface-muted px-3 py-2 text-sm">
            {fm(m.readOnly, { state: labels.state(saved.state) })}
            {saved.journal ? (
              <>
                {" "}
                <Link className="underline" href={journalHref(org, saved.journal.id)}>
                  {fm(m.journal, { number: saved.journal.number ?? "—" })}
                </Link>
              </>
            ) : null}
          </p>
        ) : null}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-date`} className="text-sm font-medium">
              {fm(m.date)}
            </label>
            <Input
              id={`${id}-date`}
              type="date"
              value={input.date}
              disabled={!editable}
              onChange={(e) => setInput({ ...input, date: e.target.value })}
            />
          </div>
          <div className="flex flex-col gap-1">
            <span id={`${id}-type`} className="text-sm font-medium">
              {fm(m.journalType)}
            </span>
            <Select
              aria-labelledby={`${id}-type`}
              disabled={!editable}
              value={input.journal_type}
              options={ADJUSTMENT_TYPES.map((value) => ({ value, label: labels.type(value) }))}
              onValueChange={(value) => {
                const type = value as AdjustmentType;
                setInput({ ...input, journal_type: type, book: bookForType(type, input.book) });
              }}
            />
          </div>
        </div>
        <fieldset className="flex flex-col gap-1" disabled={!editable}>
          <legend className="text-sm font-medium">{fm(m.book)}</legend>
          <div
            role="radiogroup"
            aria-label={fm(m.book)}
            className="inline-flex rounded-md border border-border-strong"
          >
            {ADJUSTMENT_BOOKS.map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={input.book === value}
                className={
                  input.book === value
                    ? "rounded-md bg-surface-inverse px-3 py-2 text-sm font-semibold text-fg-inverse"
                    : "px-3 py-2 text-sm"
                }
                onClick={() => {
                  const book = value as AdjustmentBook;
                  setInput({ ...input, book, journal_type: typeForBook(book, input.journal_type) });
                }}
              >
                {labels.book(value)}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-description`} className="text-sm font-medium">
            {fm(m.description)}
          </label>
          <Input
            id={`${id}-description`}
            value={input.description}
            disabled={!editable}
            maxLength={500}
            onChange={(e) => setInput({ ...input, description: e.target.value })}
          />
        </div>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-aje-lines="">
            <thead>
              <tr className="text-start text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(adj.account)}
                </th>
                <th scope="col" className="w-28 py-1 text-end">
                  {fm(adj.adjDebit)}
                </th>
                <th scope="col" className="w-28 py-1 text-end">
                  {fm(adj.adjCredit)}
                </th>
                <th scope="col" className="py-1 ps-2 text-start">
                  {fm(m.description)}
                </th>
                <th scope="col" className="py-1">
                  <span className="sr-only">{fm(m.removeLine, { line: "" })}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {input.lines.map((line, index) => {
                const n = index + 1;
                return (
                  <tr key={index} className="border-t border-border align-top" data-line={n}>
                    <td className="py-2 pe-2">
                      <AccountPicker
                        aria-label={fm(m.accountOfLine, { line: n })}
                        accounts={accounts}
                        context="journal"
                        value={line.account || null}
                        disabled={!editable}
                        onChange={(value) => setLine(index, { account: value ?? "" })}
                        typeLabels={accountTypes}
                        emptyMessage={noAccounts}
                        placeholder={fm(m.chooseAccount)}
                      />
                      {taxBook ? (
                        <div className="mt-1">
                          <Select
                            aria-label={fm(m.categoryOfLine, { line: n })}
                            disabled={!editable}
                            value={line.tax_category ?? "none"}
                            options={[
                              { value: "none", label: fm(m.noCategory) },
                              ...categories.map((c) => ({
                                value: c.key,
                                label: `${c.schedule1_line} · ${c.name}`,
                              })),
                            ]}
                            onValueChange={(value) =>
                              setLine(index, { tax_category: value === "none" ? null : value })
                            }
                          />
                        </div>
                      ) : null}
                    </td>
                    <td className="py-2 pe-2">
                      <Input
                        numeric
                        inputMode="decimal"
                        aria-label={fm(m.debitOfLine, { line: n })}
                        value={line.debit}
                        disabled={!editable}
                        onChange={(e) => setLine(index, { debit: e.target.value, credit: "" })}
                      />
                    </td>
                    <td className="py-2 pe-2">
                      <Input
                        numeric
                        inputMode="decimal"
                        aria-label={fm(m.creditOfLine, { line: n })}
                        value={line.credit}
                        disabled={!editable}
                        onChange={(e) => setLine(index, { credit: e.target.value, debit: "" })}
                      />
                    </td>
                    <td className="py-2 ps-2">
                      <Input
                        aria-label={fm(m.noteOfLine, { line: n })}
                        value={line.description}
                        disabled={!editable}
                        maxLength={500}
                        onChange={(e) => setLine(index, { description: e.target.value })}
                      />
                    </td>
                    <td className="py-2 ps-1">
                      {editable && input.lines.length > 2 ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={fm(m.removeLine, { line: n })}
                          onClick={() =>
                            setInput({ ...input, lines: input.lines.filter((_, i) => i !== index) })
                          }
                        >
                          <CloseIcon />
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {editable ? (
          <div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setInput({ ...input, lines: [...input.lines, blank()] })}
            >
              {fm(m.addLine)}
            </Button>
          </div>
        ) : null}
        <p
          role="status"
          data-balance={balancedNow ? "balanced" : "unbalanced"}
          className={
            balancedNow
              ? "rounded-md border border-border-success bg-surface-success-subtle px-3 py-2"
              : "rounded-md border border-border-danger bg-surface-danger-subtle px-3 py-2"
          }
        >
          {balancedNow
            ? fm(m.balanced, { debit: money(totals.debit), credit: money(totals.credit) })
            : fm(m.outOfBalance, {
                difference: money(Math.abs(totals.debit - totals.credit)),
                debit: money(totals.debit),
                credit: money(totals.credit),
              })}
        </p>
        {saved && saved.state === "draft" && saved.problems.length ? (
          <section aria-labelledby={`${id}-problems`} data-aje-problems="">
            <h3 id={`${id}-problems`} className="text-sm font-semibold text-fg-danger">
              {fm(m.problemsTitle)}
            </h3>
            <ul className="list-disc ps-5 text-sm">
              {saved.problems.map((problem, i) => (
                <li key={`${problem.code}-${i}`} data-problem={problem.code}>
                  {problem.message}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </form>
    </Drawer>
  );
}
