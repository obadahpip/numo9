"use client";

/**
 * Stock adjustment and transfer editors (H-04-T15, wireframes H-04.1 / H-04.2) on the document
 * line grid (`LineGrid` of `@numo9/ui`, the DocumentGrid base): date, the reason picker (each
 * reason with the account it posts to) and location (adjustments), the From / To location
 * pickers (transfers), reference, notes, and lines — item picker, quantity (+/− on adjustments),
 * unit (any unit of the item; stock moves in its base unit), unit cost per base unit (positive
 * adjustment lines), base quantity and on hand once saved. "Save draft" keeps it; "Post" saves and
 * posts (movements and journal); a posted document is read-only with Reverse (reason required)
 * and links to its journal and movements. The server's refusals are shown as sent: insufficient
 * stock naming the quantity and location, a locked date naming the lock (423).
 *
 * H-06-T11: lines of batch- or serial-tracked items get the "Batches / serials" picker cell
 * (`TrackingCell`), opened with Ctrl+B from any cell of the line (LineGrid `shortcuts`): paste
 * many, range generator and scan for serials, first-expiry-first-out suggestion for batches
 * going out (adjustments: from the adjustment's location; transfers: from the source). The
 * picker counts in the line's quantity as typed; the server checks the base quantity on posting.
 */
import {
  Badge,
  Button,
  Dialog,
  Input,
  ItemPicker,
  LineGrid,
  UnitPicker,
  type AppLocale,
  type DocumentLine,
  type LineColumn,
  type PickerItem,
  type PickerUnit,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useDocumentLinesLabels } from "@/documents/labels";
import { useFormatMessage } from "@/i18n";
import { itemsApi, unitsApi } from "@/items/api";

import {
  documentsApi,
  refusal,
  stockApi,
  type DocumentInput,
  type DocumentKind,
  type LocationRow,
  type ReasonRow,
  type StockDocument,
} from "./api";
import { dm } from "./documentMessages";
import type { TrackingValue } from "./trackingApi";
import { tm } from "./trackingMessages";
import {
  TrackingCell,
  TrackingDialog,
  cleanTracking,
  lineQty,
  type TrackedItem,
} from "./TrackingPicker";

interface Header {
  date: string;
  reason: string;
  location: string;
  from: string;
  to: string;
  reference: string;
  notes: string;
}

let lineSeq = 0;
const newLine = (): DocumentLine => ({
  id: `new-${++lineSeq}`,
  item: null,
  quantity: "",
  unit: null,
  unitCost: "",
  baseQty: "",
  onHand: "",
  tracking: null,
});

export function linesOf(document: StockDocument): DocumentLine[] {
  return document.lines.map((line) => ({
    id: line.id,
    item: line.item.id,
    quantity: line.quantity,
    unit: line.unit?.id ?? null,
    unitCost: line.unit_cost ?? "",
    baseQty: line.base_qty ? `${line.base_qty} ${line.item.base_unit ?? ""}`.trim() : "",
    onHand: line.on_hand,
    tracking: line.tracking && Object.keys(line.tracking).length ? line.tracking : null,
  }));
}

export function inputOf(
  kind: DocumentKind,
  header: Header,
  lines: DocumentLine[],
  version?: number,
): DocumentInput {
  const rows = lines
    .filter((line) => line.item && String(line.quantity ?? "").trim())
    .map((line) => {
      const tracking = cleanTracking(line.tracking as TrackingValue | null);
      return {
        item: String(line.item),
        unit: line.unit ? String(line.unit) : null,
        quantity: String(line.quantity).replace("−", "-").trim(),
        ...(kind === "adjustments"
          ? { unit_cost: String(line.unitCost ?? "").trim() || null }
          : {}),
        ...(tracking ? { tracking } : {}),
      };
    });
  const body: DocumentInput = {
    date: header.date,
    reference: header.reference,
    notes: header.notes,
    lines: rows,
    ...(version !== undefined ? { version } : {}),
  };
  if (kind === "adjustments") {
    body.location = header.location;
    body.reason = header.reason || null;
  } else {
    body.from_location = header.from;
    body.to_location = header.to;
  }
  return body;
}

