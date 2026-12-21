"use client";

/**
 * Traceability report (H-06-T12, wireframe H-06.3), `/o/:org/inventory/trace`: find a batch or a
 * serial number (by number or item code), then see where it came from — receipts with their
 * suppliers — and where it went — documents with their customers, transfers from → to,
 * adjustments — with the customers summed (the recall list); a serial shows its whole chain in
 * date order (a return and a re-sale included). Opened directly with `?batch=<id>` or
 * `?serial=<id>` (the item's Batches/Serials tab, the expiry alert). Every document links to
 * its page; reversals are tagged.
 */
import { Badge, Button, Input } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { ExpiryChip, todayIso } from "./ExpiryChip";
import { serialStatusLabel } from "./ItemTrackingScreen";
import {
  trackingApi,
  type BatchRow,
  type ContactTotal,
  type SerialRow,
  type Trace,
  type TraceRow,
} from "./trackingApi";
import { tm } from "./trackingMessages";

type Kind = "batch" | "serial";

export function TraceScreen({
  org,
  batch = "",
  serial = "",
  today = todayIso(),
}: Readonly<{ org: string; batch?: string; serial?: string; today?: string }>) {
  const fm = useFormatMessage();
  const [kind, setKind] = useState<Kind>(serial ? "serial" : "batch");
  const [q, setQ] = useState("");
  const [searched, setSearched] = useState("");
  const [matches, setMatches] = useState<(BatchRow | SerialRow)[] | null>(null);
  const [trace, setTrace] = useState<Trace | null>(null);
  const [failed, setFailed] = useState(false);

  const open = useCallback(
    async (which: Kind, id: string) => {
      const r =
        which === "batch"
          ? await trackingApi.batchTrace(org, id)
          : await trackingApi.serialTrace(org, id);
      if (r.status === 200) {
        setTrace(r.body);
        setFailed(false);
      } else setFailed(true);
    },
    [org],
  );

  useEffect(() => {
    if (batch) void open("batch", batch);
    else if (serial) void open("serial", serial);
  }, [batch, serial, open]);

  const search = async () => {
    const text = q.trim();
    if (!text) return;
    setSearched(text);
    const r =
      kind === "batch"
        ? await trackingApi.batches(org, { q: text, limit: 50 })
        : await trackingApi.serials(org, { q: text, limit: 50 });
    if (r.status !== 200) {
      setFailed(true);
      return;
    }
    setMatches(r.body.results);
    if (r.body.results.length === 1) void open(kind, r.body.results[0]!.id);
  };

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  return (
    <div className="flex max-w-6xl flex-col gap-5" data-trace-screen="">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(tm.traceTitle)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(tm.traceIntro)}</p>
      </div>
      <form
        role="search"
        aria-label={fm(tm.find)}
        className="flex flex-wrap items-end gap-3 rounded-md border border-border bg-surface-muted p-3"
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <label className={field}>
          {fm(tm.kindLabel)}
          <select
            className={select}
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as Kind);
              setMatches(null);
            }}
          >
            <option value="batch">{fm(tm.kindBatch)}</option>
            <option value="serial">{fm(tm.kindSerial)}</option>
          </select>
        </label>
        <label className={`${field} min-w-64 flex-1`}>
          {fm(tm.searchLabel)}
          <Input value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <Button type="submit" variant="primary">
          {fm(tm.searchButton)}
        </Button>
      </form>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tm.loadFailed)}
        </p>
      ) : null}
      {matches && matches.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(tm.noMatch, { q: searched })}</p>
      ) : null}
      {matches && matches.length > 1 ? (
        <ul aria-label={fm(tm.matches)} className="flex flex-wrap gap-2">
          {matches.map((m) => (
            <li key={m.id}>
              <Button onClick={() => void open(kind, m.id)}>
                {fm(tm.match, { number: m.number, code: m.item.code, name: m.item.name })}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {trace ? <TraceView org={org} trace={trace} today={today} /> : null}
    </div>
  );
}

function TraceView({ org, trace, today }: Readonly<{ org: string; trace: Trace; today: string }>) {
  const fm = useFormatMessage();
  const card = "flex flex-col gap-2 rounded-md border border-border p-4";
  return (
    <div className="flex flex-col gap-4" data-trace={trace.kind}>
      {trace.batch ? (
        <section className={card} aria-labelledby="trace-heading">
          <div className="flex flex-wrap items-center gap-3">
            <h2 id="trace-heading" className="text-lg font-semibold text-fg">
              {fm(tm.batchHeading, {
                number: trace.batch.number,
                code: trace.batch.item.code,
                name: trace.batch.item.name,
              })}
            </h2>
            <ExpiryChip
              date={trace.batch.expiry_date}
              state={trace.batch.expiry_state}
              today={today}
            />
          </div>
          <p className="text-sm text-fg">
            {fm(tm.batchFacts, {
              made: trace.batch.mfg_date ?? fm(tm.notTracked),
              received: trace.received ?? "0",
              onHand: trace.batch.on_hand,
            })}
          </p>
          {trace.batch.levels.length ? (
            <ul className="flex flex-wrap gap-2 text-sm text-fg" data-trace-levels="">
              {trace.batch.levels.map((level) => (
                <li key={level.location.id}>
                  <Badge>
                    {fm(tm.levelsLine, { location: level.location.name, qty: level.qty })}
                  </Badge>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
      {trace.serial ? (
        <section className={card} aria-labelledby="trace-heading">
          <h2 id="trace-heading" className="text-lg font-semibold text-fg">
            {fm(tm.serialHeading, {
              number: trace.serial.number,
              code: trace.serial.item.code,
              name: trace.serial.item.name,
            })}
          </h2>
          <p className="text-sm text-fg">
            {fm(tm.serialAt, {
              status: serialStatusLabel(fm, trace.serial.status),
              location: trace.serial.location?.name ?? fm(tm.notTracked),
            })}
          </p>
        </section>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className={card} data-trace-backward="">
          <h3 className="text-base font-semibold text-fg">{fm(tm.backward)}</h3>
          <Rows org={org} rows={trace.backward} />
          <Totals title={fm(tm.suppliers)} rows={trace.suppliers} />
        </section>
        <section className={card} data-trace-forward="">
          <h3 className="text-base font-semibold text-fg">{fm(tm.forward)}</h3>
          <Rows org={org} rows={trace.forward} />
          <Totals title={fm(tm.customers)} rows={trace.customers} data="customers" />
        </section>
      </div>
      {trace.kind === "serial" ? (
        <section className={card} data-trace-chain="">
          <h3 className="text-base font-semibold text-fg">{fm(tm.chain)}</h3>
          <Rows org={org} rows={trace.chain} />
        </section>
      ) : null}
    </div>
  );
}

function Rows({ org, rows }: Readonly<{ org: string; rows: TraceRow[] }>) {
  const fm = useFormatMessage();
  if (!rows.length) return <p className="text-sm text-fg-muted">{fm(tm.noneYet)}</p>;
  const cell = "px-2 py-1";
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm text-fg">
        <thead>
          <tr className="text-xs text-fg-muted">
            <th className={`${cell} text-start`}>{fm(tm.colDate)}</th>
            <th className={`${cell} text-start`}>{fm(tm.colDocument)}</th>
            <th className={`${cell} text-start`}>{fm(tm.colWho)}</th>
            <th className={`${cell} text-end`}>{fm(tm.colQty)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.movement} className="border-t border-border" data-trace-row={row.type}>
              <td className={cell}>{row.date}</td>
              <td className={cell}>
                {row.source?.url ? (
                  <Link
                    href={row.source.url.replace(/^\/o\/[^/]+\//, `/o/${org}/`)}
                    className="text-fg-link underline"
                  >
                    {row.source.label}
                  </Link>
                ) : (
                  (row.source?.label ?? row.type)
                )}
                {row.is_reversal ? <Badge className="ms-1">{fm(tm.reversalTag)}</Badge> : null}
                {row.reversed ? <Badge className="ms-1">{fm(tm.reversedTag)}</Badge> : null}
              </td>
              <td className={cell}>
                {row.to_location
                  ? fm(tm.transferTo, {
                      from: row.location?.name ?? "",
                      to: row.to_location.name,
                    })
                  : (row.contact?.name ?? row.location?.name ?? "")}
              </td>
              <td className={`${cell} text-end`}>{row.qty}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Totals({
  title,
  rows,
  data,
}: Readonly<{ title: string; rows: ContactTotal[]; data?: string }>) {
  const fm = useFormatMessage();
  if (!rows.length) return null;
  return (
    <div data-trace-totals={data ?? "suppliers"}>
      <h4 className="text-sm font-semibold text-fg">{title}</h4>
      <ul className="text-sm text-fg">
        {rows.map((row) => (
          <li key={row.id}>{fm(tm.contactQty, { name: row.name, qty: row.qty })}</li>
        ))}
      </ul>
    </div>
  );
}
