"use client";

/**
 * Budget vs actual in the runner (K-04-T07): the **parameters** of the report — the budget
 * (default: the approved budget of the year), a project and "Rows by project" — the **variance
 * rule** in words under the table, and the **budget lines drawer**: a budget figure drills to the
 * budget lines behind it (`GET budgets/<id>/lines`, total = the figure); actual figures use the
 * K-01 drill drawer.
 */
import { Drawer, ErrorState, Input, Select, Switch, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { budgetsApi, type Budget, type BudgetLines } from "@/budgets/api";
import { monthLabel } from "@/budgets/BudgetGrid";
import { STATUS_MESSAGES } from "@/budgets/messages";
import { useFormatMessage } from "@/i18n";

import { bvm } from "./messages";

export const BVA_REPORT = "budget_vs_actual";
const DEFAULT = "default";

export function BudgetParams({
  org,
  params,
  set,
}: {
  org: string;
  params: Record<string, string>;
  set: (name: string, value: string) => void;
}) {
  const fm = useFormatMessage();
  const [budgets, setBudgets] = useState<Budget[]>([]);
  useEffect(() => {
    void budgetsApi.list(org).then((answer) => {
      if (answer.status === 200 && Array.isArray(answer.body?.results))
        setBudgets(answer.body.results);
    });
  }, [org]);
  return (
    <>
      <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
        {fm(bvm.budget)}
        <Select
          aria-label={fm(bvm.budget)}
          value={params.budget || DEFAULT}
          onValueChange={(value) => set("budget", value === DEFAULT ? "" : value)}
          options={[
            { value: DEFAULT, label: fm(bvm.defaultBudget) },
            ...budgets.map((b) => ({
              value: b.id,
              label: fm(bvm.budgetOption, { name: b.name, status: fm(STATUS_MESSAGES[b.status]) }),
            })),
          ]}
        />
      </label>
      <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
        {fm(bvm.project)}
        <Input
          className="w-32"
          value={params.project ?? ""}
          placeholder={fm(bvm.projectHint)}
          onChange={(e) => set("project", e.target.value)}
        />
      </label>
      <Switch
        checked={params.by_project === "true"}
        onCheckedChange={(on) => set("by_project", on ? "true" : "false")}
        label={fm(bvm.byProject)}
      />
    </>
  );
}

export function VarianceRule() {
  const fm = useFormatMessage();
  return (
    <p className="text-sm text-fg-muted" data-variance-rule="">
      {fm(bvm.rule)}
    </p>
  );
}

/** The budget lines query of a budget figure's drill column; null for any other figure. */
export function budgetDrill(query: Record<string, string>): {
  budget: string;
  params: { account: string; from?: string; to?: string; project?: string };
} | null {
  if (query.kind !== "budget" || !query.budget || !query.account) return null;
  return {
    budget: query.budget,
    params: { account: query.account, from: query.from, to: query.to, project: query.project },
  };
}

export function BudgetLinesDrawer({
  org,
  budget,
  params,
  onClose,
}: {
  org: string;
  budget: string;
  params: { account: string; from?: string; to?: string; project?: string };
  onClose: () => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [result, setResult] = useState<BudgetLines | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    void budgetsApi.lines(org, budget, params).then((answer) => {
      if (cancelled) return;
      if (answer.status === 200 && Array.isArray(answer.body?.lines)) setResult(answer.body);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
    // params is a fresh object per render of the parent; its values are the dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [org, budget, params.account, params.from, params.to, params.project, attempt]);

  const money = (amount: string) => formatMoney(amount, { locale });
  const month = (value: string) => monthLabel(value, locale);
  return (
    <Drawer
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(bvm.linesTitle, {
        account: result ? `${result.account.code} · ${result.account.name}` : params.account,
      })}
      description={
        result
          ? fm(bvm.linesSummary, {
              budget: result.budget.name,
              count: result.count,
              total: money(result.total),
            })
          : undefined
      }
      closeLabel={fm(bvm.close)}
      size="lg"
    >
      {failed ? (
        <ErrorState
          title={fm(bvm.failed)}
          retryLabel={fm(bvm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={3}
        />
      ) : result ? (
        <div className="flex flex-col gap-3">
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-budget-lines="">
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="py-1 text-start">
                    {fm(bvm.month)}
                  </th>
                  <th scope="col" className="py-1 text-start">
                    {fm(bvm.project)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(bvm.amount)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.lines.map((line) => (
                  <tr
                    key={`${line.month}-${line.project?.code ?? ""}`}
                    className="border-t border-border"
                  >
                    <td className="py-1">{month(line.month)}</td>
                    <td className="py-1">{line.project?.code ?? fm(bvm.noProject)}</td>
                    <td className="py-1 text-end tabular-nums">{money(line.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Link className="text-sm font-semibold underline" href={result.grid_url}>
            {fm(bvm.openGrid)}
          </Link>
        </div>
      ) : null}
    </Drawer>
  );
}
