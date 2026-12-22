"use client";

/**
 * Find & match (F-05-T13, wireframe 62): search open invoices, bills and the account's
 * unreconciled transactions (`GET find`), tick one or many — one deposit paying three invoices is
 * many-to-one — and match. The totals show the selection against the statement line and the
 * difference; **Match is enabled only at a 0.00 difference** (a mismatch shows the difference,
 * never a partial match). Space ticks the focused row, ↑ / ↓ move between rows, Esc closes.
 *
 * Signs follow the server (`find.planned_total`): an invoice is paid by money in (+), a bill by
 * money out (−), a transaction counts its signed amount. Bills can't be paid from reconciliation
 * until the bill payment service exists: the server refuses (422
 * `banking.reconcile.bill_payment_unavailable`) and the window says so.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  Input,
  Spinner,
  cn,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState, type KeyboardEvent } from "react";

import { useDebounced } from "@/directory/useDebounced";
import { useFormatMessage } from "@/i18n";

import {
  fromCents,
  reconcileApi,
  toCents,
  type FindKind,
  type FindResults,
  type ReconcileLine,
  type Targets,
} from "./api";
import { fd, rc } from "./messages";

const TIME_ZONE = "America/Toronto";

/** A row of the candidates table: what the server is sent for it and its signed amount. */
export interface Candidate {
  key: string;
  kind: FindKind;
  id: string;
  date: string;
  document: string;
  contact: string;
  /** Signed against the statement line, in cents: invoices +, bills −, transactions signed. */
  cents: number;
  /** Bills only: false while bill payments can't be made from reconciliation. */
  payable: boolean;
}

export function candidatesOf(
  found: FindResults,
  label: (c: Omit<Candidate, "document"> & { number: string; description?: string }) => string,
): Candidate[] {
  const rows: Candidate[] = [];
  for (const invoice of found.invoices ?? []) {
    const base = {
      key: `invoice:${invoice.id}`,
      kind: "invoice" as const,
      id: invoice.id,
      date: invoice.date,
      contact: invoice.contact.name,
      cents: toCents(invoice.open_balance) ?? 0,
      payable: true,
    };
    rows.push({ ...base, document: label({ ...base, number: invoice.number }) });
  }
  for (const bill of found.bills ?? []) {
    const base = {
      key: `bill:${bill.id}`,
      kind: "bill" as const,
      id: bill.id,
      date: bill.date,
      contact: bill.contact.name,
      cents: -(toCents(bill.amount_due) ?? 0),
      payable: bill.payable,
    };
    rows.push({ ...base, document: label({ ...base, number: bill.number }) });
  }
  for (const ledger of found.ledger_lines ?? []) {
    const base = {
      key: `ledger:${ledger.ref}`,
      kind: "ledger" as const,
      id: ledger.ref,
      date: ledger.date,
      contact: ledger.contact,
      cents: toCents(ledger.amount) ?? 0,
      payable: true,
    };
    rows.push({
      ...base,
      document: label({
        ...base,
        number: String(ledger.journal.number),
        description: ledger.description,
      }),
    });
  }
  return rows;
}

/** The match request for the ticked rows (amounts as the API's positive decimals). */
export function targetsOf(rows: readonly Candidate[]): Targets {
  const targets: Required<Targets> = { ledger_lines: [], invoices: [], bills: [] };
  for (const row of rows) {
    if (row.kind === "ledger") targets.ledger_lines.push(row.id);
    else if (row.kind === "invoice")
      targets.invoices.push({ invoice: row.id, amount: fromCents(Math.abs(row.cents)) });
    else targets.bills.push({ bill: row.id, amount: fromCents(Math.abs(row.cents)) });
  }
  return targets;
}

