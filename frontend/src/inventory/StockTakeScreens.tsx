"use client";

/**
 * Stock takes (H-07-T14, wireframe H-07.3, EXTRA X3 mobile stock-take).
 *
 * - `StockTakeList` — `/o/:org/inventory/stock-takes`: the counts with their status, "New stock
 *   take" (location, blind count on by default) → the new draft;
 * - `StockTakeScreen` — `/o/:org/inventory/stock-takes/:id`: **draft** → "Start count" (the
 *   snapshot); **counting** → the 375 px-first counting list: one card per line with 44 px −/+
 *   steppers and a numeric field (`inputMode="decimal"`, the phone's keypad), the find field
 *   (type or scanner wedge, Enter: an item code, SKU, barcode, batch or serial number adds one to
 *   its line and focuses it) and the camera scanner (the item barcode reader), "Save counts",
 *   "Add a found item", "Submit count" (optionally counting the rest as zero). A blind count shows
 *   no system quantities; **submitted** → the variance review (snapshot, moved since the start,
 *   expected, counted, variance), "Back to counting" and "Approve" — disabled, with the reason,
 *   for the person who counted when separate approval is on; **approved** → the count adjustment.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  Select,
  Switch,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import { itemsApi } from "@/items/api";
import { scanOnce } from "@/items/BarcodeField";

import { stockApi, type LocationRow } from "./api";
import {
  refusalText,
  stockTakeApi,
  type StockTake,
  type StockTakeLine,
  type StockTakeRow,
} from "./reorderApi";
import { rm, stm } from "./reorderMessages";

type Fm = ReturnType<typeof useFormatMessage>;

const TONES = {
  draft: "neutral",
  counting: "warning",
  submitted: "info",
  approved: "success",
  cancelled: "neutral",
} as const;

export function lineName(fm: Fm, line: StockTakeLine): string {
  const item = { code: line.item.code, name: line.item.name };
  if (line.batch) return fm(stm.lineBatch, { ...item, number: line.batch.number });
  if (line.serial) return fm(stm.lineSerial, { ...item, number: line.serial.number });
  return fm(stm.lineName, item);
}

/** The line a scanned / typed code names: batch or serial number, item code, SKU or barcode. */
export function findLine(lines: StockTakeLine[], code: string): StockTakeLine | undefined {
  const wanted = code.trim().toLowerCase();
  if (!wanted) return undefined;
  const same = (value: string | null | undefined) => (value ?? "").toLowerCase() === wanted;
  return (
    lines.find((l) => same(l.batch?.number) || same(l.serial?.number)) ??
    lines.find((l) => same(l.item.code) || same(l.item.sku) || same(l.item.barcode))
  );
}

/** A variance with its sign: "+2", "-1", "0". */
export function signed(value: string | null): string {
  if (value === null) return "";
  return Number(value) > 0 ? `+${value}` : value;
}

/** "12" + 1 → "13"; never below zero. */
export function step(value: string, delta: number): string {
  const next = Math.max(0, (Number(value) || 0) + delta);
  return String(Math.round(next * 1_000_000) / 1_000_000);
}

function StatusBadge({ status }: Readonly<{ status: StockTake["status"] }>) {
  const fm = useFormatMessage();
  return (
    <Badge tone={TONES[status]} data-status={status}>
      {fm(stm.statusLabel, { status })}
    </Badge>
  );
}

// ---- list ---------------------------------------------------------------------------------

