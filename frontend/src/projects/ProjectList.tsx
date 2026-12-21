"use client";

/**
 * Projects list (J-01-T09), `/o/:org/projects`: the organisation's projects as **cards or a
 * table** (the choice remembered on the device), search on code, name and customer, status chips
 * with their counts (Active by default; Archived only when chosen) and each project's whole-life
 * revenue, costs and margin with its **health colour** — green at or above the target margin,
 * amber below it, red below zero, always printed with the percentage and a word. A card or row
 * opens the project page. "New project" opens the create dialog. Without the Accounting product
 * the list shows the package panel (402), never a redirect.
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  formatMoney,
  Input,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import { PROJECT_STATUSES, projectsApi, type ProjectList as Page, type ProjectStatus } from "./api";
import { HealthChip, STATUS_MESSAGES } from "./Health";
import { pm } from "./messages";
import { NewProjectDialog } from "./NewProjectDialog";

export type ProjectView = "cards" | "table";
export const VIEW_KEY = "numo9.projects.view";
/** The card's health stripe (the chip next to it always says it in words). */
const STRIPE = {
  good: "bg-fg-success",
  warning: "bg-fg-warning",
  danger: "bg-fg-danger",
  none: "bg-border",
} as const;

function storedView(): ProjectView {
  if (typeof window === "undefined") return "cards";
  return window.localStorage.getItem(VIEW_KEY) === "table" ? "table" : "cards";
}

export function ProjectList({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (amount: string) => formatMoney(amount, { locale });
  const [view, setView] = useState<ProjectView>("cards");
  const [status, setStatus] = useState<ProjectStatus>("active");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState<Page | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);

  useEffect(() => setView(storedView()), []);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      void projectsApi.list(org, { status, q: search.trim() }).then((result) => {
        if (cancelled) return;
        const decision = result.status === 402 ? decisionFromError(result.body) : null;
        if (decision) {
          setGated(decision);
          setState("ready");
        } else if (result.status === 200 && Array.isArray(result.body?.results)) {
          setPage(result.body);
          setState("ready");
        } else {
          setState("error");
        }
      });
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, status, search, attempt]);

  const choose = (next: ProjectView) => {
    setView(next);
    window.localStorage.setItem(VIEW_KEY, next);
  };

  if (gated) return <GatedPanel decision={gated} />;

  const rows = page?.results ?? [];
  const url = (id: string) => `/o/${org}/projects/${id}`;
  const target = (pct: string | null) =>
    pct === null ? fm(pm.noTarget) : fm(pm.target, { pct: String(Number(pct)) });

  return (
    <section className="flex flex-col gap-4" aria-labelledby="projects-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="projects-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(pm.title)}
        </h1>
        <div className="flex items-center gap-2">
          <div role="group" aria-label={fm(pm.view)} className="flex gap-1">
            {(["cards", "table"] as const).map((option) => (
              <Button
                key={option}
                variant={view === option ? "primary" : "secondary"}
                size="sm"
                aria-pressed={view === option}
                onClick={() => choose(option)}
              >
                {fm(option === "cards" ? pm.cards : pm.table)}
              </Button>
            ))}
          </div>
          <Link className="text-sm font-semibold underline" href={`/o/${org}/projects/timesheets`}>
            {fm(pm.timesheet)}
          </Link>
          <Button onClick={() => setCreating(true)}>{fm(pm.newProject)}</Button>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          aria-label={fm(pm.search)}
          placeholder={fm(pm.search)}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="w-72"
        />
        <div role="group" aria-label={fm(pm.statuses)} className="flex flex-wrap gap-2">
          {PROJECT_STATUSES.map((value) => (
            <Button
              key={value}
              size="sm"
              variant={status === value ? "primary" : "secondary"}
              aria-pressed={status === value}
              onClick={() => setStatus(value)}
            >
              {fm(pm.statusChip, {
                status: fm(STATUS_MESSAGES[value]),
                count: page?.counts?.[value] ?? 0,
              })}
            </Button>
          ))}
        </div>
      </div>

      {state === "error" ? (
        <ErrorState
          title={fm(pm.failed)}
          retryLabel={fm(pm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "ready" && rows.length === 0 ? (
        search.trim() ? (
          <EmptyState title={fm(pm.noResults, { search: search.trim() })} compact />
        ) : (
          <EmptyState
            title={fm(pm.emptyTitle)}
            body={fm(pm.emptyBody)}
            actions={[
              <Button key="new" onClick={() => setCreating(true)}>
                {fm(pm.newProject)}
              </Button>,
            ]}
          />
        )
      ) : view === "cards" ? (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3" data-view="cards">
          {rows.map((project) => (
            <li key={project.id}>
              <Link
                href={url(project.id)}
                data-project-card={project.code}
                className="flex h-full flex-col gap-3 rounded-md border border-border bg-surface p-4 hover:bg-surface-muted focus-visible:outline-2 focus-visible:outline-border-focus"
              >
                <span
                  aria-hidden="true"
                  className={`h-1.5 rounded-full ${STRIPE[project.actual.health]}`}
                />
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-bold text-fg-muted">{project.code}</span>
                  <Badge>{project.status_label}</Badge>
                </div>
                <div>
                  <p className="text-base font-bold">{project.name}</p>
                  <p className="text-sm text-fg-muted">
                    {project.customer?.name ?? fm(pm.internal)}
                  </p>
                </div>
                <dl className="grid grid-cols-3 items-end gap-2 text-sm">
                  <div>
                    <dt className="text-xs text-fg-muted">{fm(pm.revenue)}</dt>
                    <dd className="font-semibold tabular-nums">{money(project.actual.revenue)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-fg-muted">{fm(pm.costs)}</dt>
                    <dd className="font-semibold tabular-nums">{money(project.actual.cost)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-fg-muted">{fm(pm.margin)}</dt>
                    <dd>
                      <HealthChip figures={project.actual} />
                    </dd>
                  </div>
                </dl>
                <p className="text-xs text-fg-muted">{target(project.target_margin_pct)}</p>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-view="table">
            <thead>
              <tr className="border-b border-border text-start text-xs text-fg-muted">
                <th scope="col" className="p-2 text-start">
                  {fm(pm.code)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(pm.name)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(pm.customer)}
                </th>
                <th scope="col" className="p-2 text-start">
                  {fm(pm.status)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(pm.revenue)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(pm.costs)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(pm.margin)}
                </th>
                <th scope="col" className="p-2 text-end">
                  {fm(pm.targetMargin)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((project) => (
                <tr key={project.id} className="border-b border-border">
                  <td className="p-2">
                    <Link href={url(project.id)} className="font-semibold text-fg-link underline">
                      {project.code}
                    </Link>
                  </td>
                  <td className="p-2">{project.name}</td>
                  <td className="p-2">{project.customer?.name ?? fm(pm.internal)}</td>
                  <td className="p-2">{project.status_label}</td>
                  <td className="p-2 text-end tabular-nums">{money(project.actual.revenue)}</td>
                  <td className="p-2 text-end tabular-nums">{money(project.actual.cost)}</td>
                  <td className="p-2 text-end">
                    <HealthChip figures={project.actual} />
                  </td>
                  <td className="p-2 text-end tabular-nums">
                    {project.target_margin_pct === null
                      ? fm(pm.none)
                      : fm(pm.marginPct, { pct: String(Number(project.target_margin_pct)) })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <NewProjectDialog
        org={org}
        open={creating}
        onOpenChange={setCreating}
        onCreated={(project) => {
          window.location.assign(url(project.id));
        }}
      />
    </section>
  );
}
