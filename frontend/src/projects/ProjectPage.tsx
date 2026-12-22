"use client";

/**
 * Project page (J-01-T09), `/o/:org/projects/:id`: the header (code · name, customer, dates,
 * target, status menu), the figures **Budget · Actual · Remaining · Margin %** (the margin card
 * takes the health colour, with the percentage and a word), **budget vs actual** for a date
 * range (this month by default — the same numbers as the Project P&L report) and the tasks with
 * their estimates. **Every figure drills to its lines**: revenue and costs open the panel of the
 * lines behind them (total = the figure), each line linking to its invoice, bill, claim or journal.
 */
import { Button, formatMoney, Input, type AppLocale, type FeatureDecision } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { ProjectUnbilled } from "@/timesheets/billable/ProjectUnbilled";

import {
  PROJECT_STATUSES,
  projectsApi,
  refusalMessage,
  type FigureKind,
  type Project,
  type ProjectLines,
  type ProjectPnl,
  type ProjectStatus,
} from "./api";
import { HealthChip, STATUS_MESSAGES, useHealthLabel } from "./Health";
import { pm } from "./messages";

function monthRange(today = new Date()): { from: string; to: string } {
  const pad = (n: number) => String(n).padStart(2, "0");
  const y = today.getFullYear();
  const m = today.getMonth() + 1;
  const last = new Date(y, m, 0).getDate();
  return { from: `${y}-${pad(m)}-01`, to: `${y}-${pad(m)}-${pad(last)}` };
}

const HEALTH_CARD = {
  good: "border-border-success bg-surface-success-subtle",
  warning: "border-fg-warning bg-surface-warning-subtle",
  danger: "border-border-danger bg-surface-danger-subtle",
  none: "border-border bg-surface",
} as const;

