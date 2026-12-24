"use client";

/**
 * Move to Numo9 — the Xero importer wizard (T-01-T25, wireframes 700–701), `/o/:org/settings/data/
 * move-to-numo9`. A six-step stepper (with a percentage; every step can be revisited):
 *
 * 1. **Conversion date and files** — start the batch with its conversion date; the checklist of
 *    the 11 Xero exports and the tax rates list ("How to export" in Numo9's words), ticked as files
 *    of each type are detected; a drop zone for several files at once (Ctrl+U opens the picker);
 *    a card per file: loading while it is read, its detected type, encoding, rows and date format,
 *    or why it was refused / can't be read.
 * 2. **Verify files** — each card with the type and date format the person may correct (and why
 *    the date format was chosen), the closest types of an unknown file, a 20-row preview and the
 *    column mapping (T-01-T26, ``MappingGrid``) for unknown or renamed headers.
 * 3 … 6 are the review, dry run, import and finalise steps (T-01-T26 …), shown through `renderStep`.
 *
 * States: loading, error (retry), empty (no files yet), partial (some files), locked (finalised
 * — a read-only line).
 */
import { Badge, Button, EmptyState, ErrorState, Input, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type DragEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  EXPORT_TYPES,
  OTHER_TYPES,
  xeroImportApi,
  type Batch,
  type DateFormat,
  type ExportType,
  type ImportFile,
  type Refusal,
} from "./api";
import {
  DATE_LABELS,
  MOVE_GUIDE_URL,
  STEP_LABELS,
  STEPS,
  TYPE_HELP,
  TYPE_LABELS,
  type StepKey,
} from "./labels";
import { MappingGrid } from "./MappingGrid";
import { xm } from "./messages";

interface Card {
  key: string;
  name: string;
  state: "loading" | "ready" | "refused";
  file?: ImportFile;
  error?: string;
}

export interface StepSlot {
  batch: Batch;
  files: ImportFile[];
  reload: () => Promise<void>;
  goTo: (step: StepKey) => void;
}

export interface MoveToNumo9Props {
  org: string;
  /** Steps 3–6 (T-01-T26 …): rendered for the current step when given. */
  renderStep?: (step: StepKey, slot: StepSlot) => React.ReactNode;
}

const ACTIVE_STATUSES = new Set(["draft", "checked", "mapped", "dry_run", "importing", "imported"]);

