"use client";

/**
 * Console → Leads (Q-02-T08): the website's enquiries, newest first, with filters (type, status,
 * province, name / email / company), a status and an assignee select on every row (saved at once,
 * audited by the API, announced politely), paging, and "Export CSV" — a link to the export with
 * the same filters, so the file holds exactly the rows of the list. A lead opened from the team
 * notification (`?lead=<id>`) is highlighted. Only Platform owners reach it (the API answers 403
 * to anyone else; the console nav shows the area only with platform.leads.manage).
 */
import { Badge, EmptyState, ErrorState, formatDate } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  getAssignees,
  getLeads,
  LEAD_STATUSES,
  LEAD_TYPES,
  leadsExportUrl,
  updateLead,
  type LeadFilters,
  type LeadPage,
  type LeadPerson,
  type LeadRow,
  type LeadStatus,
  type LeadType,
} from "./api";
import { m } from "./messages";

const TYPE_LABELS: Record<LeadType, MessageDescriptor> = {
  contact: m.typeContact,
  demo: m.typeDemo,
  partner: m.typePartner,
  newsletter: m.typeNewsletter,
};

const STATUS_LABELS: Record<LeadStatus, MessageDescriptor> = {
  new: m.statusNew,
  contacted: m.statusContacted,
  qualified: m.statusQualified,
  won: m.statusWon,
  lost: m.statusLost,
  spam: m.statusSpam,
};

const PROVINCES = ["AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"];

const EMPTY_FILTERS: LeadFilters = { type: "", status: "", province: "", q: "" };

const field =
  "h-9 rounded-md border border-border-strong bg-surface px-2 text-sm text-fg focus-visible:outline-2 focus-visible:outline-border-focus";