export function StockDocumentEditor({
  org,
  kind,
  id,
}: Readonly<{ org: string; kind: DocumentKind; id?: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const baseLabels = useDocumentLinesLabels("purchase");
  const adjustment = kind === "adjustments";
  const [document, setDocument] = useState<StockDocument | null>(null);
  const [header, setHeader] = useState<Header>({
    date: new Date().toISOString().slice(0, 10),
    reason: "",
    location: "",
    from: "",
    to: "",
    reference: "",
    notes: "",
  });
  const [lines, setLines] = useState<DocumentLine[]>([newLine()]);
  const [items, setItems] = useState<PickerItem[]>([]);
  const [tracked, setTracked] = useState<Record<string, TrackedItem>>({});
  const [picking, setPicking] = useState<string | null>(null);
  const [units, setUnits] = useState<PickerUnit[]>([]);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [reasons, setReasons] = useState<ReasonRow[]>([]);
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");
  const [reversing, setReversing] = useState(false);
  const [reverseReason, setReverseReason] = useState("");
  const [reverseDate, setReverseDate] = useState("");
  const [busy, setBusy] = useState(false);

  const show = useCallback((doc: StockDocument) => {
    setDocument(doc);
    setHeader({
      date: doc.date,
      reason: doc.reason?.id ?? "",
      location: doc.location?.id ?? "",
      from: doc.from_location?.id ?? "",
      to: doc.to_location?.id ?? "",
      reference: doc.reference,
      notes: doc.notes,
    });
    setLines(doc.status === "draft" ? [...linesOf(doc), newLine()] : linesOf(doc));
    setTracked((known) => {
      const next = { ...known };
      for (const line of doc.lines)
        next[line.item.id] = { ...line.item, tracking_mode: line.item.tracking_mode ?? "none" };
      return next;
    });
  }, []);

  useEffect(() => {
    void itemsApi.list(org, { types: ["tracked"], limit: 200 }).then((r) => {
      if (r.status === 200) {
        setTracked((known) => {
          const next = { ...known };
          for (const i of r.body.results)
            next[i.id] = { id: i.id, code: i.code, name: i.name, tracking_mode: i.tracking_mode };
          return next;
        });
        setItems(
          r.body.results.map((i) => ({
            id: i.id,
            code: i.code,
            name: i.name,
            type: i.type,
            sku: i.sku,
            barcode: i.barcode,
          })),
        );
      }
    });
    void unitsApi.list(org).then((r) => {
      if (r.status === 200) setUnits(r.body.results);
    });
    void stockApi.locations(org).then((r) => {
      if (r.status !== 200) return;
      setLocations(r.body.results);
      const main = r.body.results.find((l) => l.is_default) ?? r.body.results[0];
      if (main && !id)
        setHeader((h) => ({ ...h, location: h.location || main.id, from: h.from || main.id }));
    });
    if (adjustment)
      void documentsApi.reasons(org).then((r) => {
        if (r.status === 200) setReasons(r.body.results);
      });
    if (id)
      void documentsApi.get(org, kind, id).then((r) => {
        if (r.status === 200) show(r.body);
      });
  }, [org, kind, id, adjustment, show]);

  const readOnly = document !== null && document.status !== "draft";

  const columns: LineColumn[] = useMemo(() => {
    const cols: LineColumn[] = [
      {
        id: "item",
        header: fm(dm.item),
        kind: "custom",
        render: (cell) => (
          <ItemPicker
            id={cell.id}
            aria-label={cell.label}
            items={items}
            value={(cell.value as string | null) ?? null}
            onChange={(value) => cell.onChange(value)}
            typeLabels={{
              tracked: fm(dm.tracked),
              untracked: fm(dm.goods),
              service: fm(dm.service),
            }}
            emptyMessage={fm(dm.none)}
            placeholder={fm(dm.pickItem)}
            disabled={readOnly}
          />
        ),
      },
      {
        id: "quantity",
        header: fm(adjustment ? dm.quantity : dm.transferQty),
        kind: "text",
        width: 130,
      },
      {
        id: "unit",
        header: fm(dm.unit),
        kind: "custom",
        width: 150,
        render: (cell) => (
          <UnitPicker
            id={cell.id}
            aria-label={cell.label}
            units={units}
            value={(cell.value as string | null) ?? null}
            onChange={(value) => cell.onChange(value)}
            emptyLabel={fm(dm.defaultUnit)}
            disabled={readOnly}
          />
        ),
      },
    ];
    if (adjustment)
      cols.push({ id: "unitCost", header: fm(dm.unitCost), kind: "money", width: 170 });
    if (Object.values(tracked).some((i) => i.tracking_mode && i.tracking_mode !== "none"))
      cols.push({
        id: "tracking",
        header: fm(tm.column),
        kind: "custom",
        width: 190,
        render: (cell) => (
          <TrackingCell
            id={cell.id}
            label={cell.label}
            item={cell.line.item ? tracked[String(cell.line.item)] : undefined}
            quantity={cell.line.quantity}
            value={(cell.value as TrackingValue | null) ?? undefined}
            onOpen={() => setPicking(cell.line.id)}
          />
        ),
      });
    cols.push(
      { id: "baseQty", header: fm(dm.baseQty), kind: "text", readOnly: true, width: 120 },
      { id: "onHand", header: fm(dm.onHand), kind: "text", readOnly: true, width: 110 },
    );
    return cols;
  }, [fm, items, units, adjustment, readOnly, tracked]);

  const pickingLine = picking ? lines.find((line) => line.id === picking) : undefined;
  const pickingItem = pickingLine?.item ? tracked[String(pickingLine.item)] : undefined;
  const openPicker = (line: DocumentLine) => {
    const item = line.item ? tracked[String(line.item)] : undefined;
    if (item?.tracking_mode && item.tracking_mode !== "none") setPicking(line.id);
  };

  const save = async (): Promise<StockDocument | null> => {
    setBusy(true);
    const body = inputOf(kind, header, lines, document?.version);
    const r = document
      ? await documentsApi.update(org, kind, document.id, body)
      : await documentsApi.create(org, kind, body);
    setBusy(false);
    if (r.status === 200 || r.status === 201) {
      show(r.body);
      // The draft's own URL without leaving the editor (no remount: the notice stays).
      if (!document)
        window.history.replaceState(null, "", `/o/${org}/inventory/${kind}/${r.body.id}`);
      return r.body;
    }
    setNotice("");
    setProblem(refusal(r.body) || fm(dm.failed));
    return null;
  };

  const saveDraft = async () => {
    const saved = await save();
    if (saved) {
      setProblem("");
      setNotice(fm(dm.saved));
    }
  };

  const post = async () => {
    const saved = await save();
    if (!saved) return;
    setBusy(true);
    const r = await documentsApi.post(org, kind, saved.id);
    setBusy(false);
    if (r.status === 200) {
      show(r.body);
      setProblem("");
      setNotice(fm(dm.posted, { number: r.body.number }));
    } else {
      setNotice("");
      setProblem(refusal(r.body) || fm(dm.failed));
    }
  };

  const reverse = async () => {
    if (!document) return;
    const r = await documentsApi.reverse(org, kind, document.id, {
      reason: reverseReason,
      ...(reverseDate ? { date: reverseDate } : {}),
    });
    setReversing(false);
    if (r.status === 200) {
      show(r.body);
      setProblem("");
      setNotice(fm(dm.reversed, { number: r.body.number }));
    } else {
      setNotice("");
      setProblem(refusal(r.body) || fm(dm.failed));
    }
  };

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const title = !document
    ? fm(adjustment ? dm.newAdjustment : dm.newTransfer)
    : document.number
      ? fm(adjustment ? dm.adjustmentTitle : dm.transferTitle, { number: document.number })
      : fm(adjustment ? dm.draftAdjustment : dm.draftTransfer);
  const status = document?.status ?? "draft";
  const statusLabel = fm(
    status === "posted"
      ? dm.statusPosted
      : status === "reversed"
        ? dm.statusReversed
        : dm.statusDraft,
  );
  const locationOptions = locations.map((loc) => (
    <option key={loc.id} value={loc.id}>
      {loc.path}
    </option>
  ));

  return (
    <div className="flex flex-col gap-5" data-stock-document={kind}>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{title}</h1>
        <Badge tone={status === "posted" ? "success" : status === "reversed" ? "neutral" : "info"}>
          {statusLabel}
        </Badge>
        <Link
          href={`/o/${org}/inventory/${kind}`}
          className="ms-auto text-sm text-fg-link underline"
        >
          {fm(adjustment ? dm.adjustmentsTitle : dm.transfersTitle)}
        </Link>
      </div>
      {document?.posted_by ? (
        <p className="text-sm text-fg-muted">{fm(dm.postedBy, { name: document.posted_by })}</p>
      ) : null}
      {document?.status === "reversed" ? (
        <p className="text-sm text-fg-muted">
          {fm(dm.reversalNote, {
            date: document.reversal_date ?? "",
            reason: document.reversal_reason,
          })}
        </p>
      ) : null}
      <div className="grid gap-3 md:grid-cols-4">
        <label className={field}>
          {fm(dm.date)}
          <Input
            type="date"
            value={header.date}
            disabled={readOnly}
            onChange={(e) => setHeader({ ...header, date: e.target.value })}
          />
        </label>
        {adjustment ? (
          <>
            <label className={field}>
              {fm(dm.reason)}
              <select
                className={select}
                value={header.reason}
                disabled={readOnly}
                onChange={(e) => setHeader({ ...header, reason: e.target.value })}
              >
                <option value="">{fm(dm.chooseReason)}</option>
                {reasons.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.account
                      ? fm(dm.reasonOption, {
                          reason: r.label,
                          account: `${r.account.code} ${r.account.name}`,
                        })
                      : r.label}
                  </option>
                ))}
              </select>
            </label>
            <label className={field}>
              {fm(dm.location)}
              <select
                className={select}
                value={header.location}
                disabled={readOnly}
                onChange={(e) => setHeader({ ...header, location: e.target.value })}
              >
                {locationOptions}
              </select>
            </label>
          </>
        ) : (
          <>
            <label className={field}>
              {fm(dm.from)}
              <select
                className={select}
                value={header.from}
                disabled={readOnly}
                onChange={(e) => setHeader({ ...header, from: e.target.value })}
              >
                <option value="" />
                {locationOptions}
              </select>
            </label>
            <label className={field}>
              {fm(dm.to)}
              <select
                className={select}
                value={header.to}
                disabled={readOnly}
                onChange={(e) => setHeader({ ...header, to: e.target.value })}
              >
                <option value="" />
                {locationOptions}
              </select>
            </label>
          </>
        )}
        <label className={field}>
          {fm(dm.reference)}
          <Input
            value={header.reference}
            disabled={readOnly}
            onChange={(e) => setHeader({ ...header, reference: e.target.value })}
          />
        </label>
      </div>
      <LineGrid
        lines={lines}
        onChange={setLines}
        columns={columns}
        newLine={newLine}
        labels={{ ...baseLabels, grid: fm(dm.grid) }}
        locale={locale}
        readOnly={readOnly}
        shortcuts={{ b: openPicker }}
      />
      {pickingLine && pickingItem ? (
        <TrackingDialog
          org={org}
          open
          item={pickingItem}
          quantity={
            adjustment ? lineQty(pickingLine.quantity) : -Math.abs(lineQty(pickingLine.quantity))
          }
          location={adjustment ? header.location : header.from}
          date={header.date}
          value={(pickingLine.tracking as TrackingValue | null) ?? undefined}
          readOnly={readOnly}
          onClose={() => setPicking(null)}
          onDone={(value) => {
            setLines((all) =>
              all.map((line) => (line.id === pickingLine.id ? { ...line, tracking: value } : line)),
            );
            setPicking(null);
          }}
        />
      ) : null}
      <label className={field}>
        {fm(dm.notes)}
        <textarea
          className="min-h-20 rounded-md border border-border bg-surface p-2 text-sm text-fg"
          value={header.notes}
          disabled={readOnly}
          onChange={(e) => setHeader({ ...header, notes: e.target.value })}
        />
      </label>
      {notice ? (
        <p role="status" className="text-sm text-fg-success" data-document-notice="">
          {notice}
        </p>
      ) : null}
      {problem ? (
        <p
          role="alert"
          data-document-problem=""
          className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
        >
          {problem}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {document?.journal?.url ? (
          <Link href={document.journal.url} className="text-sm text-fg-link underline">
            {fm(dm.journal, { number: document.journal.number })}
          </Link>
        ) : null}
        {document?.value && document.status !== "draft" ? (
          <span className="text-sm text-fg-muted">{fm(dm.value, { amount: document.value })}</span>
        ) : null}
        {document && document.status !== "draft" ? (
          <Link
            href={`/o/${org}/inventory/movements?source_type=${kind === "adjustments" ? "inventory.adjustment" : "inventory.transfer"}&source_id=${document.id}`}
            className="text-sm text-fg-link underline"
          >
            {fm(dm.viewMovements)}
          </Link>
        ) : null}
        <span className="ms-auto flex gap-2">
          {readOnly ? (
            document?.status === "posted" ? (
              <Button variant="danger" onClick={() => setReversing(true)}>
                {fm(dm.reverse)}
              </Button>
            ) : null
          ) : (
            <>
              <Button disabled={busy} onClick={() => void saveDraft()}>
                {fm(dm.saveDraft)}
              </Button>
              <Button variant="primary" disabled={busy} onClick={() => void post()}>
                {fm(dm.post)}
              </Button>
              <Button onClick={() => router.push(`/o/${org}/inventory/${kind}`)}>
                {fm(dm.cancel)}
              </Button>
            </>
          )}
        </span>
      </div>
      <Dialog
        open={reversing}
        onOpenChange={setReversing}
        title={fm(dm.reverseTitle, { number: document?.number ?? "" })}
        description={fm(dm.reverseIntro)}
        closeLabel={fm(dm.cancel)}
        footer={
          <>
            <Button onClick={() => setReversing(false)}>{fm(dm.cancel)}</Button>
            <Button
              variant="danger"
              disabled={reverseReason.trim().length < 3}
              onClick={() => void reverse()}
            >
              {fm(dm.reverse)}
            </Button>
          </>
        }
      >
        <div className="grid gap-3 md:grid-cols-2">
          <label className={field}>
            {fm(dm.date)}
            <Input
              type="date"
              value={reverseDate}
              onChange={(e) => setReverseDate(e.target.value)}
            />
          </label>
          <label className={field}>
            {fm(dm.reverseReason)}
            <Input value={reverseReason} onChange={(e) => setReverseReason(e.target.value)} />
          </label>
        </div>
      </Dialog>
    </div>
  );
}