export function MoveToNumo9({ org, renderStep }: MoveToNumo9Props) {
  const fm = useFormatMessage();
  const ids = useId();
  const picker = useRef<HTMLInputElement>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [finalised, setFinalised] = useState<Batch | null>(null);
  const [state, setState] = useState<"loading" | "failed" | "ready">("loading");
  const [step, setStep] = useState<StepKey>("files");
  const [done, setDone] = useState<StepKey[]>([]);
  const [date, setDate] = useState("");
  const [cards, setCards] = useState<Card[]>([]);
  const [preview, setPreview] = useState<string | null>(null);
  const [mapping, setMapping] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setState("loading");
    const list = await xeroImportApi.batches(org).catch(() => null);
    if (list?.status !== 200) {
      setState("failed");
      return;
    }
    const active = list.body.results.find((b) => ACTIVE_STATUSES.has(b.status));
    setFinalised(list.body.results.find((b) => b.status === "finalised") ?? null);
    if (active) {
      const detail = await xeroImportApi.batch(org, active.id).catch(() => null);
      if (detail?.status !== 200) {
        setState("failed");
        return;
      }
      setBatch(detail.body);
      setCards((current) => {
        const known = new Set(current.map((c) => c.file?.id));
        const loaded = (detail.body.files ?? [])
          .filter((f) => !known.has(f.id))
          .map((f): Card => ({ key: f.id, name: f.name, state: "ready", file: f }));
        return [...current, ...loaded];
      });
    } else {
      setBatch(null);
    }
    setState("ready");
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "u" && batch) {
        event.preventDefault();
        picker.current?.click();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [batch]);

  const files = useMemo(
    () => cards.filter((c) => c.state === "ready" && c.file).map((c) => c.file!),
    [cards],
  );
  const present = useMemo(() => new Set(files.map((f) => f.export_type)), [files]);

  const start = async () => {
    setBusy(true);
    setError("");
    const answer = await xeroImportApi.start(org, date).catch(() => null);
    setBusy(false);
    if (answer?.status === 201) {
      setBatch(answer.body as Batch);
      return;
    }
    setError((answer?.body as Refusal | undefined)?.detail ?? fm(xm.loadFailedBody));
  };

  const upload = async (chosen: File[]) => {
    if (!batch) return;
    for (const file of chosen) {
      const key = `${file.name}:${file.size}:${Date.now()}:${Math.random()}`;
      setCards((current) => [...current, { key, name: file.name, state: "loading" }]);
      const answer = await xeroImportApi.upload(org, batch.id, file).catch(() => null);
      setCards((current) =>
        current.map((card) => {
          if (card.key !== key) return card;
          if (answer?.status === 201) {
            const made = (answer.body as { files: ImportFile[] }).files[0];
            return { ...card, state: "ready", file: made };
          }
          const detail = (answer?.body as Refusal | undefined)?.detail ?? fm(xm.loadFailedBody);
          return { ...card, state: "refused", error: detail };
        }),
      );
    }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    void upload(Array.from(event.dataTransfer.files));
  };

  const change = async (
    file: ImportFile,
    changes: { export_type?: ExportType; date_format?: DateFormat },
  ) => {
    if (!batch) return;
    const answer = await xeroImportApi
      .changeFile(org, batch.id, file.id, changes)
      .catch(() => null);
    if (answer?.status !== 200) return;
    setCards((current) =>
      current.map((c) =>
        c.file?.id === file.id ? { ...c, file: { ...answer.body, check: file.check } } : c,
      ),
    );
  };

  const goTo = (next: StepKey) => {
    setDone((current) => (current.includes(step) ? current : [...current, step]));
    setStep(next);
  };

  if (state === "loading") {
    return (
      <p role="status">
        <Spinner /> {fm(xm.loading)}
      </p>
    );
  }
  if (state === "failed") {
    return (
      <ErrorState
        title={fm(xm.loadFailed)}
        body={fm(xm.loadFailedBody)}
        retryLabel={fm(xm.retry)}
        onRetry={() => void load()}
      />
    );
  }

  // A finalised conversion reads 100 % here, on the practice board and on the conversion page.
  const percent = finalised && !batch ? 100 : Math.round((done.length / STEPS.length) * 100);
  const typeOptions = [...EXPORT_TYPES, ...OTHER_TYPES, "unknown" as const].map((t) => ({
    value: t,
    label: fm(TYPE_LABELS[t]),
  }));
  const dateOptions = (Object.keys(DATE_LABELS) as DateFormat[]).map((d) => ({
    value: d,
    label: fm(DATE_LABELS[d]),
  }));

  return (
    <div className="grid gap-6 md:grid-cols-[14rem_1fr]">
      <nav aria-label={fm(xm.steps)} className="rounded border border-border p-4">
        <p className="text-sm text-muted">{fm(xm.progress, { percent })}</p>
        <ol className="mt-2 grid gap-1">
          {STEPS.map((key, index) => (
            <li key={key}>
              <button
                type="button"
                className="text-left"
                data-step-key={key}
                aria-current={step === key ? "step" : undefined}
                disabled={!batch || (index > 1 && !renderStep)}
                onClick={() => setStep(key)}
              >
                {fm(xm.stepItem, {
                  n: index + 1,
                  name: fm(STEP_LABELS[key]),
                  done: done.includes(key) ? "yes" : "no",
                })}
              </button>
            </li>
          ))}
        </ol>
        <p className="mt-2 text-xs text-muted">{fm(xm.revisit)}</p>
      </nav>

      <section className="grid gap-4">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(xm.title)}</h1>
        <p>{fm(xm.intro)}</p>
        <p className="text-sm">
          <a className="underline" href={MOVE_GUIDE_URL} target="_blank" rel="noreferrer">
            {fm(xm.guide)}
          </a>
        </p>
        {finalised && !batch ? (
          <p role="status">{fm(xm.locked, { date: finalised.conversion_date })}</p>
        ) : null}
        {error ? <p role="alert">{error}</p> : null}

        {!batch && !finalised ? (
          <div className="grid gap-2">
            <p>{fm(xm.source)}</p>
            <label htmlFor={`${ids}-date`}>{fm(xm.dateLabel)}</label>
            <Input
              id={`${ids}-date`}
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
              aria-describedby={`${ids}-date-help`}
            />
            <p id={`${ids}-date-help`} className="text-sm text-muted">
              {fm(xm.dateHelp)}
            </p>
            <Button onClick={() => void start()} disabled={!date} loading={busy}>
              {fm(xm.start)}
            </Button>
          </div>
        ) : null}

        {batch && step === "files" ? (
          <>
            <h2 className="text-lg font-semibold">
              {fm(xm.checklist, { done: present.size, total: EXPORT_TYPES.length })}
            </h2>
            <ul className="grid gap-1 md:grid-cols-2">
              {EXPORT_TYPES.map((type) => (
                <li key={type}>
                  <details>
                    <summary>
                      {fm(present.has(type) ? xm.added : xm.missing, {
                        name: fm(TYPE_LABELS[type]),
                      })}
                      <span className="ml-2 text-sm text-muted">{fm(xm.howTo)}</span>
                    </summary>
                    <p className="text-sm">{fm(TYPE_HELP[type])}</p>
                  </details>
                </li>
              ))}
            </ul>
            <div
              className="rounded border-2 border-dashed border-border p-6 text-center"
              onDragOver={(event) => event.preventDefault()}
              onDrop={onDrop}
              data-testid="drop-zone"
            >
              <p className="font-semibold">{fm(xm.drop)}</p>
              <p className="text-sm text-muted">{fm(xm.dropHelp)}</p>
              <input
                ref={picker}
                type="file"
                multiple
                accept=".csv,.xlsx"
                className="sr-only"
                aria-label={fm(xm.chooseLabel)}
                onChange={(event) => void upload(Array.from(event.target.files ?? []))}
              />
              <Button variant="secondary" onClick={() => picker.current?.click()}>
                {fm(xm.choose)}
              </Button>
            </div>
            {cards.length === 0 ? (
              <EmptyState title={fm(xm.noFiles)} body={fm(xm.noFilesBody)} compact />
            ) : null}
            <FileCards cards={cards} fm={fm} />
            <div className="flex items-center gap-3">
              <Button disabled={files.length === 0} onClick={() => goTo("check")}>
                {fm(xm.check)}
              </Button>
              <span className="text-sm text-muted">{fm(xm.nothingWritten)}</span>
            </div>
          </>
        ) : null}

        {batch && step === "check" ? (
          <>
            {cards.map((card) =>
              card.state === "ready" && card.file ? (
                <article key={card.key} className="rounded border border-border p-3">
                  <h2 className="font-semibold">{card.file.name}</h2>
                  <div className="flex flex-wrap gap-4">
                    <label className="grid gap-1">
                      {fm(xm.cardType)}
                      <select
                        className="rounded border border-border p-1"
                        value={card.file.export_type}
                        onChange={(event) =>
                          void change(card.file!, { export_type: event.target.value as ExportType })
                        }
                      >
                        {typeOptions.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    {card.file.date_format ? (
                      <label className="grid gap-1">
                        {fm(xm.cardDates)}
                        <select
                          className="rounded border border-border p-1"
                          value={card.file.date_format}
                          onChange={(event) =>
                            void change(card.file!, {
                              date_format: event.target.value as DateFormat,
                            })
                          }
                        >
                          {dateOptions.map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : null}
                  </div>
                  <DateWhy file={card.file} fm={fm} />
                  {card.file.export_type === "unknown" ? (
                    <Closest file={card.file} fm={fm} />
                  ) : null}
                  <Button
                    variant="secondary"
                    onClick={() => setMapping(mapping === card.key ? null : card.key)}
                  >
                    {fm(xm.mapColumns, { name: card.file.name })}
                  </Button>
                  {mapping === card.key ? (
                    <MappingGrid
                      org={org}
                      batchId={batch.id}
                      file={card.file}
                      onCancel={() => setMapping(null)}
                      onConfirmed={(made) => {
                        setCards((current) =>
                          current.map((c) =>
                            c.key === card.key
                              ? { ...c, file: { ...made, check: c.file?.check } }
                              : c,
                          ),
                        );
                        setMapping(null);
                      }}
                    />
                  ) : null}
                  <Button
                    variant="ghost"
                    onClick={() => setPreview(preview === card.key ? null : card.key)}
                  >
                    {fm(xm.showPreview, { name: card.file.name })}
                  </Button>
                  {preview === card.key ? <Preview file={card.file} fm={fm} /> : null}
                </article>
              ) : null,
            )}
            <div className="flex gap-3">
              <Button variant="secondary" onClick={() => setStep("files")}>
                {fm(xm.back)}
              </Button>
              <Button onClick={() => goTo("review")} disabled={!renderStep}>
                {fm(xm.continue)}
              </Button>
            </div>
          </>
        ) : null}

        {batch && renderStep && !["files", "check"].includes(step)
          ? renderStep(step, { batch, files, reload: load, goTo })
          : null}
      </section>
    </div>
  );
}

type Fm = ReturnType<typeof useFormatMessage>;

function FileCards({ cards, fm }: { cards: Card[]; fm: Fm }) {
  return (
    <ul className="grid gap-2" aria-live="polite">
      {cards.map((card) => (
        <li key={card.key} className="rounded border border-border p-3" data-state={card.state}>
          {card.state === "loading" ? (
            <p role="status">
              <Spinner /> {fm(xm.reading, { name: card.name })}
            </p>
          ) : null}
          {card.state === "refused" ? (
            <div role="alert">
              <p className="font-semibold">{fm(xm.refused, { name: card.name })}</p>
              <p>{card.error}</p>
            </div>
          ) : null}
          {card.state === "ready" && card.file?.check?.error ? (
            <div role="alert">
              <p className="font-semibold">{fm(xm.unreadable, { name: card.name })}</p>
              <p>{card.file.check.error.detail}</p>
            </div>
          ) : null}
          {card.state === "ready" && card.file && !card.file.check?.error ? (
            <div>
              <p className="font-semibold">{card.file.name}</p>
              <Badge tone={card.file.export_type === "unknown" ? "warning" : "success"}>
                {fm(TYPE_LABELS[card.file.export_type])}
              </Badge>
              <span className="ml-2 text-sm text-muted">
                {fm(xm.cardDetails, {
                  encoding: card.file.encoding || "XLSX",
                  rows: card.file.row_count,
                  dates: card.file.date_format ? fm(DATE_LABELS[card.file.date_format]) : "none",
                })}
              </span>
            </div>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function DateWhy({ file, fm }: { file: ImportFile; fm: Fm }) {
  const dates = file.check?.dates;
  if (!dates) return null;
  if (dates.ambiguous) return <p className="text-sm">{fm(xm.ambiguous)}</p>;
  if (dates.row === null) return null;
  return <p className="text-sm">{fm(xm.decidedBy, { row: dates.row, value: dates.value })}</p>;
}

function Closest({ file, fm }: { file: ImportFile; fm: Fm }) {
  const suggestions = file.check?.detection?.suggestions ?? [];
  if (!suggestions.length) return null;
  const types = suggestions
    .map((s) => `${fm(TYPE_LABELS[s.export_type])} (${Math.round(s.score * 100)} %)`)
    .join(", ");
  return <p className="text-sm">{fm(xm.closest, { types })}</p>;
}

function Preview({ file, fm }: { file: ImportFile; fm: Fm }) {
  const rows = file.check?.preview ?? [];
  const headers = file.check?.headers ?? [];
  return (
    <div className="overflow-x-auto">
      {file.check?.title_rows?.length ? (
        <p className="text-sm">{fm(xm.titlesSkipped, { row: file.check.header_row ?? 1 })}</p>
      ) : null}
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="text-sm">
          <caption>{fm(xm.preview, { name: file.name, count: rows.length })}</caption>
          <thead>
            <tr>
              <th scope="col">{fm(xm.rowNumber)}</th>
              {headers.map((header) => (
                <th key={header} scope="col">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.row}>
                <th scope="row">{row.row}</th>
                {headers.map((header) => (
                  <td key={header}>{row.cells[header]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
