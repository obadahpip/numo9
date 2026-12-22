"use client";

/**
 * Budget grid (K-04-T06, wireframe k04-124), `/o/:org/accounting/budgets/:id`: one row per
 * account × project and one money cell per month of the fiscal year, in the design-system
 * **LineGrid in constrained mode** — the rows are fixed (added with "Add rows", never by Enter),
 * cells take the whole keyboard map: Tab to the next month, Enter / ↓ to the next row, ↑ back,
 * forgiving amounts. The row total and the revenue / expenses / net month totals follow as you
 * type. **Fill helpers** act on the selected rows (copy last year's actuals, change by %, spread
 * an annual amount evenly or by last year's pattern): the server proposes the amounts, the grid
 * shows them, nothing is saved until **Save** (which replaces the grid; refused rows are listed
 * with the reason and nothing is written). Approve makes the budget read-only (Back to draft
 * reopens it); Export / Import XLSX round-trip the grid.
 */
import {
  Button,
  Dialog,
  ErrorState,
  formatMoney,
  Input,
  LineGrid,
  type AppLocale,
  type FeatureDecision,
  type LineColumn,
  type LineGridLabels,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { projectsApi, type Project } from "@/projects/api";

import {
  budgetsApi,
  refusalMessage,
  type Budget,
  type BudgetStatus,
  type FillHelper,
  type GridProblem,
  type ImportAnswer,
} from "./api";
import { StatusChip } from "./BudgetList";
import {
  addRows,
  applyAmounts,
  gridTotals,
  monthKey,
  toLines,
  toRows,
  withTotal,
  type BudgetLine,
  type NewRow,
} from "./grid";
import { BOOK_MESSAGES, VERSION_MESSAGES, bm } from "./messages";

/** "Jan 2026" for `2026-01-01` in the person's language. */
export function monthLabel(month: string, locale: string): string {
  const [year, number] = month.split("-").map(Number);
  return new Intl.DateTimeFormat(locale, {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year ?? 2000, (number ?? 1) - 1, 1)));
}

