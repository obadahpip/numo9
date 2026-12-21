"use client";

/**
 * Import an Excel file (L-04-T05): a drop zone (drag a .xlsx onto it, or choose one) on the sheets
 * list; after the upload the report dialog lists the formulas Numo9 couldn't keep (their values
 * were kept, each cell has a note) and anything left out, with Open the sheet.
 */
import { Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useRef, useState, type DragEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { refusalMessage, sheetsApi, type ImportReport, type Workbook } from "./api";
import { sm } from "./messages";
import { xm } from "./xlsxMessages";

/** A-06's limit (L-04-T06): the server refuses larger files too. */
export const MAX_IMPORT_BYTES = 25 * 1024 * 1024;

export function ImportXlsx({ org }: { org: string }) {
  const fm = useFormatMessage();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<{ workbook: Workbook; report: ImportReport } | null>(null);

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setError("");
    if (!/\.xlsx$/i.test(file.name)) {
      setError(fm(xm.notXlsx, { name: file.name }));
      return;
    }
    if (file.size > MAX_IMPORT_BYTES) {
      setError(fm(xm.tooLarge, { name: file.name }));
      return;
    }
    setBusy(true);
    const result = await sheetsApi.importFile(org, file);
    setBusy(false);
    if (result.status !== 201) {
      setError(refusalMessage(result.body) ?? fm(xm.failed));
      return;
    }
    const { report, ...workbook } = result.body;
    setDone({ workbook, report });
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setOver(false);
    void upload(event.dataTransfer.files[0]);
  };

  return (
    <div className="flex flex-col gap-2">
      <div
        role="group"
        aria-label={fm(xm.dropZone)}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={`flex flex-wrap items-center gap-3 rounded-md border-2 border-dashed p-3 text-sm ${
          over ? "border-surface-inverse bg-surface-subtle" : "border-border"
        }`}
        data-xlsx-drop=""
      >
        <span>{fm(xm.dropHint)}</span>
        <Button variant="secondary" disabled={busy} onClick={() => input.current?.click()}>
          {fm(busy ? xm.importing : xm.choose)}
        </Button>
        <input
          ref={input}
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="sr-only"
          aria-label={fm(xm.fileLabel)}
          onChange={(event) => {
            void upload(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <Dialog
        open={Boolean(done)}
        onOpenChange={(open) => {
          if (!open) setDone(null);
        }}
        title={fm(xm.reportTitle, { name: done?.workbook.name ?? "" })}
        closeLabel={fm(sm.close)}
        size="lg"
        footer={
          done ? (
            <Link
              className="inline-flex min-h-9 items-center rounded-sm bg-surface-inverse px-4 text-sm font-semibold text-fg-inverse"
              href={done.workbook.url}
            >
              {fm(xm.open)}
            </Link>
          ) : null
        }
      >
        {done && done.report.unsupported.length === 0 && done.report.truncated.length === 0 ? (
          <p className="text-sm">{fm(xm.allKept)}</p>
        ) : null}
        {done && done.report.unsupported.length > 0 ? (
          <>
            <p className="mb-2 text-sm">
              {fm(xm.unsupportedIntro, { count: done.report.unsupported.length })}
            </p>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" data-import-report="">
                <thead>
                  <tr className="border-b border-border-strong text-xs text-fg-muted">
                    <th scope="col" className="py-1 text-start">
                      {fm(xm.cell)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(xm.formula)}
                    </th>
                    <th scope="col" className="py-1 text-start">
                      {fm(xm.why)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {done.report.unsupported.map((item) => (
                    <tr key={`${item.tab}!${item.cell}`} className="border-b border-border">
                      <td className="py-1 pe-3 whitespace-nowrap">
                        {fm(xm.where, { tab: item.tab, cell: item.cell })}
                      </td>
                      <td className="py-1 pe-3 font-mono text-xs break-all">{item.formula}</td>
                      <td className="py-1">
                        {fm(xm.reason, {
                          reason: item.reason,
                          functions: item.functions.join(", "),
                        })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
        {done?.report.truncated.length ? (
          <ul className="mt-3 list-disc ps-5 text-sm">
            {done.report.truncated.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : null}
      </Dialog>
    </div>
  );
}
