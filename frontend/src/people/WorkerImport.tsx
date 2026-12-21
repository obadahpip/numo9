"use client";

/**
 * Worker import (M-01-T15), `/o/:org/people/employees/import`: choose a CSV / Excel file →
 * "Review the file" runs a dry run on the server (nothing written) with the suggested mapping
 * (English and French headers; the export's headers map back) → adjust the mapping and check again
 * → the report: totals and every row with its action (new / update / no change / error), the
 * changed fields (a SIN only as "masked") and the reasons with the row number → Import applies the
 * same work. Re-importing the same file reports no change.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { importWorkers, type ImportAnswer } from "./api";
import { imm } from "./messages";

export function WorkerImport({ org }: { org: string }) {
  const fm = useFormatMessage();
  const fileId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [answer, setAnswer] = useState<ImportAnswer | null>(null);
  const [columns, setColumns] = useState<Record<string, string> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (apply: boolean) => {
    if (!file) return;
    setBusy(true);
    setError("");
    const result = await importWorkers(org, file, columns, apply);
    setBusy(false);
    if (result.status === 200) {
      setAnswer(result.body);
      setColumns(result.body.columns);
    } else {
      const body = result.body as unknown as Record<string, string[]>;
      setError(
        fm(imm.failed, {
          reason: Object.values(body ?? {})
            .flat()
            .join(" "),
        }),
      );
    }
  };

  const changing = answer ? answer.counts.create + answer.counts.update : 0;
  const labels = Object.fromEntries((answer?.fields ?? []).map((f) => [f.key, f.label]));

  return (
    <div className="flex max-w-5xl flex-col gap-5" data-worker-import="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(imm.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(imm.intro)}</p>
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1">
          <label htmlFor={fileId} className="text-sm font-medium text-fg">
            {fm(imm.file)}
          </label>
          <input
            id={fileId}
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setAnswer(null);
              setColumns(null);
            }}
          />
        </div>
        <Button onClick={() => void send(false)} disabled={!file || busy}>
          {fm(imm.check)}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      {answer ? (
        <>
          <section className="flex flex-col gap-2" aria-label={fm(imm.mapping)}>
            <h2 className="text-base font-semibold text-fg">{fm(imm.mapping)}</h2>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full max-w-2xl text-sm">
                <thead>
                  <tr>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.column)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.field)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {answer.headers.map((header) => (
                    <tr key={header} className="border-t border-border">
                      <td className="py-1">{header}</td>
                      <td className="py-1">
                        <select
                          aria-label={header}
                          value={columns?.[header] ?? ""}
                          onChange={(event) =>
                            setColumns((current) => ({ ...current, [header]: event.target.value }))
                          }
                          className="min-h-11 rounded-md border border-border-strong bg-surface px-2"
                        >
                          <option value="">{fm(imm.ignore)}</option>
                          {answer.fields.map((f) => (
                            <option key={f.key} value={f.key}>
                              {f.label}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!answer.applied ? (
              <div>
                <Button size="sm" variant="secondary" onClick={() => void send(false)}>
                  {fm(imm.recheck)}
                </Button>
              </div>
            ) : null}
          </section>
          <section className="flex flex-col gap-2" aria-label={fm(imm.details)}>
            <p role="status" className="text-sm font-semibold text-fg">
              {fm(imm.counts, answer.counts)}
            </p>
            <p className="text-sm text-fg-muted">
              {answer.applied ? fm(imm.appliedNote) : fm(imm.dryRunNote)}
            </p>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" data-import-report="">
                <thead>
                  <tr>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.row)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.worker)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.action)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(imm.details)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {answer.rows.map((row) => (
                    <tr key={row.row} className="border-t border-border" data-action={row.action}>
                      <td className="py-1 tabular-nums">{row.row}</td>
                      <td className="py-1">{row.label || row.key}</td>
                      <td className="py-1">{fm(imm.actionName, { action: row.action })}</td>
                      <td className="py-1">
                        {row.errors.length
                          ? row.errors.map((e) => {
                              const column = labels[e.field];
                              return (
                                <span key={`${e.field}${e.code}`} className="block text-fg-danger">
                                  {column
                                    ? fm(imm.fieldError, { field: column, message: e.message })
                                    : e.message}
                                </span>
                              );
                            })
                          : Object.keys(row.changes).length
                            ? fm(imm.changed, {
                                fields: Object.keys(row.changes)
                                  .map((key) => labels[key] ?? key)
                                  .join(", "),
                              })
                            : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!answer.applied && changing > 0 ? (
              <div>
                <Button variant="primary" onClick={() => void send(true)} disabled={busy}>
                  {fm(imm.apply, { count: changing })}
                </Button>
              </div>
            ) : null}
          </section>
        </>
      ) : null}
      <Link href={`/o/${org}/people/employees`} className="text-sm text-fg underline">
        {fm(imm.back)}
      </Link>
    </div>
  );
}