export function BudgetGrid({ org, id }: { org: string; id: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (amount: string) => formatMoney(amount, { locale });
  const [budget, setBudget] = useState<Budget | null>(null);
  const [months, setMonths] = useState<string[]>([]);
  const [lines, setLines] = useState<BudgetLine[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [problems, setProblems] = useState<GridProblem[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    const result = await budgetsApi.grid(org, id);
    const decision = result.status === 402 ? decisionFromError(result.body) : null;
    if (decision) {
      setGated(decision);
      return;
    }
    if (result.status !== 200 || !Array.isArray(result.body?.rows)) {
      setState("error");
      return;
    }
    setBudget(result.body.budget);
    setMonths(result.body.months);
    setLines(toLines(result.body));
    setDirty(false);
    setProblems([]);
    setState("ready");
  }, [org, id]);

  useEffect(() => {
    void load();
  }, [load, attempt]);

  const width = months.length;
  const editable = Boolean(budget?.editable);
  const totals = useMemo(() => gridTotals(lines, width), [lines, width]);

  const change = (next: BudgetLine[]) => {
    setLines(next.map((line) => withTotal(line, width)));
    setDirty(true);
    setMessage("");
  };

  const toggle = (lineId: string, on: boolean) =>
    setSelected((current) => (on ? [...current, lineId] : current.filter((x) => x !== lineId)));

  const columns: LineColumn[] = useMemo(
    () => [
      {
        id: "select",
        header: fm(bm.fillTitle),
        kind: "custom",
        width: 44,
        render: ({ line, id: cellId }) => (
          <input
            id={cellId}
            type="checkbox"
            className="m-3"
            aria-label={fm(bm.select, { row: String((line as BudgetLine).accountLabel) })}
            checked={selected.includes(line.id)}
            onChange={(event) => toggle(line.id, event.target.checked)}
          />
        ),
      },
      { id: "accountLabel", header: fm(bm.account), kind: "text", readOnly: true, width: 220 },
      {
        id: "projectLabel",
        header: fm(bm.project),
        kind: "custom",
        width: 120,
        render: ({ line }) => (
          <span className="flex min-h-10 items-center px-2 text-sm text-fg-muted">
            {(line as BudgetLine).projectLabel || fm(bm.noProject)}
          </span>
        ),
      },
      ...months.map((month, i): LineColumn => ({
        id: monthKey(i),
        header: monthLabel(month, locale),
        kind: "money",
        width: 112,
      })),
      { id: "total", header: fm(bm.total), kind: "money", readOnly: true, width: 128 },
    ],
    [months, locale, selected, fm],
  );

  const labels: LineGridLabels = {
    grid: fm(bm.gridLabel),
    addLine: fm(bm.addRows),
    removeLine: () => "",
    moveLine: () => "",
    cell: (column, line) => fm(bm.cell, { column, line }),
    columns: fm(bm.version),
    actions: fm(bm.status),
    totals: fm(bm.totals),
    moved: () => "",
  };

  const save = async () => {
    if (!budget) return;
    setBusy(true);
    const result = await budgetsApi.saveGrid(org, budget.id, toRows(lines, width));
    setBusy(false);
    if (result.status === 200) {
      setLines(toLines(result.body));
      setBudget(result.body.budget);
      setDirty(false);
      setProblems([]);
      setMessage(fm(bm.saved));
    } else if (result.status === 400 && Array.isArray(result.body?.problems)) {
      setProblems(result.body.problems);
    } else {
      setMessage(refusalMessage(result.body) ?? fm(bm.saveFailed));
    }
  };

  const setStatus = async (status: BudgetStatus) => {
    if (!budget) return;
    setBusy(true);
    const result = await budgetsApi.update(org, budget.id, { status });
    setBusy(false);
    if (result.status === 200) {
      setBudget(result.body);
      setMessage("");
    } else setMessage(refusalMessage(result.body) ?? fm(bm.saveFailed));
  };

  if (gated) return <GatedPanel decision={gated} />;
  if (state === "error")
    return (
      <ErrorState
        title={fm(bm.loadFailed)}
        retryLabel={fm(bm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  if (!budget) return null;

  return (
    <section className="flex flex-col gap-4" aria-labelledby="budget-title">
      <Link className="text-sm text-fg-link underline" href={`/o/${org}/accounting/budgets`}>
        {fm(bm.back)}
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h1 id="budget-title" className="text-2xl font-semibold tracking-tight text-fg">
            {budget.name}
          </h1>
          <span className="text-sm text-fg-muted">
            {[
              fm(bm.fiscalYearValue, { year: budget.fiscal_year }),
              fm(VERSION_MESSAGES[budget.version]),
              fm(BOOK_MESSAGES[budget.book]),
            ].join(" · ")}
          </span>
          <StatusChip budget={budget} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            className="text-sm font-semibold underline"
            href={`/o/${org}/reports/budget-vs-actual?budget=${budget.id}`}
          >
            {fm(bm.report)}
          </Link>
          <a
            className="text-sm font-semibold underline"
            href={budgetsApi.exportUrl(org, budget.id)}
            download
          >
            {fm(bm.exportXlsx)}
          </a>
          {budget.status === "draft" ? (
            <Button
              variant="secondary"
              disabled={busy || dirty}
              onClick={() => void setStatus("approved")}
            >
              {fm(bm.approve)}
            </Button>
          ) : (
            <Button variant="secondary" disabled={busy} onClick={() => void setStatus("draft")}>
              {fm(bm.reopen)}
            </Button>
          )}
          {budget.status !== "archived" ? (
            <Button
              variant="secondary"
              disabled={busy || dirty}
              onClick={() => void setStatus("archived")}
            >
              {fm(bm.archive)}
            </Button>
          ) : null}
        </div>
      </div>
      {!editable ? (
        <p role="note" className="rounded-md bg-surface-muted p-3 text-sm">
          {fm(bm.locked, { status: budget.status_label.toLowerCase() })}
        </p>
      ) : (
        <FillBar
          org={org}
          budget={budget}
          lines={lines}
          selected={selected}
          width={width}
          onFilled={(next, count) => {
            change(next);
            setMessage(fm(bm.fillPreview, { rows: count }));
          }}
        />
      )}
      {lines.length === 0 ? <p className="text-sm text-fg-muted">{fm(bm.noRows)}</p> : null}
      <LineGrid
        lines={lines}
        onChange={(next) => change(next as BudgetLine[])}
        columns={columns}
        newLine={() => ({ id: "unused" })}
        labels={labels}
        locale={locale}
        minLines={0}
        readOnly={!editable}
        constrained
      />
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" aria-label={fm(bm.totals)}>
          <tbody>
            <tr data-net="">
              <th scope="row" className="py-2 text-start font-semibold">
                {fm(bm.net)}
              </th>
              {totals.net.map((value, i) => (
                <td key={monthKey(i)} className="px-2 py-2 text-end tabular-nums">
                  <span className="sr-only">{monthLabel(months[i] ?? "", locale)} </span>
                  {money(value)}
                </td>
              ))}
              <td className="px-2 py-2 text-end font-semibold tabular-nums" data-net-total="">
                {money(totals.netTotal)}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{fm(bm.keyboardHint)}</p>
      {problems.length ? (
        <div role="alert" className="rounded-md border border-border-danger p-3 text-sm">
          <p className="font-semibold">{fm(bm.problems)}</p>
          <ul className="list-disc ps-5">
            {problems.map((p) => (
              <li key={`${p.row}-${p.code}`}>{p.message}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {editable ? (
          <>
            <Button variant="secondary" onClick={() => setAdding(true)}>
              {fm(bm.addRows)}
            </Button>
            <ImportControl org={org} budget={budget} onImported={() => setAttempt((n) => n + 1)} />
            <Button className="ms-auto" disabled={busy || !dirty} onClick={() => void save()}>
              {fm(bm.save)}
            </Button>
          </>
        ) : null}
        <p role="status" data-save-state="" className="text-sm text-fg-muted">
          {dirty ? fm(bm.unsaved) : message}
        </p>
      </div>
      {adding ? (
        <AddRowsDialog
          org={org}
          onClose={() => setAdding(false)}
          onAdd={(rows) => {
            change(addRows(lines, rows, width));
            setAdding(false);
          }}
        />
      ) : null}
    </section>
  );
}

function FillBar({
  org,
  budget,
  lines,
  selected,
  width,
  onFilled,
}: {
  org: string;
  budget: Budget;
  lines: BudgetLine[];
  selected: string[];
  width: number;
  onFilled: (lines: BudgetLine[], count: number) => void;
}) {
  const fm = useFormatMessage();
  const [percent, setPercent] = useState("5");
  const [total, setTotal] = useState("");
  const [error, setError] = useState("");
  const chosen = lines.filter((line) => selected.includes(line.id));

  const run = async (helper: FillHelper) => {
    setError("");
    const rows = toRows(chosen, width);
    const result = await budgetsApi.fill(org, budget.id, {
      helper,
      rows,
      percent: helper === "percent" ? percent : undefined,
      total: helper.startsWith("spread") && total.trim() ? total.replace(/[\s,]/g, "") : undefined,
    });
    if (result.status === 200 && Array.isArray(result.body?.rows)) {
      onFilled(applyAmounts(lines, result.body.rows, width), result.body.rows.length);
    } else setError(refusalMessage(result.body) ?? fm(bm.saveFailed));
  };

  const disabled = chosen.length === 0;
  return (
    <fieldset className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface-subtle p-3">
      <legend className="px-1 text-sm font-semibold">{fm(bm.fillTitle)}</legend>
      <Button
        size="sm"
        variant="secondary"
        disabled={disabled}
        onClick={() => void run("copy_actuals")}
      >
        {fm(bm.fillCopy)}
      </Button>
      <label className="flex flex-col gap-1 text-xs font-medium">
        {fm(bm.fillPercentValue)}
        <Input
          className="w-24"
          inputMode="decimal"
          value={percent}
          onChange={(e) => setPercent(e.target.value)}
        />
      </label>
      <Button size="sm" variant="secondary" disabled={disabled} onClick={() => void run("percent")}>
        {fm(bm.fillPercent)}
      </Button>
      <label className="flex flex-col gap-1 text-xs font-medium">
        {fm(bm.fillTotal)}
        <Input
          className="w-40"
          inputMode="decimal"
          value={total}
          onChange={(e) => setTotal(e.target.value)}
        />
      </label>
      <Button
        size="sm"
        variant="secondary"
        disabled={disabled}
        onClick={() => void run("spread_even")}
      >
        {fm(bm.fillEven)}
      </Button>
      <Button
        size="sm"
        variant="secondary"
        disabled={disabled}
        onClick={() => void run("spread_seasonal")}
      >
        {fm(bm.fillSeasonal)}
      </Button>
      {disabled ? <p className="text-xs text-fg-muted">{fm(bm.fillNothing)}</p> : null}
      {error ? (
        <p role="alert" className="text-xs text-fg-danger">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

function ImportControl({
  org,
  budget,
  onImported,
}: {
  org: string;
  budget: Budget;
  onImported: () => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState<ImportAnswer | null>(null);
  const [error, setError] = useState("");

  const check = async (chosen: File) => {
    setFile(chosen);
    setError("");
    const result = await budgetsApi.importFile(org, budget.id, chosen, false);
    if (result.status === 200) setChecked(result.body);
    else setError(refusalMessage(result.body) ?? fm(bm.saveFailed));
  };
  const apply = async () => {
    if (!file) return;
    const result = await budgetsApi.importFile(org, budget.id, file, true);
    if (result.status === 200 && result.body.written) {
      setChecked(null);
      setFile(null);
      onImported();
    } else if (result.status === 200) setChecked(result.body);
    else setError(refusalMessage(result.body) ?? fm(bm.saveFailed));
  };

  return (
    <div className="flex flex-col gap-1 text-sm">
      <label className="flex items-center gap-2">
        {fm(bm.importXlsx)}
        <input
          type="file"
          accept=".xlsx,.xlsm,.csv"
          onChange={(event) => {
            const chosen = event.target.files?.[0];
            if (chosen) void check(chosen);
          }}
        />
      </label>
      {checked && checked.problems.length === 0 ? (
        <div className="flex items-center gap-2">
          <span>
            {fm(bm.importChecked, {
              rows: checked.rows,
              lines: checked.lines,
              total: formatMoney(checked.total, { locale }),
            })}
          </span>
          <Button size="sm" onClick={() => void apply()}>
            {fm(bm.importApply)}
          </Button>
        </div>
      ) : null}
      {checked && checked.problems.length ? (
        <ul role="alert" className="list-disc ps-5 text-fg-danger">
          {checked.problems.map((p) => (
            <li key={`${p.row}-${p.code}`}>
              {fm(bm.importProblem, { row: p.row, message: p.message })}
            </li>
          ))}
        </ul>
      ) : null}
      {error ? (
        <p role="alert" className="text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function AddRowsDialog({
  org,
  onClose,
  onAdd,
}: {
  org: string;
  onClose: () => void;
  onAdd: (rows: NewRow[]) => void;
}) {
  const fm = useFormatMessage();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [project, setProject] = useState("");

  useEffect(() => {
    void accountsApi.list(org, "active").then((answer) => {
      if (answer.status === 200)
        setAccounts(
          answer.body.results.filter((a) => a.type === "revenue" || a.type === "expense"),
        );
    });
    void projectsApi.list(org, {}).then((answer) => {
      if (answer.status === 200) setProjects(answer.body.results);
    });
  }, [org]);

  const add = () => {
    const picked = projects.find((p) => p.code === project);
    onAdd(
      accounts
        .filter((a) => chosen.includes(a.code))
        .map((a) => ({
          account: a.code,
          accountLabel: `${a.code} · ${a.name}`,
          accountType: a.type as "revenue" | "expense",
          project: picked?.code ?? "",
          projectLabel: picked?.code ?? "",
        })),
    );
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(bm.addRowsTitle)}
      closeLabel={fm(bm.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(bm.cancel)}
          </Button>
          <Button disabled={chosen.length === 0} onClick={add}>
            {fm(bm.add)}
          </Button>
        </>
      }
    >
      <label className="flex flex-col gap-1 text-sm font-medium">
        {fm(bm.addRowsProject)}
        <select
          className="min-h-10 rounded-sm border border-border bg-surface px-2"
          value={project}
          onChange={(e) => setProject(e.target.value)}
        >
          <option value="">{fm(bm.noProject)}</option>
          {projects.map((p) => (
            <option key={p.id} value={p.code}>
              {fm(bm.codeName, { code: p.code, name: p.name })}
            </option>
          ))}
        </select>
      </label>
      <fieldset className="mt-3 flex max-h-80 flex-col gap-1 overflow-y-auto">
        <legend className="text-sm font-semibold">{fm(bm.addRowsAccounts)}</legend>
        {accounts.map((a) => (
          <label key={a.id} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={chosen.includes(a.code)}
              onChange={(e) =>
                setChosen((current) =>
                  e.target.checked ? [...current, a.code] : current.filter((c) => c !== a.code),
                )
              }
            />
            {fm(bm.codeName, { code: a.code, name: a.name })}
          </label>
        ))}
      </fieldset>
    </Dialog>
  );
}