export function LeadsScreen({ highlight = null }: { highlight?: string | null }) {
  const fm = useFormatMessage();
  const ids = { type: useId(), status: useId(), province: useId(), q: useId() };
  const [draft, setDraft] = useState<LeadFilters>(EMPTY_FILTERS);
  const [filters, setFilters] = useState<LeadFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<LeadPage | null>(null);
  const [people, setPeople] = useState<LeadPerson[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [announce, setAnnounce] = useState("");

  useEffect(() => {
    let cancelled = false;
    void getLeads(filters, page).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setData(result.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [filters, page, attempt]);

  useEffect(() => {
    void getAssignees().then((result) => {
      if (result.status === 200) setPeople(result.body);
    });
  }, []);

  const apply = (event: FormEvent) => {
    event.preventDefault();
    setPage(1);
    setFilters(draft);
  };

  const replaced = (row: LeadRow) =>
    setData((current) =>
      current
        ? { ...current, results: current.results.map((r) => (r.id === row.id ? row : r)) }
        : current,
    );

  const option = (value: string, label: string) => (
    <option key={value} value={value}>
      {label}
    </option>
  );

  return (
    <div className="flex flex-col gap-6" data-console-leads="">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex max-w-2xl flex-col gap-1">
          <h1 className="page-title">{fm(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <a
            href={leadsExportUrl(filters)}
            download
            data-testid="leads-export"
            className="n9-press inline-flex h-9 items-center rounded-[0.8125rem] border border-border px-3 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(m.export)}
          </a>
          <span className="text-xs text-fg-muted">{fm(m.exportHint)}</span>
        </div>
      </div>
      <form
        aria-label={fm(m.filters)}
        onSubmit={apply}
        className="flex flex-wrap items-end gap-3"
        role="search"
      >
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.type} className="text-xs font-semibold text-fg">
            {fm(m.type)}
          </label>
          <select
            id={ids.type}
            className={field}
            value={draft.type}
            onChange={(e) => setDraft({ ...draft, type: e.target.value })}
          >
            {option("", fm(m.all))}
            {LEAD_TYPES.map((t) => option(t, fm(TYPE_LABELS[t])))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.status} className="text-xs font-semibold text-fg">
            {fm(m.status)}
          </label>
          <select
            id={ids.status}
            className={field}
            value={draft.status}
            onChange={(e) => setDraft({ ...draft, status: e.target.value })}
          >
            {option("", fm(m.all))}
            {LEAD_STATUSES.map((s) => option(s, fm(STATUS_LABELS[s])))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.province} className="text-xs font-semibold text-fg">
            {fm(m.province)}
          </label>
          <select
            id={ids.province}
            className={field}
            value={draft.province}
            onChange={(e) => setDraft({ ...draft, province: e.target.value })}
          >
            {option("", fm(m.all))}
            {PROVINCES.map((p) => option(p, p))}
            {option("none", fm(m.noProvince))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.q} className="text-xs font-semibold text-fg">
            {fm(m.search)}
          </label>
          <input
            id={ids.q}
            type="search"
            className={`${field} w-56`}
            value={draft.q}
            onChange={(e) => setDraft({ ...draft, q: e.target.value })}
          />
        </div>
        <button
          type="submit"
          className="n9-press h-9 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {fm(m.apply)}
        </button>
      </form>
      <p role="status" className="sr-only">
        {announce}
      </p>
      {failed ? (
        <ErrorState
          title={fm(m.loadFailed)}
          retryLabel={fm(m.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={2}
        />
      ) : data && data.results.length === 0 ? (
        <EmptyState title={fm(m.empty)} body={fm(m.emptyBody)} compact />
      ) : data ? (
        <>
          <LeadsTable
            rows={data.results}
            people={people}
            highlight={highlight}
            onSaved={(row) => {
              replaced(row);
              setAnnounce(fm(m.saved, { name: row.name || row.email }));
            }}
            onFailed={(row) => setAnnounce(fm(m.saveFailed, { name: row.name || row.email }))}
          />
          <div className="flex flex-wrap items-center gap-4 text-sm text-fg-muted">
            <span data-testid="leads-count">
              {fm(m.showing, { count: data.count, page: data.page, pages: data.pages })}
            </span>
            {data.page > 1 ? (
              <button type="button" className="underline" onClick={() => setPage(page - 1)}>
                {fm(m.previous)}
              </button>
            ) : null}
            {data.page < data.pages ? (
              <button type="button" className="underline" onClick={() => setPage(page + 1)}>
                {fm(m.next)}
              </button>
            ) : null}
          </div>
        </>
      ) : null}
    </div>
  );
}

function LeadsTable({
  rows,
  people,
  highlight,
  onSaved,
  onFailed,
}: {
  rows: LeadRow[];
  people: LeadPerson[];
  highlight: string | null;
  onSaved: (row: LeadRow) => void;
  onFailed: (row: LeadRow) => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as "en-CA" | "fr-CA";

  const save = async (row: LeadRow, body: { status?: LeadStatus; assigned_to?: string | null }) => {
    const result = await updateLead(row.id, body);
    if (result.status === 200 && "id" in result.body) onSaved(result.body as LeadRow);
    else onFailed(row);
  };

  const th = "py-2 pe-3 text-start";
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-start text-sm">
        <caption className="sr-only">{fm(m.caption)}</caption>
        <thead>
          <tr className="border-b border-border text-fg-muted">
            <th scope="col" className={th}>
              {fm(m.received)}
            </th>
            <th scope="col" className={th}>
              {fm(m.type)}
            </th>
            <th scope="col" className={th}>
              {fm(m.person)}
            </th>
            <th scope="col" className={th}>
              {fm(m.company)}
            </th>
            <th scope="col" className={th}>
              {fm(m.province)}
            </th>
            <th scope="col" className={th}>
              {fm(m.source)}
            </th>
            <th scope="col" className={th}>
              {fm(m.status)}
            </th>
            <th scope="col" className={th}>
              {fm(m.assigned)}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const who = row.name || row.email || fm(m.anonymised);
            return (
              <tr
                key={row.id}
                data-lead={row.id}
                aria-current={highlight === row.id ? "true" : undefined}
                className={`border-b border-border align-top ${highlight === row.id ? "bg-surface-accent-subtle" : ""}`}
              >
                <td className="py-2 pe-3 whitespace-nowrap">
                  {formatDate(new Date(row.created_at), { locale, timeZone: "America/Toronto" })}
                </td>
                <td className="py-2 pe-3">
                  <Badge tone="neutral">{fm(TYPE_LABELS[row.type])}</Badge>
                </td>
                <td className="py-2 pe-3">
                  {row.anonymised ? (
                    <span className="text-fg-muted">{fm(m.anonymised)}</span>
                  ) : (
                    <>
                      <span className="block font-semibold text-fg">{row.name}</span>
                      <a href={`mailto:${row.email}`} className="text-fg underline">
                        {row.email}
                      </a>
                      {row.message ? (
                        <details className="mt-1 max-w-sm">
                          <summary className="cursor-pointer text-xs text-fg-muted">
                            {fm(m.messageLabel)}
                          </summary>
                          <p className="whitespace-pre-line text-xs">{row.message}</p>
                        </details>
                      ) : null}
                    </>
                  )}
                </td>
                <td className="py-2 pe-3">{row.company}</td>
                <td className="py-2 pe-3">{row.province}</td>
                <td className="py-2 pe-3 font-mono text-xs">{row.source}</td>
                <td className="py-2 pe-3">
                  <select
                    aria-label={fm(m.statusFor, { name: who })}
                    className={field}
                    value={row.status}
                    onChange={(e) => void save(row, { status: e.target.value as LeadStatus })}
                  >
                    {LEAD_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {fm(STATUS_LABELS[s])}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="py-2 pe-3">
                  <select
                    aria-label={fm(m.assignFor, { name: who })}
                    className={field}
                    value={row.assigned_to?.id ?? ""}
                    onChange={(e) => void save(row, { assigned_to: e.target.value || null })}
                  >
                    <option value="">{fm(m.nobody)}</option>
                    {people.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name || p.email}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