function shift(date: string, days: number): string {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

/** Search + candidates table, shared by Find & match and Split. */
export function CandidatePicker({
  org,
  account,
  line,
  currency,
  window: days,
  selected,
  onChange,
}: {
  org: string;
  account: string;
  line: ReconcileLine;
  currency: string;
  window: number;
  selected: ReadonlyMap<string, Candidate>;
  onChange: (next: Map<string, Candidate>) => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [q, setQ] = useState("");
  const [kinds, setKinds] = useState<Record<FindKind, boolean>>({
    invoice: true,
    bill: true,
    ledger: true,
  });
  const [windowed, setWindowed] = useState(true);
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const search = useDebounced(q.trim(), 250);
  const wanted = (Object.keys(kinds) as FindKind[]).filter((k) => kinds[k]);
  const wantedKey = wanted.join(",");

  useEffect(() => {
    let cancelled = false;
    setRows(null);
    const amount = toCents(search) !== null ? search.replace(/[\s,$]/g, "") : undefined;
    void reconcileApi
      .find(org, account, {
        q: amount ? undefined : search,
        amount,
        from: windowed ? shift(line.date, -days) : undefined,
        to: windowed ? shift(line.date, days) : undefined,
        kinds: wantedKey ? (wantedKey.split(",") as FindKind[]) : [],
      })
      .then((result) => {
        if (cancelled) return;
        setRows(
          result.status === 200
            ? candidatesOf(result.body, (c) =>
                c.kind === "invoice"
                  ? fm(fd.kindInvoice, { number: c.number })
                  : c.kind === "bill"
                    ? fm(fd.kindBill, { number: c.number })
                    : fm(fd.kindLedger, { journal: c.number, description: c.description ?? "" }),
              )
            : [],
        );
      });
    return () => {
      cancelled = true;
    };
  }, [org, account, search, windowed, days, line.date, wantedKey, fm]);

  // Ticked rows stay listed (and counted) even when a new search no longer returns them.
  const shown = useMemo(() => {
    const list = [...(rows ?? [])];
    for (const row of selected.values())
      if (!list.some((r) => r.key === row.key)) list.unshift(row);
    return list;
  }, [rows, selected]);

  const toggle = (row: Candidate, on: boolean) => {
    const next = new Map(selected);
    if (on) next.set(row.key, row);
    else next.delete(row.key);
    onChange(next);
  };

  const moveFocus = (event: KeyboardEvent<HTMLTableSectionElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const boxes = Array.from(
      event.currentTarget.querySelectorAll<HTMLButtonElement>("[role='checkbox']"),
    );
    const at = boxes.indexOf(document.activeElement as HTMLButtonElement);
    const next = boxes[at + (event.key === "ArrowDown" ? 1 : -1)];
    if (next) {
      event.preventDefault();
      next.focus();
    }
  };

  const money = (cents: number) => formatMoney(fromCents(cents), { locale, currency });

  return (
    <div className="flex flex-col gap-3">
      <Input
        aria-label={fm(fd.search)}
        placeholder={fm(fd.search)}
        value={q}
        onChange={(event) => setQ(event.target.value)}
      />
      <fieldset className="flex flex-wrap gap-4" aria-label={fm(fd.kinds)}>
        {(
          [
            ["invoice", fd.invoices],
            ["bill", fd.bills],
            ["ledger", fd.transactions],
          ] as const
        ).map(([kind, label]) => (
          <Checkbox
            key={kind}
            id={`${ids}-${kind}`}
            label={fm(label)}
            checked={kinds[kind]}
            onCheckedChange={(on) => setKinds((all) => ({ ...all, [kind]: on === true }))}
          />
        ))}
        <Checkbox
          id={`${ids}-window`}
          label={fm(fd.window, { days })}
          checked={windowed}
          onCheckedChange={(on) => setWindowed(on === true)}
        />
      </fieldset>
      <div className="max-h-80 overflow-y-auto rounded-md border border-border">
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-label={fm(fd.candidates)}>
            <thead className="bg-surface-muted text-start text-xs text-fg-muted">
              <tr>
                <th className="w-10 px-3 py-2" />
                <th className="px-3 py-2 text-start">{fm(fd.colDate)}</th>
                <th className="px-3 py-2 text-start">{fm(fd.colDocument)}</th>
                <th className="px-3 py-2 text-start">{fm(fd.colContact)}</th>
                <th className="px-3 py-2 text-end">{fm(fd.colAmount)}</th>
              </tr>
            </thead>
            <tbody onKeyDown={moveFocus}>
              {shown.map((row) => {
                const ticked = selected.has(row.key);
                return (
                  <tr
                    key={row.key}
                    className={cn("border-t border-border", ticked && "bg-surface-muted")}
                    data-candidate={row.key}
                  >
                    <td className="px-3 py-2">
                      <Checkbox
                        aria-label={fm(fd.tick, { document: row.document })}
                        checked={ticked}
                        onCheckedChange={(on) => toggle(row, on === true)}
                      />
                    </td>
                    <td className="px-3 py-2">
                      {formatDate(row.date, { locale, timeZone: TIME_ZONE })}
                    </td>
                    <td className="px-3 py-2">
                      <span className="flex flex-col">
                        <span>{row.document}</span>
                        {row.kind === "bill" && !row.payable ? (
                          <span className="text-xs text-fg-muted">{fm(fd.billUnavailable)}</span>
                        ) : null}
                      </span>
                    </td>
                    <td className="px-3 py-2">{row.contact}</td>
                    <td className="px-3 py-2 text-end tabular-nums">{money(row.cents)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {rows === null ? (
          <p className="flex items-center gap-2 p-3 text-sm text-fg-muted" role="status">
            <Spinner /> {fm(fd.loading)}
          </p>
        ) : shown.length === 0 ? (
          <p className="p-3 text-sm text-fg-muted">{fm(fd.none)}</p>
        ) : null}
      </div>
    </div>
  );
}

export function Totals({
  rows,
}: {
  rows: { label: string; value: string; strong?: boolean; zero?: boolean }[];
}) {
  const fm = useFormatMessage();
  return (
    <dl className="flex flex-wrap justify-end gap-x-6 gap-y-1 text-sm" aria-label={fm(fd.totals)}>
      {rows.map((row) => (
        <div key={row.label} className="flex gap-2">
          <dt className="text-fg-muted">{row.label}</dt>
          <dd
            className={cn(
              "tabular-nums",
              row.strong && "font-semibold",
              row.zero === false && "text-fg-danger",
            )}
          >
            {row.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export interface FindMatchDialogProps {
  org: string;
  account: string;
  line: ReconcileLine;
  currency: string;
  window: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Sends the match; resolves true when it was made (the window then closes). */
  onMatch: (targets: Targets, title: string) => Promise<boolean>;
  busy: boolean;
  refusal: string | null;
}

export function FindMatchDialog({
  org,
  account,
  line,
  currency,
  window: days,
  open,
  onOpenChange,
  onMatch,
  busy,
  refusal,
}: FindMatchDialogProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [selected, setSelected] = useState<Map<string, Candidate>>(new Map());
  useEffect(() => {
    if (open) setSelected(new Map());
  }, [open, line.id]);

  const money = (cents: number) => formatMoney(fromCents(cents), { locale, currency });
  const lineCents = toCents(line.amount) ?? 0;
  const picked = [...selected.values()];
  const total = picked.reduce((sum, row) => sum + row.cents, 0);
  const difference = lineCents - total;
  const canMatch = picked.length > 0 && difference === 0;

  const submit = async () => {
    if (!canMatch) return;
    const title =
      picked.length === 1
        ? fm(rc.matched, { target: picked[0]!.document })
        : fm(fd.matchedMany, { count: picked.length });
    if (await onMatch(targetsOf(picked), title)) onOpenChange(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      size="lg"
      title={fm(fd.title, {
        description: line.description,
        amount: formatMoney(line.amount, { locale, currency }),
      })}
      closeLabel={fm(fd.close)}
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {fm(fd.cancel)}
          </Button>
          <Button onClick={() => void submit()} disabled={!canMatch} loading={busy}>
            {fm(fd.match)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4" data-find-match="">
        <CandidatePicker
          org={org}
          account={account}
          line={line}
          currency={currency}
          window={days}
          selected={selected}
          onChange={setSelected}
        />
        <Totals
          rows={[
            { label: fm(fd.selected), value: money(total) },
            { label: fm(fd.line), value: money(lineCents) },
            {
              label: fm(fd.difference),
              value: money(difference),
              strong: true,
              zero: difference === 0,
            },
          ]}
        />
        <p className="flex items-center justify-end gap-2 text-xs text-fg-muted">
          {difference === 0 && picked.length > 0 ? (
            <Badge tone="success">{fm(rc.chipExact)}</Badge>
          ) : null}
          {fm(fd.centRule)}
        </p>
        {refusal ? (
          <p role="alert" className="text-sm text-fg-danger">
            {refusal}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
