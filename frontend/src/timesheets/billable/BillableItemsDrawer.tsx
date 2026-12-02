"use client";

/**
 * Billable items picker (J-03-T08): a drawer inside the invoice editor listing the customer's
 * approved billable time and billable expenses not yet invoiced, grouped by project › task (or
 * Expenses) › entries with select all (the whole list or a project), filters (project, up to a
 * date, time and/or expenses), the grouping of the lines (per entry, task, day or one summary
 * line), a mark-up on expenses, and the **running total** — the server's dry run of the same pull,
 * so it equals the lines added. Items in another currency are listed with the reason and can't be
 * chosen. Another person billing an item first: the refusal is shown and the list reloaded.
 */
import {
  Button,
  Checkbox,
  Drawer,
  ErrorState,
  Input,
  SkeletonText,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { Invoice } from "@/sales/invoices/api";

import {
  GROUPINGS,
  billableApi,
  hoursText,
  type BillableItem,
  type BillableList,
  type Grouping,
  type PullResult,
} from "./api";
import { bm } from "./messages";

export interface BillableItemsDrawerProps {
  org: string;
  /** The draft invoice the items go on (saved before the drawer opens). */
  invoiceId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The invoice as the server answered after the lines were added. */
  onAdded: (invoice: Invoice, lines: number) => void;
  /** A project to start on ("Invoice unbilled" from the project page). */
  project?: string;
  /** Debounce of the running total's dry run (ms). */
  delay?: number;
}

const GROUP_LABELS = {
  entry: bm.groupEntry,
  task: bm.groupTask,
  day: bm.groupDay,
  summary: bm.groupSummary,
} as const;

interface Group {
  project: BillableItem["project"];
  sections: { key: string; label: string; items: BillableItem[] }[];
}

function groupItems(items: readonly BillableItem[], expenses: string, noTask: string): Group[] {
  const projects = new Map<string, Group>();
  for (const item of items) {
    let group = projects.get(item.project.id);
    if (!group) {
      group = { project: item.project, sections: [] };
      projects.set(item.project.id, group);
    }
    const key = item.kind === "time" ? `task:${item.task?.id ?? ""}` : "expenses";
    const label = item.kind === "time" ? (item.task?.name ?? noTask) : expenses;
    let section = group.sections.find((s) => s.key === key);
    if (!section) {
      section = { key, label, items: [] };
      group.sections.push(section);
    }
    section.items.push(item);
  }
  return [...projects.values()];
}

export function BillableItemsDrawer({
  org,
  invoiceId,
  open,
  onOpenChange,
  onAdded,
  project: initialProject = "",
  delay = 250,
}: Readonly<BillableItemsDrawerProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [list, setList] = useState<BillableList | null>(null);
  const [failed, setFailed] = useState(false);
  const [project, setProject] = useState(initialProject);
  const [until, setUntil] = useState("");
  const [kinds, setKinds] = useState("time,expenses");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [grouping, setGrouping] = useState<Grouping>("entry");
  const [markup, setMarkup] = useState("0");
  const [preview, setPreview] = useState<PullResult | null>(null);
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState("");
  const [projects, setProjects] = useState<BillableItem["project"][]>([]);

  const load = useCallback(async () => {
    if (!invoiceId) return;
    setFailed(false);
    const answer = await billableApi.list(org, invoiceId, { project, until, kinds });
    if (answer.status !== 200) {
      setFailed(true);
      return;
    }
    setList(answer.body);
    const keys = new Set(answer.body.items.filter((i) => i.addable).map((i) => i.key));
    setSelected((current) => new Set([...current].filter((key) => keys.has(key))));
    // The project filter offers every project seen (a filtered list keeps the others).
    setProjects((current) => {
      const seen = new Map(current.map((p) => [p.id, p]));
      for (const i of answer.body.items) seen.set(i.project.id, i.project);
      return [...seen.values()];
    });
  }, [org, invoiceId, project, until, kinds]);

  useEffect(() => {
    if (open) void load();
  }, [open, load]);
  useEffect(() => {
    if (open) setProject(initialProject);
  }, [open, initialProject]);

  const items = useMemo(() => list?.items ?? [], [list]);
  const addable = useMemo(() => items.filter((i) => i.addable), [items]);
  const chosen = useMemo(() => addable.filter((i) => selected.has(i.key)), [addable, selected]);
  const markupValue = /^\d+(\.\d{1,2})?$/.test(markup.trim()) ? markup.trim() : null;

  // The running total: the server's dry run of the same pull (debounced).
  useEffect(() => {
    if (!open || !invoiceId) return;
    if (!chosen.length || markupValue === null) {
      setPreview(null);
      setPending(false);
      return;
    }
    let live = true;
    setPending(true);
    const timer = setTimeout(() => {
      void billableApi
        .pull(org, invoiceId, {
          items: chosen.map((i) => i.key),
          grouping,
          markup_pct: markupValue,
          dry_run: true,
        })
        .then((answer) => {
          if (!live) return;
          setPending(false);
          setPreview(answer.status === 200 ? answer.body : null);
        });
    }, delay);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [org, invoiceId, open, chosen, grouping, markupValue, delay]);

  const toggle = (keys: string[], on: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      for (const key of keys) {
        if (on) next.add(key);
        else next.delete(key);
      }
      return next;
    });

  const add = async () => {
    if (!invoiceId || !chosen.length || markupValue === null || busy) return;
    setBusy(true);
    setRefusal("");
    const answer = await billableApi.pull(org, invoiceId, {
      items: chosen.map((i) => i.key),
      grouping,
      markup_pct: markupValue,
    });
    setBusy(false);
    if (answer.status === 201 && answer.body.invoice) {
      setSelected(new Set());
      setPreview(null);
      onAdded(answer.body.invoice, answer.body.lines.length);
      onOpenChange(false);
      return;
    }
    if (answer.status === 409) {
      setRefusal(fm(bm.alreadyBilled));
      await load();
      return;
    }
    setRefusal(typeof answer.body?.detail === "string" ? answer.body.detail : fm(bm.failed));
  };

  const groups = useMemo(() => groupItems(items, fm(bm.expenses), fm(bm.noTask)), [items, fm]);
  const money = (amount: string) => formatMoney(amount, { locale });
  const minutes = chosen.reduce((sum, i) => sum + i.minutes, 0);
  const allChosen = addable.length > 0 && chosen.length === addable.length;
  const lines = preview?.lines.length ?? 0;
  const select =
    "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";

  const footer = (
    <div className="flex flex-wrap items-center justify-between gap-3" data-billable-footer="">
      <div className="flex flex-col text-sm">
        <span className="font-semibold">
          {fm(bm.summary, { count: chosen.length, hours: hoursText(minutes), lines })}
        </span>
        <span role="status" className="font-semibold tabular-nums" data-running-total="">
          {pending
            ? fm(bm.calculating)
            : fm(bm.runningTotal, { amount: money(preview?.total ?? "0") })}
        </span>
      </div>
      <div className="flex gap-2">
        <Button type="button" onClick={() => onOpenChange(false)}>
          {fm(bm.cancel)}
        </Button>
        <Button
          type="button"
          variant="primary"
          disabled={busy || pending || !preview || !lines}
          onClick={() => void add()}
        >
          {busy ? fm(bm.adding) : fm(bm.add, { lines })}
        </Button>
      </div>
    </div>
  );

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={fm(bm.title, { customer: list?.invoice.customer.name ?? "" })}
      description={fm(bm.intro, { currency: list?.invoice.currency ?? "" })}
      closeLabel={fm(bm.close)}
      size="lg"
      footer={footer}
    >
      <div className="flex flex-col gap-4" data-billable-picker="">
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(bm.project)}
            <select className={select} value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">{fm(bm.allProjects)}</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {fm(bm.projectLabel, { code: p.code, name: p.name })}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(bm.until)}
            <Input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {fm(bm.kinds)}
            <select className={select} value={kinds} onChange={(e) => setKinds(e.target.value)}>
              <option value="time,expenses">{fm(bm.kindsBoth)}</option>
              <option value="time">{fm(bm.kindsTime)}</option>
              <option value="expenses">{fm(bm.kindsExpenses)}</option>
            </select>
          </label>
        </div>

        {failed ? (
          <ErrorState
            title={fm(bm.loadFailed)}
            retryLabel={fm(bm.retry)}
            onRetry={() => void load()}
          />
        ) : !list ? (
          <SkeletonText lines={5} />
        ) : !items.length ? (
          <p className="text-sm text-fg-muted">{fm(bm.empty)}</p>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-2 border-b border-border pb-2 text-sm font-semibold">
              <Checkbox
                id={`${ids}-all`}
                checked={allChosen}
                disabled={!addable.length}
                onCheckedChange={(checked) =>
                  toggle(
                    addable.map((i) => i.key),
                    checked === true,
                  )
                }
              />
              <label htmlFor={`${ids}-all`}>{fm(bm.selectAll, { count: addable.length })}</label>
            </div>
            {groups.map((group) => {
              const own = group.sections.flatMap((s) => s.items).filter((i) => i.addable);
              const label = fm(bm.projectLabel, {
                code: group.project.code,
                name: group.project.name,
              });
              return (
                <section key={group.project.id} aria-label={label} className="flex flex-col gap-1">
                  <div className="flex items-center gap-2 bg-surface-subtle p-1 text-sm font-semibold">
                    <Checkbox
                      aria-label={fm(bm.selectProject, { project: group.project.code })}
                      checked={own.length > 0 && own.every((i) => selected.has(i.key))}
                      disabled={!own.length}
                      onCheckedChange={(checked) =>
                        toggle(
                          own.map((i) => i.key),
                          checked === true,
                        )
                      }
                    />
                    <span>{label}</span>
                  </div>
                  {group.sections.map((section) => (
                    <div key={section.key} className="flex flex-col">
                      <span className="ps-8 text-xs font-bold text-fg-muted">{section.label}</span>
                      <ul className="flex flex-col">
                        {section.items.map((item) => {
                          const what = [item.who, item.description].filter(Boolean).join(" — ");
                          return (
                            <li
                              key={item.key}
                              className="grid grid-cols-[2rem_6rem_1fr_4rem_6rem] items-start gap-2 py-1 text-sm"
                              data-billable-item={item.key}
                            >
                              <Checkbox
                                className="ms-2"
                                aria-label={fm(bm.selectItem, { what, date: item.date })}
                                checked={selected.has(item.key)}
                                disabled={!item.addable}
                                onCheckedChange={(checked) => toggle([item.key], checked === true)}
                              />
                              <span className="tabular-nums">{item.date}</span>
                              <span>
                                {what || item.source}
                                {item.problems.map((p) => (
                                  <span key={p.code} className="block text-xs text-fg-danger">
                                    {p.message}
                                  </span>
                                ))}
                              </span>
                              <span className="text-end tabular-nums">
                                {item.kind === "time" ? hoursText(item.minutes) : ""}
                              </span>
                              <span className="text-end tabular-nums">
                                {item.currency === list.invoice.currency
                                  ? money(item.cost)
                                  : formatMoney(item.cost, { locale, currency: item.currency })}
                              </span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))}
                </section>
              );
            })}
          </div>
        )}

        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-semibold">{fm(bm.grouping)}</legend>
          <div className="flex flex-wrap gap-4">
            {GROUPINGS.map((value) => (
              <label key={value} className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name={`${ids}-grouping`}
                  value={value}
                  checked={grouping === value}
                  onChange={() => setGrouping(value)}
                />
                {fm(GROUP_LABELS[value])}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="flex max-w-xs flex-col gap-1 text-sm font-medium">
          {fm(bm.markup)}
          <Input
            inputMode="decimal"
            value={markup}
            invalid={markupValue === null}
            onChange={(e) => setMarkup(e.target.value)}
          />
        </label>
        {refusal ? (
          <p role="alert" className="text-sm font-semibold text-fg-danger">
            {refusal}
          </p>
        ) : null}
      </div>
    </Drawer>
  );
}
