"use client";

/**
 * Batch / serial picker of the stock line grid (H-06-T11, wireframe H-06.2).
 *
 * - `TrackingCell` — the "Batches / serials" cell of a line of a batch- or serial-tracked item:
 *   a button with the count against the line quantity (in red until they match); `Ctrl+B` in any
 *   cell of the line opens the same dialog (LineGrid `shortcuts`).
 * - `TrackingDialog` — serial items: **paste many** (newline, comma, tab, semicolon or space
 *   separated; duplicates dropped and named), the **range generator** (prefix + from / to +
 *   digits → `SN-001 … SN-100`), **scan** (the item barcode scanner's camera reader, one serial
 *   per read until stopped) and the chosen serials as removable chips. Batch items: rows of batch
 *   number and quantity (manufacture / expiry dates on lines bringing stock in) and, on lines
 *   taking stock out, **Suggest** — the first-expiry-first-out batches from the API with their
 *   expiry chips (expired batches skipped and named, the organisation's expired-batch rule).
 *
 * The server checks everything again when the document posts (count, stock, expiry).
 */
import { Badge, Button, CloseIcon, Dialog, Input } from "@numo9/ui";
import { useEffect, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { scanOnce } from "@/items/BarcodeField";

import { ExpiryChip } from "./ExpiryChip";
import {
  trackingApi,
  type BatchPickInput,
  type ExpiryState,
  type Suggestion,
  type TrackingValue,
} from "./trackingApi";
import { tm } from "./trackingMessages";

/** The most numbers a range may generate at once. */
export const RANGE_MAX = 10000;

/** Pasted text → serial numbers: split on line breaks, commas, semicolons, tabs and spaces. */
export function parseSerials(text: string): string[] {
  return text
    .split(/[\s,;]+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

/** `SN-` 1 → 100, 3 digits → SN-001 … SN-100; null when the range is empty or too big. */
export function rangeSerials(
  prefix: string,
  from: number,
  to: number,
  digits: number,
): string[] | null {
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from) return null;
  if (to - from + 1 > RANGE_MAX) return null;
  const width = Math.max(0, Math.min(12, Number.isFinite(digits) ? digits : 0));
  const out: string[] = [];
  for (let n = from; n <= to; n += 1) out.push(`${prefix}${String(n).padStart(width, "0")}`);
  return out;
}

/** `existing` + `added` without repeats: the serials kept, and those dropped as duplicates. */
export function mergeSerials(
  existing: readonly string[],
  added: readonly string[],
): { serials: string[]; duplicates: string[] } {
  const seen = new Set(existing);
  const serials = [...existing];
  const duplicates: string[] = [];
  for (const number of added) {
    if (seen.has(number)) duplicates.push(number);
    else {
      seen.add(number);
      serials.push(number);
    }
  }
  return { serials, duplicates };
}

/** What a line's tracking covers: serial count, or the sum of batch quantities. */
export function trackingTotal(value: TrackingValue | undefined | null): number {
  if (!value) return 0;
  if (value.serials?.length) return value.serials.length;
  return (value.batches ?? []).reduce((sum, b) => sum + (Number(b.qty) || 0), 0);
}

/** A line's quantity as a signed number ("−3" and "-3" both read as −3). */
export function lineQty(quantity: unknown): number {
  const value = Number(
    String(quantity ?? "")
      .replace("−", "-")
      .trim(),
  );
  return Number.isFinite(value) ? value : 0;
}

/** Drop empty rows and keys: what is sent to the server, or null for nothing. */
export function cleanTracking(value: TrackingValue | undefined | null): TrackingValue | null {
  if (!value) return null;
  if (value.serials?.length) return { serials: value.serials };
  const batches = (value.batches ?? [])
    .filter((b) => b.number.trim() && Number(b.qty) > 0)
    .map((b) => ({
      number: b.number.trim(),
      qty: String(b.qty).trim(),
      ...(b.mfg_date ? { mfg_date: b.mfg_date } : {}),
      ...(b.expiry_date ? { expiry_date: b.expiry_date } : {}),
    }));
  return batches.length ? { batches } : null;
}

export interface TrackedItem {
  id: string;
  code: string;
  name: string;
  tracking_mode?: "none" | "batch" | "serial";
}

export function TrackingCell({
  id,
  item,
  quantity,
  value,
  onOpen,
  label,
}: Readonly<{
  id: string;
  item: TrackedItem | undefined;
  quantity: unknown;
  value: TrackingValue | undefined;
  onOpen: () => void;
  label: string;
}>) {
  const fm = useFormatMessage();
  const mode = item?.tracking_mode ?? "none";
  if (mode === "none")
    return <span className="px-2 text-sm text-fg-muted">{fm(tm.notTracked)}</span>;
  const needed = Math.abs(lineQty(quantity));
  const given = trackingTotal(value);
  const complete = needed > 0 && given === needed;
  const text = complete
    ? mode === "serial"
      ? fm(tm.serialSummary, { count: given })
      : fm(tm.batchSummary, { count: value?.batches?.length ?? 0 })
    : fm(mode === "serial" ? tm.pickSerials : tm.pickBatches, { given, needed });
  return (
    <button
      type="button"
      id={id}
      onClick={onOpen}
      aria-label={fm(tm.openHint, { label: `${label}: ${text}` })}
      data-tracking-cell={complete ? "complete" : "incomplete"}
      className={`min-h-9 w-full rounded-md border px-2 text-start text-sm ${
        complete ? "border-border text-fg" : "border-border-danger text-fg-danger"
      }`}
    >
      {text}
    </button>
  );
}

interface DialogProps {
  org: string;
  open: boolean;
  item: TrackedItem;
  /** Signed base quantity: > 0 brings stock in, < 0 takes it out. */
  quantity: number;
  location: string;
  date: string;
  value: TrackingValue | undefined;
  readOnly?: boolean;
  onClose: () => void;
  onDone: (value: TrackingValue | null) => void;
  /** Tests: replace the camera reader. */
  scan?: (video: HTMLVideoElement, signal: AbortSignal) => Promise<string | null>;
}

export function TrackingDialog(props: Readonly<DialogProps>) {
  const { open, item } = props;
  if (!open) return null;
  return item.tracking_mode === "serial" ? <SerialDialog {...props} /> : <BatchDialog {...props} />;
}

function SerialDialog({
  open,
  item,
  quantity,
  value,
  readOnly,
  onClose,
  onDone,
  scan = scanOnce,
}: Readonly<DialogProps>) {
  const fm = useFormatMessage();
  const [serials, setSerials] = useState<string[]>(value?.serials ?? []);
  const [pasted, setPasted] = useState("");
  const [range, setRange] = useState({ prefix: "SN-", from: "1", to: "", digits: "3" });
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [scanning, setScanning] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const needed = Math.abs(quantity);

  const add = (numbers: string[]) => {
    setSerials((current) => {
      const merged = mergeSerials(current, numbers);
      setNote(
        merged.duplicates.length
          ? fm(tm.duplicates, { numbers: merged.duplicates.slice(0, 10).join(", ") })
          : "",
      );
      return merged.serials;
    });
  };

  // The camera reads one code at a time while scanning is on.
  useEffect(() => {
    if (!scanning) return;
    const stop = new AbortController();
    const loop = async () => {
      while (!stop.signal.aborted) {
        const video = videoRef.current;
        if (!video) {
          await new Promise((resolve) => setTimeout(resolve, 30));
          continue;
        }
        const text = await scan(video, stop.signal);
        if (text === null || stop.signal.aborted) return;
        add([text]);
      }
    };
    loop().catch(() => {
      if (!stop.signal.aborted) {
        setProblem(fm(tm.noCamera));
        setScanning(false);
      }
    });
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one loop per scanning session
  }, [scanning]);

  const addRange = () => {
    const made = rangeSerials(
      range.prefix,
      Number(range.from),
      Number(range.to),
      Number(range.digits),
    );
    if (!made) {
      setProblem(fm(tm.rangeTooBig, { max: RANGE_MAX }));
      return;
    }
    setProblem("");
    add(made);
  };

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? undefined : onClose())}
      title={fm(tm.serialTitle, { item: `${item.code} ${item.name}` })}
      description={fm(tm.serialIntro)}
      closeLabel={fm(tm.close)}
      size="lg"
      footer={
        <>
          <Button onClick={onClose}>{fm(tm.cancel)}</Button>
          {readOnly ? null : (
            <Button
              variant="primary"
              onClick={() => onDone(serials.length ? { serials } : null)}
              data-tracking-done=""
            >
              {fm(tm.done)}
            </Button>
          )}
        </>
      }
    >
      <div className="flex flex-col gap-4" data-serial-picker="">
        <p
          className={`text-sm font-semibold ${serials.length === needed ? "text-fg-success" : "text-fg-danger"}`}
          role="status"
          data-serial-count=""
        >
          {fm(tm.count, { given: serials.length, needed })}
        </p>
        {readOnly ? null : (
          <>
            <label className={field}>
              {fm(tm.paste)}
              <textarea
                className="min-h-24 rounded-md border border-border bg-surface p-2 font-mono text-sm text-fg"
                value={pasted}
                onChange={(e) => setPasted(e.target.value)}
                data-serial-paste=""
              />
            </label>
            <div>
              <Button
                onClick={() => {
                  add(parseSerials(pasted));
                  setPasted("");
                }}
                disabled={!pasted.trim()}
              >
                {fm(tm.addPasted)}
              </Button>
            </div>
            <fieldset className="flex flex-wrap items-end gap-2">
              <legend className="mb-1 text-sm font-semibold text-fg">{fm(tm.range)}</legend>
              <label className={field}>
                {fm(tm.prefix)}
                <Input
                  value={range.prefix}
                  onChange={(e) => setRange({ ...range, prefix: e.target.value })}
                />
              </label>
              <label className={field}>
                {fm(tm.from)}
                <Input
                  inputMode="numeric"
                  value={range.from}
                  onChange={(e) => setRange({ ...range, from: e.target.value })}
                />
              </label>
              <label className={field}>
                {fm(tm.to)}
                <Input
                  inputMode="numeric"
                  value={range.to}
                  onChange={(e) => setRange({ ...range, to: e.target.value })}
                />
              </label>
              <label className={field}>
                {fm(tm.digits)}
                <Input
                  inputMode="numeric"
                  value={range.digits}
                  onChange={(e) => setRange({ ...range, digits: e.target.value })}
                />
              </label>
              <Button onClick={addRange}>{fm(tm.addRange)}</Button>
            </fieldset>
            <div className="flex flex-wrap items-center gap-2">
              <Button onClick={() => setScanning((on) => !on)} data-serial-scan="">
                {fm(scanning ? tm.stopScan : tm.scan)}
              </Button>
              {serials.length ? (
                <Button onClick={() => setSerials([])}>{fm(tm.clear)}</Button>
              ) : null}
            </div>
            {scanning ? (
              <video
                ref={videoRef}
                className="aspect-video w-full max-w-md rounded-md bg-surface-inverse"
                muted
                playsInline
                aria-label={fm(tm.camera)}
              />
            ) : null}
          </>
        )}
        {problem ? (
          <p className="text-sm text-fg-danger" role="alert">
            {problem}
          </p>
        ) : null}
        {note ? <p className="text-sm text-fg-warning">{note}</p> : null}
        <ul
          aria-label={fm(tm.chosen)}
          className="flex max-h-48 flex-wrap gap-1 overflow-y-auto"
          data-serial-chips=""
        >
          {serials.map((number) => (
            <li key={number}>
              <Badge>
                <span className="font-mono">{number}</span>
                {readOnly ? null : (
                  <button
                    type="button"
                    className="ms-1 inline-flex size-4 items-center"
                    aria-label={fm(tm.remove, { number })}
                    onClick={() => setSerials((all) => all.filter((n) => n !== number))}
                  >
                    <CloseIcon />
                  </button>
                )}
              </Badge>
            </li>
          ))}
        </ul>
      </div>
    </Dialog>
  );
}

