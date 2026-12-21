"use client";

/**
 * Adjusted trial balance screen (K-10-T07, wireframes K-10.1 – K-10.3; gap #57),
 * `/o/:org/reports/adjusted-trial-balance`: the trial balance sorted by account code — Opening ·
 * Debits · Credits · Closing (posted journals only) — then the proposed adjustments (Adj. Dr /
 * Adj. Cr, the AJE chips of each row) and the adjusted balance (Adjusted Dr / Cr), with totals
 * and the check strip (adjusted = TB + adjustments). Book switch Accounting · Tax (the tax book
 * framed, K-07-T17). "+" on any row opens the adjustment drawer with the row's account; a chip
 * opens its adjustment. Below, the adjustments list: select balanced drafts, Post selected (a
 * confirmation, then each outcome: posted with its journal, sent for approval, or refused with
 * the reason) or Discard selected.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  ErrorState,
  formatDate,
  formatMoney,
  Input,
  PlusIcon,
  Skeleton,
  type AppLocale,
  type PickerAccount,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import { accountsApi } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { TaxBookFrame } from "@/components/TaxBook";
import type { TaxCategory } from "@/journals/api";
import { writeApi } from "@/journals/write/api";
import { useFormatMessage } from "@/i18n";

import { journalHref } from "../aging/ControlCard";
import { AdjustmentDrawer, refusalText } from "./AdjustmentDrawer";
import {
  adjustedApi,
  postable,
  type AdjustedRow,
  type AdjustedTrialBalance as Body,
  type Adjustment,
  type PostResult,
  type TbBook,
} from "./api";
import { useLabels } from "./labels";
import { adj } from "./messages";
import { WorkingPaperActions } from "./WorkingPaperActions";

interface DrawerState {
  adjustment: Adjustment | null;
  account?: string;
}

export interface AdjustedTrialBalanceProps {
  org: string;
}

export function AdjustedTrialBalance({ org }: AdjustedTrialBalanceProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const labels = useLabels();
  const [params, setParams] = useState<{ date_from: string; date_to: string; book: TbBook }>({
    date_from: "",
    date_to: "",
    book: "accounting",
  });
  const [body, setBody] = useState<Body | null | "failed">(null);
  const [items, setItems] = useState<Adjustment[]>([]);
  const [accounts, setAccounts] = useState<PickerAccount[]>([]);
  const [categories, setCategories] = useState<TaxCategory[]>([]);
  const [drawer, setDrawer] = useState<DrawerState | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);
  const [outcomes, setOutcomes] = useState<PostResult[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = useCallback(
    async (next: { date_from: string; date_to: string; book: TbBook }) => {
      setBody(null);
      const [tb, list] = await Promise.all([adjustedApi.run(org, next), adjustedApi.list(org)]);
      if (tb.status !== 200) {
        setBody("failed");
        return;
      }
      setBody(tb.body);
      setParams({ date_from: tb.body.date_from, date_to: tb.body.date_to, book: tb.body.book });
      if (list.status === 200) {
        setItems(list.body.results);
        const ids = new Set(list.body.results.filter(postable).map((a) => a.id));
        setSelected((current) => new Set([...current].filter((id) => ids.has(id))));
      }
    },
    [org],
  );

  useEffect(() => {
    void run({ date_from: "", date_to: "", book: "accounting" });
    void accountsApi.list(org, "active").then((result) => {
      if (result.status === 200) setAccounts(result.body.results.map(pickerAccount));
    });
    void writeApi.taxCategories(org).then((result) => {
      if (result.status === 200) setCategories(result.body.results);
    });
  }, [org, run]);

  const byId = useMemo(() => new Map(items.map((item) => [item.id, item])), [items]);
  const money = (amount: string) => (Number(amount) ? formatMoney(amount, { locale }) : "–");
  const signed = (amount: string) =>
    Number(amount) ? formatMoney(amount, { locale, accounting: true }) : "–";
  const net = (debit: string, credit: string) => (Number(debit) - Number(credit)).toFixed(2);

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void run(params);
  };

  async function postSelected() {
    setConfirming(false);
    setBusy(true);
    const result = await adjustedApi.post(org, [...selected]);
    setBusy(false);
    if (result.status === 200) {
      setOutcomes(result.body.results);
      setSelected(new Set());
      setMessage(null);
    } else {
      setMessage(fm(adj.actionFailed, { reason: refusalText(result.body, fm(adj.unknownError)) }));
    }
    await run(params);
  }

  async function discardSelected() {
    setBusy(true);
    for (const id of selected) await adjustedApi.discard(org, id);
    setBusy(false);
    setSelected(new Set());
    await run(params);
  }

  const outcomeText = (result: PostResult) => {
    const label = result.adjustment.label;
    if (result.outcome === "posted")
      return fm(adj.outcomePosted, { label, journal: result.adjustment.journal?.number ?? "—" });
    if (result.outcome === "submitted") return fm(adj.outcomeSubmitted, { label });
    return fm(adj.outcomeRefused, {
      label,
      reason: result.problems.map((p) => p.message).join(" ") || fm(adj.unknownError),
    });
  };

  const header = (
    <header className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(adj.title)}</h1>
        <div className="flex flex-wrap items-center gap-2">
          {body && body !== "failed" ? (
            <WorkingPaperActions org={org} body={body} params={params} />
          ) : null}
          <Button variant="secondary" onClick={() => setDrawer({ adjustment: null })}>
            {fm(adj.newAdjustment)}
          </Button>
        </div>
      </div>
      <p className="text-sm text-fg-muted">{fm(adj.intro)}</p>
      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3" data-adjusted-params="">
        <div className="flex flex-col gap-1">
          <span className="text-sm font-medium" id="adjusted-book">
            {fm(adj.book)}
          </span>
          <div
            role="radiogroup"
            aria-labelledby="adjusted-book"
            className="inline-flex rounded-md border border-border-strong"
          >
            {(["accounting", "tax"] as const).map((book) => (
              <button
                key={book}
                type="button"
                role="radio"
                aria-checked={params.book === book}
                className={
                  params.book === book
                    ? "rounded-md bg-surface-inverse px-3 py-2 text-sm font-semibold text-fg-inverse"
                    : "px-3 py-2 text-sm"
                }
                onClick={() => {
                  const next = { ...params, book };
                  setParams(next);
                  void run(next);
                }}
              >
                {book === "accounting" ? fm(adj.bookAccounting) : fm(adj.bookTax)}
              </button>
            ))}
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="adjusted-from" className="text-sm font-medium">
            {fm(adj.from)}
          </label>
          <Input
            id="adjusted-from"
            type="date"
            value={params.date_from}
            onChange={(e) => setParams({ ...params, date_from: e.target.value })}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="adjusted-to" className="text-sm font-medium">
            {fm(adj.to)}
          </label>
          <Input
            id="adjusted-to"
            type="date"
            value={params.date_to}
            onChange={(e) => setParams({ ...params, date_to: e.target.value })}
          />
        </div>
        <Button type="submit">{fm(adj.update)}</Button>
      </form>
    </header>
  );

  if (body === "failed") {
    return (
      <div className="flex flex-col gap-4 p-6">
        {header}
        <ErrorState
          title={fm(adj.failed)}
          retryLabel={fm(adj.retry)}
          onRetry={() => void run(params)}
        />
      </div>
    );
  }

  const row = (r: AdjustedRow) => (
    <tr key={r.key} className="group border-t border-border" data-row={r.key}>
      <th scope="row" className="py-2 pe-2 text-start font-medium">
        {fm(adj.accountLabel, { code: r.account.code, name: r.account.name })}
      </th>
      <td className="py-2 text-end tabular-nums">{signed(r.opening)}</td>
      <td className="py-2 text-end tabular-nums">{money(r.debit)}</td>
      <td className="py-2 text-end tabular-nums">{money(r.credit)}</td>
      <td className="py-2 text-end tabular-nums">
        <span className="inline-flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            aria-label={fm(adj.addToRow, {
              account: fm(adj.accountLabel, { code: r.account.code, name: r.account.name }),
            })}
            data-add-adjustment={r.account.code}
            onClick={() => setDrawer({ adjustment: null, account: r.account.id })}
          >
            <PlusIcon />
          </Button>
          {signed(r.closing)}
        </span>
      </td>
      <td className="bg-surface-warning-subtle py-2 ps-3">
        <span className="flex flex-wrap gap-1">
          {r.adjustments.map((ref) => (
            <button
              key={ref.id}
              type="button"
              data-chip={ref.label}
              aria-label={fm(adj.openChip, { label: ref.label })}
              className="rounded-full border border-border-strong bg-surface px-2 py-0.5 text-xs font-semibold"
              onClick={() => setDrawer({ adjustment: byId.get(ref.id) ?? null })}
            >
              {ref.label}
            </button>
          ))}
        </span>
      </td>
      <td className="bg-surface-warning-subtle py-2 text-end tabular-nums">
        {money(r.adjustment_debit)}
      </td>
      <td className="bg-surface-warning-subtle py-2 text-end tabular-nums">
        {money(r.adjustment_credit)}
      </td>
      <td className="py-2 text-end font-semibold tabular-nums">{money(r.values[8] ?? "0")}</td>
      <td className="py-2 text-end font-semibold tabular-nums">{money(r.values[9] ?? "0")}</td>
    </tr>
  );

  return (
    <div className="flex flex-col gap-6 p-6" data-adjusted-tb="">
      {header}
      {body === null ? (
        <Skeleton className="h-64" />
      ) : (
        <TaxBookFrame active={body.book === "tax"}>
          <section className="flex flex-col gap-3">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[72rem] text-sm">
                <caption className="sr-only">
                  {fm(adj.caption, {
                    from: formatDate(body.date_from, { locale }),
                    to: formatDate(body.date_to, { locale }),
                  })}
                </caption>
                <thead>
                  <tr className="border-b border-border-strong text-xs text-fg-muted">
                    <th scope="col" className="py-2 text-start">
                      {fm(adj.account)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.opening)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.debits)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.credits)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.closing)}
                    </th>
                    <th scope="col" className="bg-surface-warning-subtle py-2 ps-3 text-start">
                      {fm(adj.adjustments)}
                    </th>
                    <th scope="col" className="bg-surface-warning-subtle py-2 text-end">
                      {fm(adj.adjDebit)}
                    </th>
                    <th scope="col" className="bg-surface-warning-subtle py-2 text-end">
                      {fm(adj.adjCredit)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.adjustedDebit)}
                    </th>
                    <th scope="col" className="py-2 text-end">
                      {fm(adj.adjustedCredit)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {body.rows.length ? (
                    body.rows.map(row)
                  ) : (
                    <tr>
                      <td colSpan={10} className="py-6 text-center text-fg-muted">
                        {fm(adj.empty)}
                      </td>
                    </tr>
                  )}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-border-strong font-semibold" data-row="total">
                    <th scope="row" className="py-2 text-start">
                      {fm(adj.total)}
                    </th>
                    <td className="py-2 text-end tabular-nums">
                      {signed(net(body.totals[0] ?? "0", body.totals[1] ?? "0"))}
                    </td>
                    <td className="py-2 text-end tabular-nums">{money(body.totals[2] ?? "0")}</td>
                    <td className="py-2 text-end tabular-nums">{money(body.totals[3] ?? "0")}</td>
                    <td className="py-2 text-end tabular-nums">
                      {formatMoney(net(body.totals[4] ?? "0", body.totals[5] ?? "0"), { locale })}
                    </td>
                    <td className="bg-surface-warning-subtle" />
                    <td className="bg-surface-warning-subtle py-2 text-end tabular-nums">
                      {money(body.totals[6] ?? "0")}
                    </td>
                    <td className="bg-surface-warning-subtle py-2 text-end tabular-nums">
                      {money(body.totals[7] ?? "0")}
                    </td>
                    <td className="py-2 text-end tabular-nums">{money(body.totals[8] ?? "0")}</td>
                    <td className="py-2 text-end tabular-nums">{money(body.totals[9] ?? "0")}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <p
              role="status"
              data-check={body.balanced ? "balanced" : "difference"}
              className={
                body.balanced
                  ? "rounded-md border border-border-success bg-surface-success-subtle px-4 py-3 text-sm"
                  : "rounded-md border-2 border-border-danger bg-surface-danger-subtle px-4 py-3 text-sm"
              }
            >
              {body.balanced
                ? fm(adj.balanced, {
                    debit: formatMoney(body.totals[8] ?? "0", { locale }),
                    credit: formatMoney(body.totals[9] ?? "0", { locale }),
                  })
                : fm(adj.unbalanced, { difference: formatMoney(body.difference, { locale }) })}
            </p>
          </section>
        </TaxBookFrame>
      )}

      <section aria-labelledby="adjustments-title" className="flex flex-col gap-3">
        <h2 id="adjustments-title" className="text-lg font-semibold text-fg">
          {fm(adj.listTitle)}
        </h2>
        {items.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(adj.listEmpty)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-adjustments="">
              <thead>
                <tr className="border-b border-border-strong text-xs text-fg-muted">
                  <th scope="col" className="w-10 py-2" />
                  <th scope="col" className="py-2 text-start">
                    {fm(adj.colNumber)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(adj.colDate)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(adj.colDescription)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(adj.colType)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(adj.colBook)}
                  </th>
                  <th scope="col" className="py-2 text-end">
                    {fm(adj.colAmount)}
                  </th>
                  <th scope="col" className="py-2 ps-3 text-start">
                    {fm(adj.colState)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-t border-border" data-adjustment={item.label}>
                    <td className="py-2">
                      <Checkbox
                        aria-label={fm(adj.select, { label: item.label })}
                        checked={selected.has(item.id)}
                        disabled={!postable(item) && item.state !== "draft"}
                        onCheckedChange={(checked) =>
                          setSelected((current) => {
                            const next = new Set(current);
                            if (checked === true) next.add(item.id);
                            else next.delete(item.id);
                            return next;
                          })
                        }
                      />
                    </td>
                    <td className="py-2">
                      <button
                        type="button"
                        className="rounded-full border border-border-strong px-2 py-0.5 text-xs font-semibold"
                        onClick={() => setDrawer({ adjustment: item })}
                      >
                        {item.label}
                      </button>
                    </td>
                    <td className="py-2">{formatDate(item.date, { locale })}</td>
                    <td className="py-2">{item.description}</td>
                    <td className="py-2">{labels.type(item.journal_type)}</td>
                    <td className="py-2">
                      {item.book === "tax" ? (
                        <Badge tone="accent">{labels.book(item.book)}</Badge>
                      ) : (
                        labels.book(item.book)
                      )}
                    </td>
                    <td className="py-2 text-end tabular-nums">
                      {formatMoney(item.total_debit, { locale })}
                    </td>
                    <td className="py-2 ps-3" data-state={item.state}>
                      <span className="font-medium">{labels.state(item.state)}</span>
                      {item.journal?.number ? (
                        <>
                          {" · "}
                          <Link className="underline" href={journalHref(org, item.journal.id)}>
                            {item.journal.number}
                          </Link>
                        </>
                      ) : null}
                      {item.state === "draft" && item.problems.length ? (
                        <span className="ms-2 text-fg-danger" data-problems={item.problems.length}>
                          {fm(adj.problemCount, { count: item.problems.length })}
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Button
            disabled={busy || ![...selected].some((id) => byId.get(id) && postable(byId.get(id)!))}
            onClick={() => setConfirming(true)}
          >
            {fm(adj.postSelected, {
              count: [...selected].filter((id) => byId.get(id) && postable(byId.get(id)!)).length,
            })}
          </Button>
          <Button
            variant="secondary"
            disabled={busy || selected.size === 0}
            onClick={() => void discardSelected()}
          >
            {fm(adj.discardSelected)}
          </Button>
          <p className="text-xs text-fg-muted">{fm(adj.postHint)}</p>
        </div>
        {outcomes.length ? (
          <ul role="status" className="flex flex-col gap-1 text-sm" data-outcomes="">
            {outcomes.map((result) => (
              <li key={result.adjustment.id} data-outcome={result.outcome}>
                {outcomeText(result)}
              </li>
            ))}
          </ul>
        ) : null}
        {message ? (
          <p role="alert" className="text-sm text-fg-danger">
            {message}
          </p>
        ) : null}
      </section>

      <Dialog
        open={confirming}
        onOpenChange={setConfirming}
        title={fm(adj.confirmTitle, {
          count: [...selected].filter((id) => byId.get(id) && postable(byId.get(id)!)).length,
        })}
        closeLabel={fm(adj.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirming(false)}>
              {fm(adj.cancel)}
            </Button>
            <Button onClick={() => void postSelected()}>{fm(adj.confirm)}</Button>
          </>
        }
      >
        <p className="text-sm">{fm(adj.confirmBody)}</p>
        <ul className="mt-2 list-disc ps-5 text-sm">
          {[...selected]
            .map((id) => byId.get(id))
            .filter((item): item is Adjustment => Boolean(item && postable(item)))
            .map((item) => (
              <li key={item.id}>
                {fm(adj.confirmItem, {
                  label: item.label,
                  amount: formatMoney(item.total_debit, { locale }),
                  description: item.description,
                })}
              </li>
            ))}
        </ul>
      </Dialog>

      {drawer ? (
        <AdjustmentDrawer
          org={org}
          adjustment={drawer.adjustment}
          account={drawer.account}
          date={params.date_to}
          accounts={accounts}
          categories={categories}
          onClose={() => setDrawer(null)}
          onSaved={(item, next) => {
            setDrawer(
              next
                ? { adjustment: null }
                : item.state === "discarded"
                  ? null
                  : { adjustment: item },
            );
            void run(params);
          }}
        />
      ) : null}
    </div>
  );
}