export function ProjectPage({
  org,
  id,
  initialRange,
}: {
  org: string;
  id: string;
  initialRange?: { from: string; to: string };
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const healthLabel = useHealthLabel();
  const money = (amount: string) => formatMoney(amount, { locale });
  const [project, setProject] = useState<Project | null>(null);
  const [missing, setMissing] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [range, setRange] = useState(initialRange ?? monthRange());
  const [pnl, setPnl] = useState<ProjectPnl | null>(null);
  const [drill, setDrill] = useState<{
    kind: FigureKind;
    label: string;
    body: ProjectLines;
  } | null>(null);
  const [message, setMessage] = useState("");
  const [task, setTask] = useState({ name: "", estimate_hours: "", rate: "" });

  const load = useCallback(() => {
    void projectsApi.get(org, id).then((r) => {
      const decision = r.status === 402 ? decisionFromError(r.body) : null;
      if (decision) setGated(decision);
      else if (r.status === 200) setProject(r.body);
      else setMissing(true);
    });
  }, [org, id]);
  useEffect(load, [load]);

  useEffect(() => {
    if (range.from && range.to && range.to < range.from) return;
    void projectsApi.pnl(org, id, range).then((r) => {
      if (r.status === 200) setPnl(r.body);
    });
  }, [org, id, range, project?.status]);

  const open = async (kind: FigureKind, label: string, scope: { from?: string; to?: string }) => {
    const r = await projectsApi.lines(org, id, { kind, ...scope });
    if (r.status === 200) setDrill({ kind, label, body: r.body });
  };

  const changeStatus = async (status: ProjectStatus) => {
    const r = await projectsApi.update(org, id, { status });
    if (r.status === 200) {
      setProject((current) => (current ? { ...current, ...r.body } : r.body));
      setMessage(fm(pm.statusChanged, { status: fm(STATUS_MESSAGES[status]) }));
    } else {
      setMessage(refusalMessage(r.body) ?? fm(pm.saveFailed));
    }
  };

  const addTask = async () => {
    const r = await projectsApi.addTask(org, id, {
      name: task.name,
      estimate_hours: task.estimate_hours || null,
      rate: task.rate || null,
    });
    if (r.status === 201) {
      setTask({ name: "", estimate_hours: "", rate: "" });
      load();
    } else {
      setMessage(refusalMessage(r.body) ?? fm(pm.saveFailed));
    }
  };

  const removeTask = async (taskId: string) => {
    const r = await projectsApi.removeTask(org, id, taskId);
    if (r.status === 204) load();
  };

  if (gated) return <GatedPanel decision={gated} />;
  if (missing) return <p role="alert">{fm(pm.notFound)}</p>;
  if (!project) return null;

  const life = pnl?.life ?? project.actual;
  const figure = (kind: FigureKind, label: string, amount: string, scope = range) => (
    <button
      type="button"
      className="font-semibold text-fg-link tabular-nums underline"
      aria-label={fm(pm.showLines, { figure: label, amount: money(amount) })}
      onClick={() => void open(kind, label, scope)}
    >
      {fm(pm.drillFigure, { amount: money(amount) })}
    </button>
  );
  const card = "flex flex-col gap-1 rounded-md border p-4";

  return (
    <section className="flex flex-col gap-6" aria-labelledby="project-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <Link href={`/o/${org}/projects`} className="text-sm text-fg-link underline">
            {fm(pm.back)}
          </Link>
          <h1 id="project-title" className="text-2xl font-semibold tracking-tight text-fg">
            {fm(pm.heading, { code: project.code, name: project.name })}
          </h1>
          <p className="max-w-3xl text-sm text-fg-muted">
            {[
              project.customer?.name ?? fm(pm.internal),
              [project.start_date, project.end_date].filter(Boolean).join(" – "),
              project.target_margin_pct === null
                ? fm(pm.noTarget)
                : fm(pm.target, { pct: String(Number(project.target_margin_pct)) }),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm font-medium">
          {fm(pm.status)}
          <select
            className="min-h-10 rounded-sm border border-border bg-surface px-2"
            value={project.status}
            onChange={(e) => void changeStatus(e.target.value as ProjectStatus)}
          >
            {PROJECT_STATUSES.map((value) => (
              <option key={value} value={value}>
                {fm(STATUS_MESSAGES[value])}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p role="status" className="text-sm">
        {message}
      </p>
      {project.status === "completed" ? (
        <p className="rounded-md bg-surface-warning-subtle p-3 text-sm">{fm(pm.completedNote)}</p>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4" data-header-figures="">
        <div className={`${card} border-border`}>
          <span className="text-xs font-bold text-fg-muted">{fm(pm.budget)}</span>
          <span className="text-2xl font-semibold tracking-tight tabular-nums">
            {money(project.budget_revenue)}
          </span>
          <span className="text-xs text-fg-muted">
            {fm(pm.budgetSub, { cost: money(project.budget_cost) })}
          </span>
        </div>
        <div className={`${card} border-border`}>
          <span className="text-xs font-bold text-fg-muted">{fm(pm.actual)}</span>
          <span className="text-2xl font-semibold tracking-tight">
            {figure("cost", fm(pm.costs), life.cost, { from: "", to: "" })}
          </span>
          <span className="text-xs text-fg-muted">{fm(pm.actualSub)}</span>
        </div>
        <div className={`${card} border-border`}>
          <span className="text-xs font-bold text-fg-muted">{fm(pm.remaining)}</span>
          <span className="text-2xl font-semibold tracking-tight tabular-nums">
            {money(pnl?.budget.remaining_cost ?? project.budget_cost)}
          </span>
          <span className="text-xs text-fg-muted">{fm(pm.remainingSub)}</span>
        </div>
        <div className={`${card} ${HEALTH_CARD[life.health]}`} data-health={life.health}>
          <span className="text-xs font-bold text-fg-muted">{fm(pm.marginTitle)}</span>
          <span className="text-2xl font-semibold tracking-tight tabular-nums">
            {life.margin_pct === null ? fm(pm.none) : fm(pm.marginPct, { pct: life.margin_pct })}
          </span>
          <span className="text-xs">{healthLabel(life.health)}</span>
        </div>
      </div>

      {/* J-03-T08: unbilled time and expenses, and "Invoice unbilled". */}
      <ProjectUnbilled org={org} project={id} />

      <div className="flex flex-col gap-4 xl:flex-row xl:items-start">
        <section className="flex flex-1 flex-col gap-3" aria-labelledby="bva-title">
          <div className="flex flex-wrap items-end gap-3">
            <h2 id="bva-title" className="text-lg font-bold">
              {fm(pm.budgetVsActual)}
            </h2>
            <label className="flex flex-col text-xs">
              {fm(pm.from)}
              <Input
                type="date"
                value={range.from}
                onChange={(e) => setRange((r) => ({ ...r, from: e.target.value }))}
              />
            </label>
            <label className="flex flex-col text-xs">
              {fm(pm.to)}
              <Input
                type="date"
                value={range.to}
                onChange={(e) => setRange((r) => ({ ...r, to: e.target.value }))}
              />
            </label>
          </div>
          {pnl ? (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" data-budget-vs-actual="">
                <thead>
                  <tr className="border-b border-border text-xs text-fg-muted">
                    <th scope="col" className="p-2 text-start">
                      {fm(pm.figure)}
                    </th>
                    <th scope="col" className="p-2 text-end">
                      {fm(pm.budget)}
                    </th>
                    <th scope="col" className="p-2 text-end">
                      {fm(pm.actual)}
                    </th>
                    <th scope="col" className="p-2 text-end">
                      {fm(pm.remainingColumn)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b border-border">
                    <th scope="row" className="p-2 text-start font-normal">
                      {fm(pm.revenue)}
                    </th>
                    <td className="p-2 text-end tabular-nums">{money(pnl.budget.revenue)}</td>
                    <td className="p-2 text-end">
                      {figure("revenue", fm(pm.revenue), pnl.pnl.revenue)}
                    </td>
                    <td className="p-2 text-end tabular-nums">
                      {money(pnl.budget.remaining_revenue)}
                    </td>
                  </tr>
                  <tr className="border-b border-border">
                    <th scope="row" className="p-2 text-start font-normal">
                      {fm(pm.directCosts)}
                    </th>
                    <td className="p-2 text-end tabular-nums">{money(pnl.budget.cost)}</td>
                    <td className="p-2 text-end">
                      {figure("cost", fm(pm.directCosts), pnl.pnl.direct_cost)}
                    </td>
                    <td className="p-2 text-end tabular-nums">
                      {money(pnl.budget.remaining_cost)}
                    </td>
                  </tr>
                  <tr className="border-b border-border">
                    <th scope="row" className="p-2 text-start font-normal">
                      {fm(pm.timeCost)}
                    </th>
                    <td className="p-2 text-end">{fm(pm.none)}</td>
                    <td className="p-2 text-end tabular-nums">{money(pnl.pnl.time_cost)}</td>
                    <td className="p-2 text-end">{fm(pm.none)}</td>
                  </tr>
                  <tr>
                    <th scope="row" className="p-2 text-start font-bold">
                      {fm(pm.margin)}
                    </th>
                    <td className="p-2 text-end font-bold tabular-nums">
                      {money(pnl.budget.margin)}
                    </td>
                    <td className="p-2 text-end font-bold tabular-nums" data-margin="">
                      {money(pnl.pnl.margin)} <HealthChip figures={pnl.pnl} />
                    </td>
                    <td className="p-2" />
                  </tr>
                </tbody>
              </table>
            </div>
          ) : null}
          {pnl && !pnl.time_cost_available ? (
            <p className="text-xs text-fg-muted">{fm(pm.timeCostLater)}</p>
          ) : null}
        </section>

        {drill ? (
          <section
            className="flex flex-col gap-2 rounded-md border border-border-strong p-4 xl:w-[28rem]"
            aria-labelledby="drill-title"
            data-drill={drill.kind}
          >
            <h2 id="drill-title" className="text-base font-bold">
              {fm(pm.linesTitle, {
                figure: drill.label,
                amount: money(drill.body.total),
                count: drill.body.count,
              })}
            </h2>
            {drill.body.lines.length === 0 ? (
              <p className="text-sm text-fg-muted">{fm(pm.noLines)}</p>
            ) : (
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-xs text-fg-muted">
                      <th scope="col" className="p-1 text-start">
                        {fm(pm.date)}
                      </th>
                      <th scope="col" className="p-1 text-start">
                        {fm(pm.source)}
                      </th>
                      <th scope="col" className="p-1 text-end">
                        {fm(pm.amount)}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {drill.body.lines.map((line, index) => (
                      <tr key={`${line.journal}-${index}`} className="border-t border-border">
                        <td className="p-1 whitespace-nowrap">{line.date}</td>
                        <td className="p-1">
                          <Link href={line.source.url} className="text-fg-link underline">
                            {[line.journal, line.contact || line.narration || line.description]
                              .filter(Boolean)
                              .join(" · ")}
                          </Link>
                        </td>
                        <td className="p-1 text-end tabular-nums">{money(line.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ) : null}
      </div>

      <section className="flex flex-col gap-3" aria-labelledby="tasks-title">
        <h2 id="tasks-title" className="text-lg font-bold">
          {fm(pm.tasks)}
        </h2>
        {project.tasks && project.tasks.length ? (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-fg-muted">
                  <th scope="col" className="p-2 text-start">
                    {fm(pm.task)}
                  </th>
                  <th scope="col" className="p-2 text-end">
                    {fm(pm.estimate)}
                  </th>
                  <th scope="col" className="p-2 text-end">
                    {fm(pm.rate)}
                  </th>
                  <th scope="col" className="p-2 text-end">
                    {fm(pm.estimateValue)}
                  </th>
                  <th scope="col" className="p-2">
                    <span className="sr-only">{fm(pm.actions)}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {project.tasks.map((t) => (
                  <tr key={t.id} className="border-b border-border">
                    <td className="p-2">{t.name}</td>
                    <td className="p-2 text-end tabular-nums">
                      {t.estimate_hours === null ? fm(pm.none) : Number(t.estimate_hours)}
                    </td>
                    <td className="p-2 text-end tabular-nums">
                      {t.rate === null ? fm(pm.none) : money(t.rate)}
                    </td>
                    <td className="p-2 text-end tabular-nums">
                      {t.estimate_value === null ? fm(pm.none) : money(t.estimate_value)}
                    </td>
                    <td className="p-2 text-end">
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={fm(pm.removeTask, { task: t.name })}
                        onClick={() => void removeTask(t.id)}
                      >
                        {fm(pm.removeGlyph)}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-fg-muted">{fm(pm.noTasks)}</p>
        )}
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void addTask();
          }}
        >
          <label className="flex flex-col text-xs">
            {fm(pm.task)}
            <Input value={task.name} onChange={(e) => setTask({ ...task, name: e.target.value })} />
          </label>
          <label className="flex flex-col text-xs">
            {fm(pm.estimate)}
            <Input
              inputMode="decimal"
              value={task.estimate_hours}
              onChange={(e) => setTask({ ...task, estimate_hours: e.target.value })}
            />
          </label>
          <label className="flex flex-col text-xs">
            {fm(pm.rate)}
            <Input
              inputMode="decimal"
              value={task.rate}
              onChange={(e) => setTask({ ...task, rate: e.target.value })}
            />
          </label>
          <Button type="submit" variant="secondary">
            {fm(pm.addTask)}
          </Button>
        </form>
      </section>
    </section>
  );
}
