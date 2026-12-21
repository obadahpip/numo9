"use client";

/**
 * Column mapping (T-01-T26, wireframe 702): one row per file column — the header, three sample
 * values, the Numo9 field (or "Don't import") and where the suggestion came from (the
 * practice's saved profile, the organisation's saved mapping, an exact or a similar name). An
 * unknown file first gets its export type. "Confirm mapping" checks the required fields on the
 * server; "Save as profile" keeps the mapping for every organisation of the practice, so the
 * next file with these headers maps itself (one click). Keyboard: ↑ / ↓ move between the
 * field pickers.
 */
import { Badge, Button, Input, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  xeroImportApi,
  type ColumnsProposal,
  type ColumnSuggestion,
  type ExportType,
  type ImportFile,
  type Refusal,
} from "./api";
import { TYPE_LABELS } from "./labels";
import { xm } from "./messages";

const CONFIDENCE = {
  profile: xm.fromProfile,
  saved: xm.fromSaved,
  exact: xm.fromExact,
  similar: xm.fromSimilar,
  none: xm.fromNone,
} as const;

export interface MappingGridProps {
  org: string;
  batchId: string;
  file: ImportFile;
  onConfirmed: (file: ImportFile) => void;
  onCancel?: () => void;
}

export function MappingGrid({ org, batchId, file, onConfirmed, onCancel }: MappingGridProps) {
  const fm = useFormatMessage();
  const ids = useId();
  const table = useRef<HTMLTableElement>(null);
  const [proposal, setProposal] = useState<ColumnsProposal | null>(null);
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [exportType, setExportType] = useState<ExportType>(file.export_type);
  const [saveAs, setSaveAs] = useState("");
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    async (kind?: ExportType) => {
      const answer = await xeroImportApi.columns(org, batchId, file.id, kind).catch(() => null);
      if (answer?.status !== 200) return;
      setProposal(answer.body);
      setExportType(answer.body.export_type);
      setColumns(Object.fromEntries(answer.body.columns.map((c) => [c.header, c.field])));
    },
    [org, batchId, file.id],
  );

  useEffect(() => {
    void load(file.export_type === "unknown" ? undefined : file.export_type);
  }, [load, file.export_type]);

  if (!proposal) {
    return (
      <p role="status">
        <Spinner /> {fm(xm.loading)}
      </p>
    );
  }

  const used = new Set(Object.values(columns).filter(Boolean));
  const required = proposal.fields.filter((f) => f.required);
  const missing = required.filter((f) => !used.has(f.key));

  const confirm = async () => {
    setBusy(true);
    setProblems([]);
    const answer = await xeroImportApi
      .confirmColumns(org, batchId, file.id, {
        columns,
        export_type: exportType,
        ...(saveAs.trim() ? { save_as: saveAs.trim() } : {}),
      })
      .catch(() => null);
    setBusy(false);
    if (answer?.status === 200) {
      onConfirmed(answer.body as ImportFile);
      return;
    }
    const refusal = answer?.body as (Refusal & { errors?: { message: string }[] }) | undefined;
    setProblems(
      refusal?.errors?.map((e) => e.message) ?? [refusal?.detail ?? fm(xm.loadFailedBody)],
    );
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTableElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const pickers = Array.from(table.current?.querySelectorAll("select") ?? []);
    const index = pickers.indexOf(event.target as HTMLSelectElement);
    if (index < 0) return;
    event.preventDefault();
    const next = pickers[index + (event.key === "ArrowDown" ? 1 : -1)];
    next?.focus();
  };

  return (
    <section aria-labelledby={`${ids}-title`} className="grid gap-3">
      <h2 id={`${ids}-title`} className="text-lg font-semibold">
        {fm(xm.mapTitle, { name: file.name })}
      </h2>
      {proposal.profile ? (
        <p role="status">{fm(xm.profileApplied, { name: proposal.profile })}</p>
      ) : null}
      <label className="grid gap-1">
        {fm(xm.cardType)}
        <select
          className="rounded border border-border p-1"
          value={exportType}
          onChange={(event) => void load(event.target.value as ExportType)}
        >
          {exportType === "unknown" ? (
            <option value="unknown">{fm(TYPE_LABELS.unknown)}</option>
          ) : null}
          {proposal.export_types.map((t) => (
            <option key={t.key} value={t.key}>
              {fm(TYPE_LABELS[t.key])}
            </option>
          ))}
        </select>
      </label>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table ref={table} className="text-sm" onKeyDown={onKeyDown}>
          <caption className="text-left">{fm(xm.mapCaption)}</caption>
          <thead>
            <tr>
              <th scope="col">{fm(xm.mapColumn)}</th>
              <th scope="col">{fm(xm.mapSamples)}</th>
              <th scope="col">{fm(xm.mapField)}</th>
              <th scope="col">{fm(xm.mapSource)}</th>
            </tr>
          </thead>
          <tbody>
            {proposal.columns.map((column: ColumnSuggestion) => (
              <tr key={column.header}>
                <th scope="row">{column.header}</th>
                <td>{column.samples.join(" · ")}</td>
                <td>
                  <select
                    aria-label={fm(xm.mapFieldFor, { column: column.header })}
                    className="rounded border border-border p-1"
                    value={columns[column.header] ?? ""}
                    onChange={(event) =>
                      setColumns({ ...columns, [column.header]: event.target.value })
                    }
                  >
                    <option value="">{fm(xm.dontImport)}</option>
                    {proposal.fields.map((f) => (
                      <option
                        key={f.key}
                        value={f.key}
                        disabled={used.has(f.key) && columns[column.header] !== f.key}
                      >
                        {f.required ? fm(xm.requiredField, { label: f.label }) : f.label}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <Badge tone={column.confidence === "none" ? "warning" : "neutral"}>
                    {fm(CONFIDENCE[column.confidence])}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p aria-live="polite">
        {missing.length
          ? fm(xm.requiredMissing, { fields: missing.map((f) => f.label).join(", ") })
          : fm(xm.requiredDone)}
      </p>
      {problems.length ? (
        <ul role="alert">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1">
          <label htmlFor={`${ids}-save`}>{fm(xm.saveAs)}</label>
          <Input id={`${ids}-save`} value={saveAs} onChange={(e) => setSaveAs(e.target.value)} />
        </div>
        <Button onClick={() => void confirm()} loading={busy} disabled={exportType === "unknown"}>
          {fm(xm.confirmMapping)}
        </Button>
        {onCancel ? (
          <Button variant="secondary" onClick={onCancel}>
            {fm(xm.back)}
          </Button>
        ) : null}
      </div>
    </section>
  );
}
