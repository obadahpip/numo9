"use client";

/**
 * Fixed-asset import (I-01-T20), `/o/:org/accounting/fixed-assets/import`: choose a CSV or XLSX
 * file → "Review the file" runs a **dry run** (`POST assets/import`: the column mapping suggested
 * from the headers, the totals, every row's action with its changes or its problems per column;
 * nothing saved) → change the mapping and check again → "Import" applies exactly that. Rows
 * match by asset number, so a re-import makes 0 duplicates; opening accumulated amortization
 * brings in assets bought before the register's start date. A template CSV with the columns is
 * offered.
 */
import { Badge, Button } from "@numo9/ui";
import Link from "next/link";
import { useId, useState } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import { registerUrl } from "./api";
import { aim } from "./importMessages";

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

/** The template's header row (the import's field labels, English). */
export const TEMPLATE_HEADERS = [
  "Asset number",
  "Name",
  "Asset type",
  "Serial number",
  "Location",
  "Purchase date",
  "In-service date",
  "Cost",
  "Residual value",
  "Book method",
  "Book rate (%)",
  "Useful life (months)",
  "Convention",
  "CCA class",
  "Half-year rule",
  "Opening accumulated amortization",
  "Status",
];

export function templateHref(): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(`${TEMPLATE_HEADERS.join(",")}\r\n`)}`;
}

export function runAssetImport(
  org: string,
  file: File,
  options: { apply: boolean; columns?: Record<string, string> },
) {
  const form = new FormData();
  form.set("file", file);
  if (options.apply) form.set("apply", "true");
  if (options.columns) form.set("columns", JSON.stringify(options.columns));
  return apiRequest<ImportAnswer & Record<string, unknown>>(
    `/api/v1/o/${encodeURIComponent(org)}/assets/import`,
    { method: "POST", body: form },
  );
}

const TONE = { create: "success", update: "info", unchanged: "neutral", error: "danger" } as const;

export function AssetImportScreen({ org }: Readonly<{ org: string }>) {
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
    const result = await runAssetImport(org, file, { apply, columns: mapping });
    setBusy(false);
    if (result.status === 200 && Array.isArray(result.body.rows)) {
      setAnswer(result.body);
      setColumns(result.body.columns);
      return;
    }
    const reason = Object.values(result.body ?? {})
      .flat()
      .find((v): v is string => typeof v === "string");
    setProblem(fm(aim.failed, { reason: reason ?? "" }));
  };

  const labelOf = (key: string) => answer?.fields.find((f) => f.key === key)?.label ?? key;
  const text = (value: unknown) =>
    value === null || value === undefined || value === "" ? fm(aim.empty) : String(value);
  const toImport = answer ? (answer.counts.create ?? 0) + (answer.counts.update ?? 0) : 0;

  return (
    <div className="flex max-w-5xl flex-col gap-6" data-assets-import="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(aim.title)}</h1>
        <Link href={registerUrl(org)} className="text-sm text-fg-link underline">
          {fm(aim.back)}
        </Link>
      </div>
      <section className="flex flex-col gap-3 rounded-md border border-border p-4">
        <p className="text-sm text-fg-muted [overflow-wrap:anywhere]">{fm(aim.help)}</p>
        <a
          href={templateHref()}
          download="fixed-assets-template.csv"
          className="text-sm font-semibold underline"
        >
          {fm(aim.template)}
        </a>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {fm(aim.file)}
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
            {fm(aim.check)}
          </Button>
        </div>
        {problem ? (
          <p role="alert" className="text-sm text-fg-danger">
            {problem}
          </p>
        ) : null}
        {answer ? (
          <>
            <h2 className="text-base font-semibold text-fg">{fm(aim.mapping)}</h2>
            <ul className="grid gap-2 md:grid-cols-2">
              {answer.headers.map((header) => (
                <li key={header} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="w-48 max-w-full font-semibold break-words">{header}</span>
                  <select
                    aria-label={fm(aim.columnFor, { header })}
                    className="min-h-10 flex-1 rounded-md border border-border bg-surface px-2"
                    value={columns[header] ?? ""}
                    disabled={answer.applied}
                    onChange={(e) => setColumns({ ...columns, [header]: e.target.value })}
                  >
                    <option value="">{fm(aim.ignore)}</option>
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
              {fm(aim.totals, {
                create: answer.counts.create ?? 0,
                update: answer.counts.update ?? 0,
                unchanged: answer.counts.unchanged ?? 0,
                error: answer.counts.error ?? 0,
              })}
            </p>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" aria-labelledby={`${id}-rows`}>
                <caption id={`${id}-rows`} className="sr-only">
                  {fm(aim.rows)}
                </caption>
                <thead>
                  <tr className="border-b border-border text-fg-muted">
                    <th scope="col" className="py-2 text-start">
                      {fm(aim.row)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(aim.asset)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(aim.action)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(aim.details)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {answer.rows.map((r) => (
                    <tr
                      key={r.row}
                      className="border-b border-border align-top"
                      data-import-row={r.row}
                    >
                      <td className="py-2 tabular-nums">{r.row}</td>
                      <td className="py-2">{r.label || r.key}</td>
                      <td className="py-2">
                        <Badge tone={TONE[r.action]}>
                          {fm(aim.actionLabel, { action: r.action })}
                        </Badge>
                      </td>
                      <td className="py-2">
                        <ul>
                          {r.errors.map((e, i) => (
                            <li key={`e${i}`} className="text-fg-danger">
                              {e.field
                                ? fm(aim.fieldProblem, {
                                    field: labelOf(e.field),
                                    message: e.message,
                                  })
                                : e.message}
                            </li>
                          ))}
                          {Object.entries(r.changes).map(([field, [before, after]]) => (
                            <li key={field}>
                              {fm(aim.change, {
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
                {fm(aim.done)}
              </p>
            ) : (
              <div className="flex gap-2">
                <Button disabled={busy} onClick={() => void send(false, columns)}>
                  {fm(aim.recheck)}
                </Button>
                <Button
                  variant="primary"
                  disabled={busy || toImport === 0}
                  onClick={() => void send(true, columns)}
                >
                  {fm(aim.apply, { count: toImport })}
                </Button>
              </div>
            )}
          </>
        ) : null}
      </section>
    </div>
  );
}