export function StockTakeList({
  org,
  navigate,
}: Readonly<{ org: string; navigate?: (href: string) => void }>) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<StockTakeRow[] | null>(null);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [open, setOpen] = useState(false);
  const [location, setLocation] = useState("");
  const [blind, setBlind] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    void stockTakeApi.list(org).then((r) => {
      if (r.status === 200) setRows(r.body.results);
    });
    void stockApi.locations(org).then((r) => {
      if (r.status === 200) setLocations(r.body.results.filter((l) => l.status === "active"));
    });
  }, [org]);

  const create = async () => {
    setError("");
    const result = await stockTakeApi.create(org, { location, blind });
    if (result.status === 201) {
      const href = `/o/${org}/inventory/stock-takes/${result.body.id}`;
      if (navigate) navigate(href);
      else window.location.assign(href);
    } else {
      setError(refusalText(result.body));
    }
  };

  return (
    <div className="flex flex-col gap-4" data-stock-take-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(stm.listTitle)}</h1>
        <Dialog
          open={open}
          onOpenChange={setOpen}
          title={fm(stm.newTitle)}
          closeLabel={fm(stm.cancelDialog)}
          trigger={<Button variant="primary">{fm(stm.newTitle)}</Button>}
          footer={
            <>
              <Button onClick={() => setOpen(false)}>{fm(stm.cancelDialog)}</Button>
              <Button variant="primary" disabled={!location} onClick={() => void create()}>
                {fm(stm.create)}
              </Button>
            </>
          }
        >
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
              {fm(stm.location)}
              <Select
                aria-label={fm(stm.location)}
                placeholder={fm(stm.chooseLocation)}
                value={location || undefined}
                onValueChange={setLocation}
                options={locations.map((l) => ({
                  value: l.id,
                  label: fm(rm.codeName, { code: l.code, name: l.name }),
                }))}
              />
            </label>
            <Switch checked={blind} onCheckedChange={setBlind} label={fm(stm.blind)} />
            {error ? (
              <p role="alert" className="text-sm text-fg-danger">
                {error}
              </p>
            ) : null}
          </div>
        </Dialog>
      </div>
      {rows && !rows.length ? (
        <EmptyState title={fm(stm.empty)} body={fm(stm.emptyBody)} headingLevel={2} />
      ) : null}
      {rows?.length ? (
        <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
          {rows.map((row) => (
            <li key={row.id}>
              <Link
                href={`/o/${org}/inventory/stock-takes/${row.id}`}
                className="flex min-h-11 flex-wrap items-center gap-3 px-4 py-3 hover:bg-surface-muted"
              >
                <span className="font-semibold text-fg">{row.number || fm(stm.draftName)}</span>
                <span className="text-fg-muted">
                  {fm(rm.codeName, { code: row.location.code, name: row.location.name })}
                </span>
                <StatusBadge status={row.status} />
                <span className="ms-auto text-xs text-fg-muted">
                  {(row.started_at ?? row.created_at ?? "").slice(0, 10)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

// ---- one stock take -----------------------------------------------------------------------

export function StockTakeScreen({
  org,
  id,
  scan = scanOnce,
}: Readonly<{
  org: string;
  id: string;
  scan?: (video: HTMLVideoElement, signal: AbortSignal) => Promise<string | null>;
}>) {
  const fm = useFormatMessage();
  const [take, setTake] = useState<StockTake | null>(null);
  const [failed, setFailed] = useState(false);
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [zeroRest, setZeroRest] = useState(false);

  const show = useCallback((body: StockTake) => {
    setTake(body);
    setCounts(Object.fromEntries(body.lines.map((l) => [l.id, l.counted_qty ?? ""])));
    setDirty(new Set());
  }, []);
  const load = useCallback(async () => {
    setFailed(false);
    const result = await stockTakeApi.get(org, id);
    if (result.status === 200) show(result.body);
    else setFailed(true);
  }, [org, id, show]);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (
    run: () => ReturnType<typeof stockTakeApi.submit>,
    success?: string,
  ): Promise<boolean> => {
    setBusy(true);
    setMessage(null);
    const result = await run();
    setBusy(false);
    if (result.status === 200 || result.status === 201) {
      show(result.body);
      if (success) setMessage({ tone: "success", text: success });
      return true;
    }
    setMessage({ tone: "danger", text: refusalText(result.body) });
    return false;
  };

  const saveCounts = () =>
    act(
      () =>
        stockTakeApi.count(
          org,
          id,
          [...dirty]
            .filter((lineId) => counts[lineId] !== "")
            .map((lineId) => ({ id: lineId, counted_qty: counts[lineId]! })),
        ),
      fm(stm.savedCounts),
    );

  const submit = async () => {
    if (dirty.size && !(await saveCounts())) return;
    await act(() => stockTakeApi.submit(org, id, zeroRest));
  };

  if (failed) {
    return (
      <ErrorState
        title={fm(stm.loadFailed)}
        retryLabel={fm(stm.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  }
  if (!take) return null;

  const setCount = (lineId: string, value: string) => {
    setCounts((all) => ({ ...all, [lineId]: value }));
    setDirty((all) => new Set(all).add(lineId));
  };

  return (
    <div className="flex flex-col gap-4" data-stock-take={take.status}>
      <Link
        href={`/o/${org}/inventory/stock-takes`}
        className="text-sm text-fg-muted underline underline-offset-2"
      >
        {fm(stm.back)}
      </Link>
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-bold text-fg md:text-2xl">
          {fm(stm.heading, {
            name: take.number || fm(stm.draftName),
            location: take.location.name,
          })}
        </h1>
        <StatusBadge status={take.status} />
        {take.blind ? <Badge tone="neutral">{fm(stm.blindOn)}</Badge> : null}
        {take.status !== "draft" && take.status !== "cancelled" ? (
          // H-07-T16: the printable count sheet (Letter PDF).
          <a
            href={stockTakeApi.sheetUrl(org, take.id)}
            target="_blank"
            rel="noreferrer"
            className="ms-auto text-sm font-semibold underline underline-offset-2"
            data-print-sheet=""
          >
            {fm(stm.printSheet)}
          </a>
        ) : null}
      </div>
      {take.started_at ? (
        <p className="text-xs text-fg-muted">
          {fm(stm.meta, {
            date: take.started_at.slice(0, 10),
            person: take.started_by ?? "—",
            lines: take.summary.lines,
          })}
        </p>
      ) : null}
      {message ? (
        <p
          role={message.tone === "danger" ? "alert" : "status"}
          className={
            message.tone === "danger" ? "text-sm text-fg-danger" : "text-sm text-fg-success"
          }
        >
          {message.text}
        </p>
      ) : null}

      {take.status === "draft" ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-fg-muted">{fm(stm.startHelp)}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="primary"
              className="min-h-11"
              disabled={busy}
              onClick={() => void act(() => stockTakeApi.step(org, id, "start"))}
            >
              {fm(stm.start)}
            </Button>
            <Button
              className="min-h-11"
              disabled={busy}
              onClick={() => void act(() => stockTakeApi.step(org, id, "cancel"))}
            >
              {fm(stm.cancel)}
            </Button>
          </div>
        </div>
      ) : null}

      {take.status === "counting" ? (
        <CountView
          org={org}
          take={take}
          counts={counts}
          setCount={setCount}
          scan={scan}
          onAdded={show}
        >
          <div className="sticky bottom-0 flex flex-col gap-2 border-t border-border bg-surface py-3">
            <Checkbox
              checked={zeroRest}
              onCheckedChange={(value) => setZeroRest(value === true)}
              label={fm(stm.zeroRest)}
            />
            <div className="flex flex-wrap gap-2">
              <Button
                className="min-h-11 flex-1"
                disabled={busy || !dirty.size}
                onClick={() => void saveCounts()}
              >
                {fm(stm.save)}
              </Button>
              <Button
                variant="primary"
                className="min-h-11 flex-1"
                disabled={busy}
                onClick={() => void submit()}
              >
                {fm(stm.submit)}
              </Button>
            </div>
          </div>
        </CountView>
      ) : null}

      {take.status === "submitted" || take.status === "approved" ? (
        <ReviewTable take={take} />
      ) : null}

      {take.status === "submitted" ? (
        <div className="flex flex-col gap-2">
          <p className="text-xs text-fg-muted">{fm(stm.approveHelp)}</p>
          {!take.can_approve ? (
            <p className="text-sm text-fg-warning" data-sod="">
              {fm(stm.sodBlocked)}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button
              className="min-h-11"
              disabled={busy}
              onClick={() => void act(() => stockTakeApi.step(org, id, "reopen"))}
            >
              {fm(stm.reopen)}
            </Button>
            <Button
              variant="primary"
              className="min-h-11"
              disabled={busy || !take.can_approve}
              onClick={() => void act(() => stockTakeApi.step(org, id, "approve"))}
            >
              {fm(stm.approve)}
            </Button>
          </div>
        </div>
      ) : null}

      {take.status === "approved" ? (
        take.adjustment ? (
          <Link
            href={`/o/${org}/inventory/adjustments/${take.adjustment.id}`}
            className="text-sm font-semibold underline underline-offset-2"
          >
            {fm(stm.adjustment, { number: take.adjustment.number })}
          </Link>
        ) : (
          <p className="text-sm text-fg-muted">{fm(stm.noVariance)}</p>
        )
      ) : null}
    </div>
  );
}

function CountView({
  org,
  take,
  counts,
  setCount,
  scan,
  onAdded,
  children,
}: Readonly<{
  org: string;
  take: StockTake;
  counts: Record<string, string>;
  setCount: (lineId: string, value: string) => void;
  scan: (video: HTMLVideoElement, signal: AbortSignal) => Promise<string | null>;
  onAdded: (body: StockTake) => void;
  children: ReactNode;
}>) {
  const fm = useFormatMessage();
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [scanning, setScanning] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const fields = useRef<Record<string, HTMLInputElement | null>>({});
  const [found, setFound] = useState({ code: "", batch: "", qty: "1" });
  const [foundError, setFoundError] = useState("");

  const counted = take.lines.filter((l) => (counts[l.id] ?? "") !== "").length;

  const hit = (text: string) => {
    const line = findLine(take.lines, text);
    if (!line) {
      setNote(fm(stm.notFound, { code: text }));
      return;
    }
    const next = step(counts[line.id] ?? "", 1);
    setCount(line.id, next);
    setNote(fm(stm.found, { item: lineName(fm, line), qty: next }));
    fields.current[line.id]?.focus();
  };
  const onFind = (event: FormEvent) => {
    event.preventDefault();
    hit(code);
    setCode("");
  };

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
        hit(text);
      }
    };
    loop().catch(() => {
      if (!stop.signal.aborted) {
        setNote(fm(stm.noCamera));
        setScanning(false);
      }
    });
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one loop per scanning session
  }, [scanning]);

  const addFound = async (event: FormEvent) => {
    event.preventDefault();
    setFoundError("");
    const items = await itemsApi.list(org, { q: found.code.trim() });
    const wanted = found.code.trim().toLowerCase();
    const item =
      items.status === 200
        ? items.body.results.find(
            (i) => i.code.toLowerCase() === wanted || (i.sku ?? "").toLowerCase() === wanted,
          )
        : undefined;
    if (!item) {
      setFoundError(fm(stm.unknownItem, { code: found.code.trim() }));
      return;
    }
    const tracked = item.tracking_mode ?? "none";
    const result = await stockTakeApi.addLine(org, take.id, {
      item: item.id,
      qty: found.qty || "1",
      ...(tracked === "batch" ? { batch: found.batch } : {}),
      ...(tracked === "serial" ? { serial: found.batch } : {}),
    });
    if (result.status === 200) {
      onAdded(result.body);
      setFound({ code: "", batch: "", qty: "1" });
    } else {
      setFoundError(refusalText(result.body));
    }
  };

  return (
    <div className="flex max-w-xl flex-col gap-3" data-count-view="">
      <p className="text-sm text-fg-muted" data-progress="">
        {fm(stm.progress, { counted, lines: take.lines.length })}
      </p>
      <form onSubmit={onFind} className="flex gap-2">
        <Input
          className="min-h-11 flex-1"
          aria-label={fm(stm.scan)}
          placeholder={fm(stm.scan)}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          autoComplete="off"
          enterKeyHint="search"
        />
        <Button type="button" className="min-h-11" onClick={() => setScanning((on) => !on)}>
          {fm(scanning ? stm.stopCamera : stm.scanCamera)}
        </Button>
      </form>
      {scanning ? (
        <video
          ref={videoRef}
          className="aspect-video w-full rounded-md bg-surface-inverse"
          muted
          playsInline
          aria-label={fm(stm.camera)}
        />
      ) : null}
      {note ? (
        <p role="status" className="text-sm text-fg">
          {note}
        </p>
      ) : null}
      <ul className="flex flex-col gap-3">
        {take.lines.map((line) => {
          const name = lineName(fm, line);
          const value = counts[line.id] ?? "";
          return (
            <li
              key={line.id}
              className="flex flex-col gap-2 rounded-lg border border-border bg-surface-subtle p-3"
              data-line={line.item.code}
            >
              <span className="font-semibold text-fg">{name}</span>
              {take.show_system && line.snapshot_qty !== null ? (
                <span className="text-xs text-fg-muted">
                  {fm(stm.system, { qty: line.snapshot_qty })}
                </span>
              ) : null}
              <div className="flex items-center gap-2">
                <Button
                  className="h-11 w-11"
                  aria-label={fm(stm.minus, { item: name })}
                  onClick={() => setCount(line.id, step(value, -1))}
                >
                  {fm(stm.minusSign)}
                </Button>
                <Input
                  ref={(node) => {
                    fields.current[line.id] = node;
                  }}
                  className="h-11 w-28 text-center text-lg font-semibold"
                  inputMode="decimal"
                  aria-label={fm(stm.countLabel, { item: name })}
                  value={value}
                  onChange={(e) => setCount(line.id, e.target.value)}
                />
                <Button
                  className="h-11 w-11"
                  aria-label={fm(stm.plus, { item: name })}
                  onClick={() => setCount(line.id, step(value, 1))}
                >
                  {fm(stm.plusSign)}
                </Button>
                <span className="text-sm text-fg-muted">{line.item.base_unit}</span>
              </div>
            </li>
          );
        })}
      </ul>
      <form
        onSubmit={(e) => void addFound(e)}
        className="flex flex-col gap-2 rounded-lg border border-border p-3"
      >
        <h2 className="text-sm font-semibold text-fg">{fm(stm.addFound)}</h2>
        <Input
          className="min-h-11"
          aria-label={fm(stm.itemCode)}
          placeholder={fm(stm.itemCode)}
          value={found.code}
          onChange={(e) => setFound((f) => ({ ...f, code: e.target.value }))}
        />
        <div className="flex gap-2">
          <Input
            className="min-h-11 flex-1"
            aria-label={fm(stm.batchOrSerial)}
            placeholder={fm(stm.batchOrSerial)}
            value={found.batch}
            onChange={(e) => setFound((f) => ({ ...f, batch: e.target.value }))}
          />
          <Input
            className="min-h-11 w-24"
            inputMode="decimal"
            aria-label={fm(stm.qty)}
            value={found.qty}
            onChange={(e) => setFound((f) => ({ ...f, qty: e.target.value }))}
          />
        </div>
        {foundError ? (
          <p role="alert" className="text-sm text-fg-danger">
            {foundError}
          </p>
        ) : null}
        <Button type="submit" className="min-h-11" disabled={!found.code.trim()}>
          {fm(stm.add)}
        </Button>
      </form>
      {children}
    </div>
  );
}

function ReviewTable({ take }: Readonly<{ take: StockTake }>) {
  const fm = useFormatMessage();
  const cell = "px-2 py-2";
  return (
    <div className="overflow-x-auto rounded-lg border border-border" data-variance-review="">
      <table className="w-full min-w-[40rem] text-sm">
        <thead>
          <tr className="border-b border-border bg-surface-muted text-xs text-fg-muted">
            <th className={`${cell} text-start`}>{fm(stm.item)}</th>
            <th className={`${cell} text-end`}>{fm(stm.snapshot)}</th>
            <th className={`${cell} text-end`}>{fm(stm.moved)}</th>
            <th className={`${cell} text-end`}>{fm(stm.expected)}</th>
            <th className={`${cell} text-end`}>{fm(stm.counted)}</th>
            <th className={`${cell} text-end`}>{fm(stm.variance)}</th>
          </tr>
        </thead>
        <tbody>
          {take.lines.map((line) => {
            const variance = Number(line.variance ?? 0);
            return (
              <tr key={line.id} className="border-b border-border" data-line={line.item.code}>
                <th scope="row" className={`${cell} text-start font-semibold text-fg`}>
                  {lineName(fm, line)}
                </th>
                <td className={`${cell} text-end`}>{line.snapshot_qty}</td>
                <td className={`${cell} text-end`}>{line.moved_qty}</td>
                <td className={`${cell} text-end`}>{line.expected_qty}</td>
                <td className={`${cell} text-end`}>{line.counted_qty}</td>
                <td
                  className={`${cell} text-end font-semibold ${variance < 0 ? "text-fg-danger" : variance > 0 ? "text-fg-success" : "text-fg"}`}
                  data-variance={line.variance ?? ""}
                >
                  {signed(line.variance)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
