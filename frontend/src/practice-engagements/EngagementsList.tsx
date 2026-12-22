"use client";

import { Button, Checkbox, formatMoney, INPUT_BASE, Input, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  BOARD_STATUSES,
  engagementsApi,
  type Engagement,
  type ListFilters,
  type SavedView,
} from "./api";
import { statusText } from "./EngagementsBoard";
import { m } from "./messages";

/** Shown for an empty cell. */
const NONE = "\u2014";

export interface EngagementsListProps {
  practice: string;
  engagements: Engagement[];
  filters: ListFilters;
  onFilters: (filters: ListFilters) => void;
  onOpen: (engagement: Engagement) => void;
}

/**
 * Engagements list (O-02-T13, wireframe o02-611): filters client, status (several), only mine,
 * due on or before and a search box (all applied by the server); the person's saved views —
 * stored on the server (personal) — load and save the filters.
 */
export function EngagementsList({
  practice,
  engagements,
  filters,
  onFilters,
  onOpen,
}: EngagementsListProps) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [views, setViews] = useState<SavedView[]>([]);
  const [viewName, setViewName] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [clients, setClients] = useState<{ id: string; name: string }[]>([]);
  const id = useId();

  useEffect(() => {
    void engagementsApi.views(practice).then((result) => {
      if (result.status === 200) setViews(result.body.views);
    });
  }, [practice]);
  useEffect(() => {
    // Clients seen in the unfiltered list stay offered while filtering.
    setClients((known) => {
      const all = new Map(known.map((c) => [c.id, c]));
      engagements.forEach((e) => all.set(e.organisation.id, e.organisation));
      return [...all.values()].sort((a, b) => a.name.localeCompare(b.name));
    });
  }, [engagements]);

  const statuses = filters.status ?? [];
  const toggleStatus = (status: string, on: boolean) =>
    onFilters({
      ...filters,
      status: on ? [...statuses, status] : statuses.filter((s) => s !== status),
    });

  const save = async () => {
    const result = await engagementsApi.saveView(practice, viewName, filters);
    if (result.status === 201) {
      setViews((known) => [...known.filter((v) => v.id !== result.body.id), result.body]);
      setAnnouncement(t(m.viewSaved, { name: result.body.name }));
      setViewName("");
    }
  };

  return (
    <div className="flex flex-col gap-3" data-engagements-list="">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.savedView)}
          <select
            className={`${INPUT_BASE} border-border`}
            value=""
            onChange={(event) => {
              const chosen = views.find((v) => v.id === event.target.value);
              if (chosen) onFilters(chosen.filters);
            }}
          >
            <option value="">{t(m.noView)}</option>
            {views.map((view) => (
              <option key={view.id} value={view.id}>
                {view.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.viewName)}
          <Input value={viewName} onChange={(event) => setViewName(event.target.value)} />
        </label>
        <Button variant="secondary" disabled={!viewName.trim()} onClick={() => void save()}>
          {t(m.saveView)}
        </Button>
      </div>
      <fieldset
        className="flex flex-wrap items-end gap-3 rounded-md border border-border p-3"
        aria-label={t(m.filters)}
      >
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.search)}
          <Input
            type="search"
            value={filters.q ?? ""}
            onChange={(event) => onFilters({ ...filters, q: event.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterOrganisation)}
          <select
            className={`${INPUT_BASE} border-border`}
            value={filters.organisation ?? ""}
            onChange={(event) => onFilters({ ...filters, organisation: event.target.value })}
          >
            <option value="">{t(m.allClients)}</option>
            {clients.map((client) => (
              <option key={client.id} value={client.id}>
                {client.name}
              </option>
            ))}
          </select>
        </label>
        <label htmlFor={`${id}-due`} className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.filterDue)}
          <Input
            id={`${id}-due`}
            type="date"
            value={filters.due_before ?? ""}
            onChange={(event) => onFilters({ ...filters, due_before: event.target.value })}
          />
        </label>
        <Checkbox
          label={t(m.filterMine)}
          checked={filters.staff === "me"}
          onCheckedChange={(checked) =>
            onFilters({ ...filters, staff: checked === true ? "me" : "" })
          }
        />
        <div role="group" aria-label={t(m.filterStatus)} className="flex flex-wrap gap-2">
          {[...BOARD_STATUSES, "cancelled" as const].map((status) => (
            <Checkbox
              key={status}
              label={statusText(t, status)}
              checked={statuses.includes(status)}
              onCheckedChange={(checked) => toggleStatus(status, checked === true)}
            />
          ))}
        </div>
      </fieldset>
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {engagements.length === 0 ? (
        <p className="text-sm text-fg-muted">{t(m.noMatch)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead className="bg-surface-subtle text-start text-fg-muted">
              <tr>
                {[m.colNumber, m.colClient, m.colServices, m.colStatus, m.colOwner, m.colDue].map(
                  (column) => (
                    <th key={column.id} scope="col" className="px-3 py-2 text-start font-semibold">
                      {t(column)}
                    </th>
                  ),
                )}
                <th scope="col" className="px-3 py-2 text-end font-semibold">
                  {t(m.colAmount)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {t(m.colBilled)}
                </th>
              </tr>
            </thead>
            <tbody>
              {engagements.map((row) => (
                <tr key={row.id} className="border-t border-border">
                  <td className="px-3 py-2">
                    <button
                      type="button"
                      className="font-semibold text-fg underline"
                      onClick={() => onOpen(row)}
                    >
                      {row.number}
                    </button>
                    <span className="block text-xs text-fg-muted">{row.title}</span>
                  </td>
                  <td className="px-3 py-2">{row.organisation.name}</td>
                  <td className="px-3 py-2">{row.services.join(", ")}</td>
                  <td className="px-3 py-2">{statusText(t, row.status)}</td>
                  <td className="px-3 py-2">{row.owner?.name ?? NONE}</td>
                  <td className="px-3 py-2 tabular-nums">{row.due_date ?? NONE}</td>
                  <td className="px-3 py-2 text-end tabular-nums">
                    {formatMoney(row.total, { locale, currency: "CAD" })}
                  </td>
                  <td className="px-3 py-2">
                    {row.invoice?.number || (row.invoice ? t(m.status_billed) : NONE)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
