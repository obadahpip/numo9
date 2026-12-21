"use client";

/**
 * Import audit report (T-01-T50, gap #37): every record the import created or changed, with the
 * file and row it came from and the values before → after; the exports carry the same filter,
 * so a file has exactly the rows on screen.
 */
import { Button } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { auditExportUrl, xeroImportApi, type AuditReportRow, type Batch } from "./api";
import { am } from "./auditMessages";

const FILTERS = ["", "created", "updated", "other"] as const;
const LABELS = { "": am.all, created: am.created, updated: am.updated, other: am.other } as const;

export function ImportAuditReport({ org, batch }: { org: string; batch: Batch }) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<AuditReportRow[] | null>(null);
  const [action, setAction] = useState<(typeof FILTERS)[number]>("");

  const load = async (next: (typeof FILTERS)[number]) => {
    setAction(next);
    const answer = await xeroImportApi
      .auditReport(org, batch.id, { action: next })
      .catch(() => null);
    if (answer?.status === 200) setRows(answer.body.results);
  };

  return (
    <section className="grid gap-2" aria-labelledby="import-audit">
      <h3 id="import-audit" className="font-semibold">
        {fm(am.title)}
      </h3>
      {rows === null ? (
        <div>
          <Button variant="secondary" size="sm" onClick={() => void load("")}>
            {fm(am.show)}
          </Button>
        </div>
      ) : (
        <>
          <label className="flex items-center gap-2">
            {fm(am.filter)}
            <select
              className="rounded border border-border p-1"
              value={action}
              onChange={(e) => void load(e.target.value as (typeof FILTERS)[number])}
            >
              {FILTERS.map((f) => (
                <option key={f || "all"} value={f}>
                  {fm(LABELS[f])}
                </option>
              ))}
            </select>
            <span>{fm(am.count, { count: rows.length })}</span>
          </label>
          <div className="flex gap-2">
            {(["csv", "xlsx", "pdf"] as const).map((fileType) => (
              <Button key={fileType} asChild variant="secondary" size="sm">
                <a href={auditExportUrl(org, batch.id, fileType, { action })}>
                  {fm(am.exportAs, { format: fileType.toUpperCase() })}
                </a>
              </Button>
            ))}
          </div>
          <div className="max-h-96 overflow-y-auto">
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr>
                    <th scope="col">{fm(am.colWhen)}</th>
                    <th scope="col">{fm(am.colAction)}</th>
                    <th scope="col">{fm(am.colRecord)}</th>
                    <th scope="col">{fm(am.colSource)}</th>
                    <th scope="col">{fm(am.colChanges)}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => (
                    <tr key={`${row.when}:${row.action}:${row.record}:${i}`}>
                      <td>{row.when}</td>
                      <td>{row.action}</td>
                      <td>{row.record}</td>
                      <td>{row.file ? fm(am.source, { file: row.file, row: row.row }) : null}</td>
                      <td>{row.changes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
