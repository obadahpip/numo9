"use client";

/**
 * Item import and export (H-01-T21), `/o/:org/inventory/items/import`. Export: the active items
 * as CSV or XLSX in the import's columns. Import: choose a file → "Review the file" runs a dry run
 * (suggested column mapping, totals, every row's action with its changes or problems; nothing
 * saved) → change the mapping and check again → "Import" applies exactly that.
 */
import { Badge, Button } from "@numo9/ui";
import Link from "next/link";
import { useId, useState } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import { imm } from "./importMessages";

export interface ImportRow {
  row: number;
  key: string;
  action: "create" | "update" | "unchanged" | "error";
  label: string;
  changes: Record<string, [unknown, unknown]>;
  errors: { field: string; code: string; message: string }[];
}

export interface ImportAnswer {
  applied: boolean;
  headers: string[];
  columns: Record<string, string>;
  fields: { key: string; label: string; match_key: boolean }[];
  counts: Record<ImportRow["action"], number>;
  rows: ImportRow[];
}

export function exportUrl(org: string, kind: "csv" | "xlsx"): string {
  return `/api/v1/o/${encodeURIComponent(org)}/inventory/items/export?kind=${kind}`;
}

export function runImport(
  org: string,
  file: File,
  options: { apply: boolean; columns?: Record<string, string> },
) {
  const form = new FormData();
  form.set("file", file);
  if (options.apply) form.set("apply", "true");
  if (options.columns) form.set("columns", JSON.stringify(options.columns));
  return apiRequest<ImportAnswer & Record<string, unknown>>(
    `/api/v1/o/${encodeURIComponent(org)}/inventory/items/import`,
    { method: "POST", body: form },
  );
}

const TONE = { create: "success", update: "info", unchanged: "neutral", error: "danger" } as const;

export function ImportItemsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [file, setFile] = useState<File | null>(null);
  const [answer, setAnswer] = useState<ImportAnswer | null>(null);
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (apply: boolean, mapping?: Record<string, string>) => {
    if (!file) return;
    setBusy(true);
    setProblem("");
    const result = await runImport(org, file, { apply, columns: mapping });
    setBusy(false);
    if (result.status === 200 && Array.isArray(result.body.rows)) {
      setAnswer(result.body);
      setColumns(result.body.columns);
      return;
    }
    const reason = Object.values(result.body ?? {})
      .flat()
      .find((v): v is string => typeof v === "string");
    setProblem(fm(imm.failed, { reason: reason ?? "" }));
  };

  const labelOf = (key: string) => answer?.fields.find((f) => f.key === key)?.label ?? key;
  const text = (value: unknown) =>
    value === null || value === undefined || value === "" ? fm(imm.empty) : String(value);
  const toImport = answer ? (answer.counts.create ?? 0) + (answer.counts.update ?? 0) : 0;

  return (
    <div className="flex max-w-5xl flex-col gap-6" data-items-import="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(imm.title)}</h1>
        <Link href={`/o/${org}/inventory/items`} className="text-sm text-fg-link underline">
          {fm(imm.back)}
        </Link>
      </div>
      <section className="flex flex-col gap-2 rounded-md border border-border p-4">
        <h2 className="text-lg font-semibold text-fg">{fm(imm.exportTitle)}</h2>
        <p className="text-sm text-fg">{fm(imm.exportBody)}</p>
        <div className="flex flex-wrap gap-3">
          <a href={exportUrl(org, "csv")} className="text-sm font-semibold underline" download>
            {fm(imm.exportCsv)}
          </a>
          <a href={exportUrl(org, "xlsx")} className="text-sm font-semibold underline" download>
            {fm(imm.exportXlsx)}
          </a>
        </div>
      </section>
      <section className="flex flex-col gap-3 rounded-md border border-border p-4">
        <h2 className="text-lg font-semibold text-fg">{fm(imm.importTitle)}</h2>
        <p className="text-sm text-fg-muted [overflow-wrap:anywhere]">{fm(imm.help)}</p>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {fm(imm.file)}
          <input
            className="max-w-full"
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setAnswer(null);
            }}
          />
        </label>
        <div>
          <Button variant="primary" disabled={!file || busy} onClick={() => void send(false)}>
            {fm(imm.check)}
          </Button>
        </div>
        {problem ? (
          <p role="alert" className="text-sm text-fg-danger">
            {problem}
          </p>
        ) : null}
        {answer ? (
          <>
            <h3 className="text-base font-semibold text-fg">{fm(imm.mapping)}</h3>
            <ul className="grid gap-2 md:grid-cols-2">
              {answer.headers.map((header) => (
                <li key={header} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="w-40 max-w-full font-semibold break-words">{header}</span>
                  <select
                    aria-label={fm(imm.columnFor, { header })}
                    className="min-h-10 flex-1 rounded-md border border-border bg-surface px-2"
                    value={columns[header] ?? ""}
                    disabled={answer.applied}
                    onChange={(e) => setColumns({ ...columns, [header]: e.target.value })}
                  >
                    <option value="">{fm(imm.ignore)}</option>
                    {answer.fields.map((f) => (
                      <option key={f.key} value={f.key}>
                        {f.label}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>
            <p role="status" className="text-sm font-semibold" data-import-totals="">
              {fm(imm.totals, {
                create: answer.counts.create ?? 0,
                update: answer.counts.update ?? 0,
                unchanged: answer.counts.unchanged ?? 0,
                error: answer.counts.error ?? 0,
              })}
            </p>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" aria-labelledby={`${id}-rows`}>
                <caption id={`${id}-rows`} className="sr-only">
                  {fm(imm.importTitle)}
                </caption>
                <thead>
                  <tr className="border-b border-border text-fg-muted">
                    <th scope="col" className="py-2 text-start">
                      {fm(imm.row)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(imm.item)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(imm.action)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(imm.details)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {answer.rows.map((r) => (
                    <tr key={r.row} className="border-b border-border align-top">
                      <td className="py-2 tabular-nums">{r.row}</td>
                      <td className="py-2">{r.label || r.key}</td>
                      <td className="py-2">
                        <Badge tone={TONE[r.action]}>
                          {fm(imm.actionLabel, { action: r.action })}
                        </Badge>
                      </td>
                      <td className="py-2">
                        <ul>
                          {r.errors.map((e, i) => (
                            <li key={`e${i}`} className="text-fg-danger">
                              {e.field
                                ? fm(imm.fieldProblem, {
                                    field: labelOf(e.field),
                                    message: e.message,
                                  })
                                : e.message}
                            </li>
                          ))}
                          {Object.entries(r.changes).map(([field, [before, after]]) => (
                            <li key={field}>
                              {fm(imm.change, {
                                field: labelOf(field),
                                before: text(before),
                                after: text(after),
                              })}
                            </li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {answer.applied ? (
              <p role="status" className="text-sm text-fg-success">
                {fm(imm.done)}
              </p>
            ) : (
              <div className="flex gap-2">
                <Button disabled={busy} onClick={() => void send(false, columns)}>
                  {fm(imm.recheck)}
                </Button>
                <Button
                  variant="primary"
                  disabled={busy || toImport === 0}
                  onClick={() => void send(true, columns)}
                >
                  {fm(imm.apply, { count: toImport })}
                </Button>
              </div>
            )}
          </>
        ) : null}
      </section>
    </div>
  );
}
