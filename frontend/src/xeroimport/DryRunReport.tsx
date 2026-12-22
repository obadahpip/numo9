"use client";

/**
 * Dry-run report (T-01-T30, wireframe 705): "Run the dry run" (nothing is kept), then summary
 * tiles (would create / update, skipped, rejected, trial balance difference), filter chips by
 * action and export type, a virtualised row table (only the rows in view are rendered — 10,000+
 * rows scroll smoothly) and the export of exactly the rows on screen (CSV / XLSX / PDF). While
 * any row is rejected, Import is disabled with the reason.
 */
import { Button, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useState, type UIEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  dryRunExportUrl,
  xeroImportApi,
  type Batch,
  type DryRunReport as Report,
  type ReportRow,
  type RowAction,
} from "./api";
import { TYPE_LABELS } from "./labels";
import { xm } from "./messages";

const ACTIONS: RowAction[] = ["create", "update", "skip", "reject"];
const ACTION_LABELS = {
  create: xm.wouldCreate,
  update: xm.wouldUpdate,
  skip: xm.skipped,
  reject: xm.rejected,
} as const;
export const ROW_HEIGHT = 32;
const VIEWPORT = 480;

export interface DryRunReportProps {
  org: string;
  batch: Batch;
  onImport?: () => void;
}

export function DryRunReport({ org, batch, onImport }: DryRunReportProps) {
  const fm = useFormatMessage();
  const [report, setReport] = useState<Report | null>(null);
  const [rows, setRows] = useState<ReportRow[]>([]);
  const [action, setAction] = useState<RowAction | "">("");
  const [type, setType] = useState("");
  const [busy, setBusy] = useState(false);
  const [scroll, setScroll] = useState(0);

  useEffect(() => {
    void xeroImportApi
      .dryRunReport(org, batch.id)
      .then((answer) => answer.status === 200 && setReport(answer.body))
      .catch(() => null);
  }, [org, batch.id]);

  const loadRows = useCallback(async () => {
    const answer = await xeroImportApi
      .dryRunRows(org, batch.id, { action, export_type: type })
      .catch(() => null);
    if (answer?.status === 200) setRows(answer.body.results);
  }, [org, batch.id, action, type]);

  useEffect(() => {
    if (report) void loadRows();
  }, [report, loadRows]);

  const run = async () => {
    setBusy(true);
    const answer = await xeroImportApi.dryRun(org, batch.id).catch(() => null);
    setBusy(false);
    if (answer?.status === 200) setReport(answer.body);
  };

  const first = Math.max(0, Math.floor(scroll / ROW_HEIGHT) - 5);
  const visible = rows.slice(first, first + Math.ceil(VIEWPORT / ROW_HEIGHT) + 10);
  const filters = { action, export_type: type };

  return (
    <section className="grid gap-3">
      <div className="flex items-center gap-3">
        <Button onClick={() => void run()} loading={busy}>
          {fm(report ? xm.runAgain : xm.runDryRun)}
        </Button>
        <span className="text-sm text-muted">{fm(xm.nothingWritten)}</span>
      </div>
      {busy ? (
        <p role="status">
          <Spinner /> {fm(xm.loading)}
        </p>
      ) : null}
      {report ? (
        <>
          <ul className="grid grid-cols-2 gap-2 md:grid-cols-5" aria-label={fm(xm.summary)}>
            {ACTIONS.map((key) => (
              <li key={key} className="rounded border border-border p-3">
                {fm(xm.tile, { label: fm(ACTION_LABELS[key]), value: report.counts[key] ?? 0 })}
              </li>
            ))}
            <li className="rounded border border-border p-3">
              {fm(xm.tile, { label: fm(xm.tbDifference), value: report.projected_tb.difference })}
            </li>
          </ul>
          <div className="flex flex-wrap gap-2" role="group" aria-label={fm(xm.filters)}>
            {(["", ...ACTIONS] as const).map((key) => (
              <Button
                key={key || "all"}
                size="sm"
                variant={action === key ? "primary" : "secondary"}
                aria-pressed={action === key}
                onClick={() => setAction(key)}
              >
                {key ? fm(ACTION_LABELS[key]) : fm(xm.all)}
              </Button>
            ))}
            <label className="flex items-center gap-1">
              {fm(xm.cardType)}
              <select
                className="rounded border border-border p-1"
                value={type}
                onChange={(event) => setType(event.target.value)}
              >
                <option value="">{fm(xm.all)}</option>
                {report.by_type.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.name in TYPE_LABELS
                      ? fm(TYPE_LABELS[t.name as keyof typeof TYPE_LABELS])
                      : t.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div
            role="region"
            aria-label={fm(xm.rowsRegion, { count: rows.length })}
            tabIndex={0}
            className="overflow-y-auto"
            style={{ maxHeight: VIEWPORT }}
            onScroll={(event: UIEvent<HTMLDivElement>) => setScroll(event.currentTarget.scrollTop)}
          >
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr>
                    <th scope="col">{fm(xm.colFile)}</th>
                    <th scope="col">{fm(xm.colType)}</th>
                    <th scope="col">{fm(xm.colRecord)}</th>
                    <th scope="col">{fm(xm.colAction)}</th>
                    <th scope="col">{fm(xm.colReason)}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr aria-hidden="true" style={{ height: first * ROW_HEIGHT }} />
                  {visible.map((row) => (
                    <tr key={`${row.file}:${row.row}`} style={{ height: ROW_HEIGHT }}>
                      <td>{fm(xm.fileRow, { file: row.file, row: row.row })}</td>
                      <td>{fm(TYPE_LABELS[row.export_type] ?? TYPE_LABELS.unknown)}</td>
                      <td>{row.record}</td>
                      <td>{fm(ACTION_LABELS[row.action])}</td>
                      <td>{row.reason}</td>
                    </tr>
                  ))}
                  <tr
                    aria-hidden="true"
                    style={{
                      height: Math.max(0, rows.length - first - visible.length) * ROW_HEIGHT,
                    }}
                  />
                </tbody>
              </table>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(["csv", "xlsx", "pdf"] as const).map((fileType) => (
              <Button key={fileType} asChild variant="secondary" size="sm">
                <a href={dryRunExportUrl(org, batch.id, fileType, filters)}>
                  {fm(xm.exportAs, { format: fileType.toUpperCase() })}
                </a>
              </Button>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <Button disabled={!report.can_import} onClick={onImport}>
              {fm(xm.importButton)}
            </Button>
            {!report.can_import ? (
              <p role="alert">{fm(xm.importBlocked, { count: report.counts.reject })}</p>
            ) : null}
          </div>
        </>
      ) : null}
    </section>
  );
}
