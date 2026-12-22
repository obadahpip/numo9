"use client";

/**
 * Budgets list (K-04-T06), `/o/:org/accounting/budgets`: the organisation's budgets by fiscal
 * year — name (opens the grid), version, book, status as a word, total — archived ones on
 * request. "New budget" asks for the name, fiscal year, version, book and, optionally, a budget
 * to start from (a Revised from the Original). Without the Accounting product the list shows the
 * package panel (402), never a redirect.
 */
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorState,
  formatMoney,
  Input,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import {
  budgetsApi,
  refusalMessage,
  type Budget,
  type BudgetBook,
  type BudgetInput,
  type BudgetVersion,
} from "./api";
import { BOOK_MESSAGES, STATUS_MESSAGES, VERSION_MESSAGES, bm } from "./messages";

const STATUS_TONE = { draft: "neutral", approved: "success", archived: "neutral" } as const;

export function StatusChip({ budget }: { budget: Pick<Budget, "status"> }) {
  const fm = useFormatMessage();
  return (
    <span data-status={budget.status}>
      <Badge tone={STATUS_TONE[budget.status]}>{fm(STATUS_MESSAGES[budget.status])}</Badge>
    </span>
  );
}

export function BudgetList({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const [budgets, setBudgets] = useState<Budget[] | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [archived, setArchived] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void budgetsApi
      .list(org, archived ? { status: "draft,approved,archived" } : {})
      .then((result) => {
        if (cancelled) return;
        const decision = result.status === 402 ? decisionFromError(result.body) : null;
        if (decision) setGated(decision);
        else if (result.status === 200 && Array.isArray(result.body?.results)) {
          setBudgets(result.body.results);
          setState("ready");
        } else setState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [org, archived, attempt]);

  if (gated) return <GatedPanel decision={gated} />;

  return (
    <section className="flex flex-col gap-4" aria-labelledby="budgets-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="budgets-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(bm.title)}
        </h1>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={archived}
              onChange={(event) => setArchived(event.target.checked)}
            />
            {fm(bm.showArchived)}
          </label>
          <Button onClick={() => setCreating(true)}>{fm(bm.newBudget)}</Button>
        </div>
      </div>
      {state === "error" ? (
        <ErrorState
          title={fm(bm.loadFailed)}
          retryLabel={fm(bm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "loading" ? null : budgets && budgets.length === 0 ? (
        <EmptyState
          title={fm(bm.empty)}
          body={fm(bm.emptyBody)}
          actions={[
            <Button key="new" onClick={() => setCreating(true)}>
              {fm(bm.newBudget)}
            </Button>,
          ]}
        />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border-strong text-start text-xs text-fg-muted">
                <th scope="col" className="py-2 text-start">
                  {fm(bm.name)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(bm.fiscalYear)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(bm.version)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(bm.book)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(bm.status)}
                </th>
                <th scope="col" className="py-2 text-end">
                  {fm(bm.total)}
                </th>
              </tr>
            </thead>
            <tbody>
              {(budgets ?? []).map((budget) => (
                <tr key={budget.id} className="border-b border-border" data-budget={budget.id}>
                  <td className="py-2">
                    <Link
                      className="font-semibold text-fg-link underline"
                      href={`/o/${org}/accounting/budgets/${budget.id}`}
                    >
                      {budget.name}
                    </Link>
                  </td>
                  <td className="py-2">{fm(bm.fiscalYearValue, { year: budget.fiscal_year })}</td>
                  <td className="py-2">{fm(VERSION_MESSAGES[budget.version])}</td>
                  <td className="py-2">{fm(BOOK_MESSAGES[budget.book])}</td>
                  <td className="py-2">
                    <StatusChip budget={budget} />
                  </td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(budget.total, { locale })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <NewBudgetDialog
        org={org}
        open={creating}
        budgets={budgets ?? []}
        onOpenChange={setCreating}
        onCreated={(budget) => router.push(`/o/${org}/accounting/budgets/${budget.id}`)}
      />
    </section>
  );
}

export function NewBudgetDialog({
  org,
  open,
  budgets,
  onOpenChange,
  onCreated,
}: {
  org: string;
  open: boolean;
  budgets: readonly Budget[];
  onOpenChange: (open: boolean) => void;
  onCreated: (budget: Budget) => void;
}) {
  const fm = useFormatMessage();
  const [values, setValues] = useState<BudgetInput>({
    name: "",
    fiscal_year: new Date().getFullYear(),
    version: "original",
    book: "accounting",
    copy_from: null,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<BudgetInput>) => setValues((current) => ({ ...current, ...change }));

  const submit = async () => {
    setBusy(true);
    setError("");
    const result = await budgetsApi.create(org, {
      ...values,
      copy_from: values.copy_from || undefined,
    });
    setBusy(false);
    if (result.status === 201) onCreated(result.body);
    else setError(refusalMessage(result.body) ?? fm(bm.saveFailed));
  };

  const field = "flex flex-col gap-1 text-sm font-medium";
  const select = "min-h-10 rounded-sm border border-border bg-surface px-2";
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(bm.newBudget)}
      closeLabel={fm(bm.close)}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(bm.cancel)}
          </Button>
          <Button onClick={() => void submit()} disabled={busy}>
            {fm(bm.create)}
          </Button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={`${field} sm:col-span-2`}>
          {fm(bm.name)}
          <Input value={values.name ?? ""} onChange={(e) => set({ name: e.target.value })} />
        </label>
        <label className={field}>
          {fm(bm.fiscalYear)}
          <Input
            inputMode="numeric"
            value={String(values.fiscal_year ?? "")}
            onChange={(e) => set({ fiscal_year: Number(e.target.value) || undefined })}
          />
        </label>
        <label className={field}>
          {fm(bm.version)}
          <select
            className={select}
            value={values.version}
            onChange={(e) => set({ version: e.target.value as BudgetVersion })}
          >
            <option value="original">{fm(bm.versionOriginal)}</option>
            <option value="revised">{fm(bm.versionRevised)}</option>
          </select>
        </label>
        <label className={field}>
          {fm(bm.book)}
          <select
            className={select}
            value={values.book}
            onChange={(e) => set({ book: e.target.value as BudgetBook })}
          >
            <option value="accounting">{fm(bm.bookAccounting)}</option>
            <option value="tax">{fm(bm.bookTax)}</option>
          </select>
        </label>
        <label className={field}>
          {fm(bm.copyFrom)}
          <select
            className={select}
            value={values.copy_from ?? ""}
            onChange={(e) => set({ copy_from: e.target.value || null })}
          >
            <option value="">{fm(bm.copyNone)}</option>
            {budgets.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}