interface BatchRowState extends BatchPickInput {
  available?: string;
  state?: ExpiryState;
  expiry?: string | null;
}

function BatchDialog({
  org,
  open,
  item,
  quantity,
  location,
  date,
  value,
  readOnly,
  onClose,
  onDone,
}: Readonly<DialogProps>) {
  const fm = useFormatMessage();
  const incoming = quantity > 0;
  const needed = Math.abs(quantity);
  const blank = (): BatchRowState => ({ number: "", qty: "", mfg_date: "", expiry_date: "" });
  const [rows, setRows] = useState<BatchRowState[]>(
    value?.batches?.length ? value.batches.map((b) => ({ ...b })) : [blank()],
  );
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [problem, setProblem] = useState("");
  const total = rows.reduce((sum, r) => sum + (Number(r.qty) || 0), 0);

  const suggest = async () => {
    const r = await trackingApi.suggest(org, {
      item: item.id,
      location,
      qty: String(needed),
      date,
    });
    if (r.status !== 200 || !("rows" in r.body)) {
      setProblem(fm(tm.failed));
      return;
    }
    const found = r.body as Suggestion;
    setProblem("");
    setSuggestion(found);
    const picked = found.rows.filter((s) => Number(s.take) > 0);
    setRows(
      picked.length
        ? picked.map((s) => ({
            number: s.batch.number,
            qty: s.take,
            available: s.available,
            state: s.expiry_state,
            expiry: s.batch.expiry_date,
          }))
        : [blank()],
    );
  };

  const set = (index: number, patch: Partial<BatchRowState>) =>
    setRows((all) => all.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const header = "px-2 py-1 text-start text-xs font-semibold text-fg-muted";
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? undefined : onClose())}
      title={fm(tm.batchTitle, { item: `${item.code} ${item.name}` })}
      description={fm(incoming ? tm.batchIntroIn : tm.batchIntroOut)}
      closeLabel={fm(tm.close)}
      size="lg"
      footer={
        <>
          <Button onClick={onClose}>{fm(tm.cancel)}</Button>
          {readOnly ? null : (
            <Button
              variant="primary"
              onClick={() => onDone(cleanTracking({ batches: rows }))}
              data-tracking-done=""
            >
              {fm(tm.done)}
            </Button>
          )}
        </>
      }
    >
      <div className="flex flex-col gap-3" data-batch-picker="">
        <p
          className={`text-sm font-semibold ${total === needed ? "text-fg-success" : "text-fg-danger"}`}
          role="status"
          data-batch-count=""
        >
          {fm(tm.count, { given: total, needed })}
        </p>
        {!incoming && !readOnly ? (
          <div>
            <Button onClick={() => void suggest()} data-batch-suggest="">
              {fm(tm.suggest)}
            </Button>
          </div>
        ) : null}
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm text-fg">
            <thead>
              <tr>
                <th className={header}>{fm(tm.batchNumber)}</th>
                {incoming ? (
                  <>
                    <th className={header}>{fm(tm.mfgDate)}</th>
                    <th className={header}>{fm(tm.expiryDate)}</th>
                  </>
                ) : (
                  <>
                    <th className={header}>{fm(tm.expiryDate)}</th>
                    <th className={header}>{fm(tm.available)}</th>
                  </>
                )}
                <th className={header}>{fm(tm.batchQty)}</th>
                <th className={header}>
                  <span className="sr-only">{fm(tm.remove, { number: "" })}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index} className="border-t border-border" data-batch-row="">
                  <td className="px-2 py-1">
                    <Input
                      aria-label={fm(tm.cellLabel, { column: fm(tm.batchNumber), row: index + 1 })}
                      value={row.number}
                      disabled={readOnly}
                      onChange={(e) => set(index, { number: e.target.value })}
                    />
                  </td>
                  {incoming ? (
                    <>
                      <td className="px-2 py-1">
                        <Input
                          type="date"
                          aria-label={fm(tm.cellLabel, { column: fm(tm.mfgDate), row: index + 1 })}
                          value={row.mfg_date ?? ""}
                          disabled={readOnly}
                          onChange={(e) => set(index, { mfg_date: e.target.value })}
                        />
                      </td>
                      <td className="px-2 py-1">
                        <Input
                          type="date"
                          aria-label={fm(tm.cellLabel, {
                            column: fm(tm.expiryDate),
                            row: index + 1,
                          })}
                          value={row.expiry_date ?? ""}
                          disabled={readOnly}
                          onChange={(e) => set(index, { expiry_date: e.target.value })}
                        />
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-2 py-1">
                        {row.state ? (
                          <ExpiryChip date={row.expiry ?? null} state={row.state} today={date} />
                        ) : null}
                      </td>
                      <td className="px-2 py-1">{row.available ?? ""}</td>
                    </>
                  )}
                  <td className="px-2 py-1">
                    <Input
                      inputMode="decimal"
                      aria-label={fm(tm.cellLabel, { column: fm(tm.batchQty), row: index + 1 })}
                      value={row.qty}
                      disabled={readOnly}
                      onChange={(e) => set(index, { qty: e.target.value })}
                    />
                  </td>
                  <td className="px-2 py-1">
                    {readOnly ? null : (
                      <button
                        type="button"
                        className="inline-flex size-6 items-center"
                        aria-label={fm(tm.removeBatch, { row: index + 1 })}
                        onClick={() =>
                          setRows((all) =>
                            all.length > 1 ? all.filter((_, i) => i !== index) : [blank()],
                          )
                        }
                      >
                        <CloseIcon />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {readOnly ? null : (
          <div>
            <Button onClick={() => setRows((all) => [...all, blank()])}>{fm(tm.addBatch)}</Button>
          </div>
        )}
        {suggestion && Number(suggestion.shortfall) > 0 ? (
          <p className="text-sm text-fg-danger" role="alert">
            {fm(tm.shortfall, { short: suggestion.shortfall })}
          </p>
        ) : null}
        {suggestion?.expired.length ? (
          <div className="flex flex-col text-sm text-fg-warning" data-batch-expired="">
            <span>
              {fm(tm.expiredSkipped, {
                numbers: suggestion.expired.map((s) => s.batch.number).join(", "),
              })}
            </span>
            <span>
              {fm(
                suggestion.expired_policy === "block"
                  ? tm.expiredPolicyBlock
                  : tm.expiredPolicyWarn,
              )}
            </span>
          </div>
        ) : null}
        {problem ? (
          <p className="text-sm text-fg-danger" role="alert">
            {problem}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
