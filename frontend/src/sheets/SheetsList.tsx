"use client";

/**
 * Sheets list (L-01-T14, wireframe l01-140), `/o/:org/accounting/sheets`: the organisation's
 * working papers — search by name, filters by period (a month that overlaps the sheet's period),
 * tag and template origin (Blank or a template, L-03) — with name (opens the workspace), period,
 * tags, template, tab count and the last update with who. "New sheet" asks for the name, the
 * period and tags. Without the Accounting product the list shows the package panel (402).
 */
import {
  Button,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  formatDate,
  formatDateTime,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import { refusalMessage, sheetsApi, type Workbook, type WorkbookFilters } from "./api";
import { ImportXlsx } from "./ImportXlsx";
import { sm } from "./messages";
import { tm } from "./templateMessages";

type Row = Workbook & { tab_count?: number };

export function SheetsList({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const [filters, setFilters] = useState<WorkbookFilters>({});
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [templates, setTemplates] = useState<string[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);

  // The name search waits for a pause in typing.
  useEffect(() => {
    const timer = setTimeout(
      () => setFilters((f) => ({ ...f, q: query.trim() || undefined })),
      250,
    );
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    let cancelled = false;
    void sheetsApi.list(org, filters).then((result) => {
      if (cancelled) return;
      const decision = result.status === 402 ? decisionFromError(result.body) : null;
      if (decision) setGated(decision);
      else if (result.status === 200 && Array.isArray(result.body?.results)) {
        setRows(result.body.results);
        setTags(result.body.tags ?? []);
        setTemplates(result.body.templates ?? []);
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, filters, attempt]);

  if (gated) return <GatedPanel decision={gated} />;
  const filtered = Boolean(filters.q || filters.period || filters.tag || filters.template);
  const date = (iso: string | null) => (iso ? formatDate(iso, { locale }) : "");
  const field = "flex flex-col gap-1 text-sm font-medium";
  const select = "min-h-10 rounded-sm border border-border bg-surface px-2";

  return (
    <section className="flex flex-col gap-4" aria-labelledby="sheets-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="sheets-title" className="text-2xl font-semibold tracking-tight text-fg">
          {fm(sm.listTitle)}
        </h1>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            className="text-sm font-semibold text-fg-link underline"
            href={`/o/${org}/accounting/sheets/templates`}
          >
            {fm(tm.fromTemplate)}
          </Link>
          <Button onClick={() => setCreating(true)}>{fm(sm.newSheet)}</Button>
        </div>
      </div>
      <ImportXlsx org={org} />
      <div className="flex flex-wrap items-end gap-3" role="search">
        <label className={field}>
          {fm(sm.search)}
          <Input type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <label className={field}>
          {fm(sm.period)}
          <Input
            type="month"
            value={filters.period ?? ""}
            onChange={(event) =>
              setFilters((f) => ({ ...f, period: event.target.value || undefined }))
            }
          />
        </label>
        <label className={field}>
          {fm(sm.tag)}
          <select
            className={select}
            value={filters.tag ?? ""}
            onChange={(event) =>
              setFilters((f) => ({ ...f, tag: event.target.value || undefined }))
            }
          >
            <option value="">{fm(sm.anyTag)}</option>
            {tags.map((tag) => (
              <option key={tag} value={tag}>
                {tag}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(sm.template)}
          <select
            className={select}
            value={filters.template ?? ""}
            onChange={(event) =>
              setFilters((f) => ({ ...f, template: event.target.value || undefined }))
            }
          >
            <option value="">{fm(sm.anyTemplate)}</option>
            <option value="blank">{fm(sm.blankSheet)}</option>
            {templates.map((template) => (
              <option key={template} value={template}>
                {template}
              </option>
            ))}
          </select>
        </label>
        {filtered ? (
          <Button
            variant="secondary"
            onClick={() => {
              setQuery("");
              setFilters({});
            }}
          >
            {fm(sm.clearFilters)}
          </Button>
        ) : null}
      </div>
      {state === "error" ? (
        <ErrorState
          title={fm(sm.listFailed)}
          retryLabel={fm(sm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "loading" ? null : rows && rows.length === 0 ? (
        filtered ? (
          <p role="status" className="text-sm">
            {fm(sm.noMatch)}
          </p>
        ) : (
          <EmptyState
            title={fm(sm.empty)}
            body={fm(sm.emptyBody)}
            actions={[
              <Button key="new" onClick={() => setCreating(true)}>
                {fm(sm.newSheet)}
              </Button>,
            ]}
          />
        )
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border-strong text-xs text-fg-muted">
                  <th scope="col" className="py-2 text-start">
                    {fm(sm.name)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(sm.period)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(sm.tags)}
                  </th>
                  <th scope="col" className="py-2 text-start">
                    {fm(sm.template)}
                  </th>
                  <th scope="col" className="py-2 text-end">
                    {fm(sm.tabsCount)}
                  </th>
                  <th scope="col" className="py-2 text-start ps-4">
                    {fm(sm.updated)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {(rows ?? []).map((row) => (
                  <tr key={row.id} className="border-b border-border" data-sheet-row={row.id}>
                    <td className="py-2">
                      <Link
                        className="font-semibold text-fg-link underline"
                        href={`/o/${org}/accounting/sheets/${row.id}`}
                      >
                        {row.name}
                      </Link>
                    </td>
                    <td className="py-2">
                      {row.period_start || row.period_end
                        ? fm(sm.periodRange, {
                            start: date(row.period_start),
                            end: date(row.period_end),
                          })
                        : null}
                    </td>
                    <td className="py-2">{row.tags.join(", ")}</td>
                    <td className="py-2">{row.template_origin || fm(sm.blankSheet)}</td>
                    <td className="py-2 text-end tabular-nums">
                      {row.tab_count ?? row.tabs.length}
                    </td>
                    <td className="py-2 ps-4">
                      {row.updated_by
                        ? fm(sm.updatedBy, {
                            when: formatDateTime(row.updated_at, { locale }),
                            name: row.updated_by,
                          })
                        : formatDateTime(row.updated_at, { locale })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p role="status" className="text-xs text-fg-muted">
            {fm(sm.listCount, { shown: rows?.length ?? 0 })}
          </p>
        </>
      )}
      <NewSheetDialog
        org={org}
        open={creating}
        onOpenChange={setCreating}
        onCreated={(id) => router.push(`/o/${org}/accounting/sheets/${id}`)}
      />
    </section>
  );
}

export function NewSheetDialog({
  org,
  open,
  onOpenChange,
  onCreated,
}: {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (id: string) => void;
}) {
  const fm = useFormatMessage();
  const [name, setName] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [tags, setTags] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const helpId = useId();
  const field = "flex flex-col gap-1 text-sm font-medium";

  const submit = async () => {
    setBusy(true);
    setError("");
    const result = await sheetsApi.create(org, {
      name,
      period_start: start || null,
      period_end: end || null,
      tags: tags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
    });
    setBusy(false);
    if (result.status === 201) onCreated(result.body.id);
    else setError(refusalMessage(result.body) ?? fm(sm.createFailed));
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(sm.newSheet)}
      closeLabel={fm(sm.close)}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(sm.cancel)}
          </Button>
          <Button onClick={() => void submit()} disabled={busy}>
            {fm(sm.create)}
          </Button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={`${field} sm:col-span-2`}>
          {fm(sm.name)}
          <Input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label className={field}>
          {fm(sm.periodStart)}
          <Input type="date" value={start} onChange={(event) => setStart(event.target.value)} />
        </label>
        <label className={field}>
          {fm(sm.periodEnd)}
          <Input type="date" value={end} onChange={(event) => setEnd(event.target.value)} />
        </label>
        <div className={`${field} sm:col-span-2`}>
          <label className={field}>
            {fm(sm.tags)}
            <Input
              value={tags}
              aria-describedby={helpId}
              onChange={(event) => setTags(event.target.value)}
            />
          </label>
          <span id={helpId} className="text-xs font-normal text-fg-muted">
            {fm(sm.tagsHelp)}
          </span>
        </div>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}