/** The adjustments or transfers list (H-04-T15): number, date, status, lines; drafts first. */
export function StockDocumentList({ org, kind }: Readonly<{ org: string; kind: DocumentKind }>) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<StockDocument[] | null>(null);
  useEffect(() => {
    void documentsApi.list(org, kind).then((r) => {
      if (r.status === 200) setRows(r.body.results);
    });
  }, [org, kind]);
  const adjustment = kind === "adjustments";
  const cell = "px-3 py-2";
  return (
    <div className="flex flex-col gap-4" data-stock-documents={kind}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(adjustment ? dm.adjustmentsTitle : dm.transfersTitle)}
        </h1>
        <Link
          href={`/o/${org}/inventory/${kind}/new`}
          className="rounded-md bg-surface-accent px-4 py-2 text-sm font-semibold text-fg-on-accent"
        >
          {fm(adjustment ? dm.newAdjustment : dm.newTransfer)}
        </Link>
      </div>
      {rows && rows.length === 0 ? <p className="text-sm text-fg-muted">{fm(dm.none)}</p> : null}
      {rows && rows.length > 0 ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm text-fg">
            <thead className="bg-surface-muted">
              <tr>
                <th className={`${cell} text-start`}>{fm(dm.number)}</th>
                <th className={`${cell} text-start`}>{fm(dm.date)}</th>
                <th className={`${cell} text-start`}>{fm(adjustment ? dm.reason : dm.from)}</th>
                <th className={`${cell} text-start`}>{fm(adjustment ? dm.location : dm.to)}</th>
                <th className={`${cell} text-start`}>{fm(dm.status)}</th>
                <th className={`${cell} text-end`}>{fm(dm.lines)}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-t border-border">
                  <td className={cell}>
                    <Link
                      href={`/o/${org}/inventory/${kind}/${row.id}`}
                      className="text-fg-link underline"
                    >
                      {row.number || fm(dm.draftNumber)}
                    </Link>
                  </td>
                  <td className={cell}>{row.date}</td>
                  <td className={cell}>
                    {adjustment ? (row.reason?.label ?? "") : row.from_location?.name}
                  </td>
                  <td className={cell}>
                    {adjustment ? row.location?.name : row.to_location?.name}
                  </td>
                  <td className={cell}>
                    {fm(
                      row.status === "posted"
                        ? dm.statusPosted
                        : row.status === "reversed"
                          ? dm.statusReversed
                          : dm.statusDraft,
                    )}
                  </td>
                  <td className={`${cell} text-end`}>{row.lines.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
