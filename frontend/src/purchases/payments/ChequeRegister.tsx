"use client";

/**
 * Cheque register (E-06-T14), `/o/:org/purchases/cheques` (`?batch=<id>`: one batch's cheques):
 * every cheque with its number, date, payee, amount and status chip — Issued, Printed, Cleared,
 * Void, Stale-dated (an issued or printed cheque older than 180 days shows Stale-dated before the
 * job marks it). Status chips filter the list.
 *
 * - **Print preview** — the cheque's PDF (cheque + 2 vouchers, Letter) at 100 % in a dialog;
 *   "Print" renders the run of the selected (or previewed) cheques and marks issued ones Printed;
 * - **Void** — a dialog that needs a reason before it can void; the cheque's payments are
 *   reversed (E-06-T08);
 * - **Reprint** — a misfed cheque gets the next number, the old one is voided;
 * - **Mark cleared** — the selected printed cheques, in one go.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
  type BadgeTone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { paymentsApi, type ChequePage, type ChequeRow, type ChequeStatus } from "./api";
import { pbm } from "./messages";

const FILTERS: readonly ("all" | ChequeStatus)[] = [
  "all",
  "issued",
  "printed",
  "cleared",
  "stale",
  "void",
];
const TONES: Record<ChequeStatus, BadgeTone> = {
  issued: "info",
  printed: "neutral",
  cleared: "success",
  void: "danger",
  stale: "warning",
};

function shownStatus(row: ChequeRow): ChequeStatus {
  return row.stale && (row.status === "issued" || row.status === "printed") ? "stale" : row.status;
}

function VoidDialog({
  org,
  cheque,
  onDone,
}: Readonly<{ org: string; cheque: ChequeRow; onDone: (error: string) => void }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    if (!reason.trim()) return setError(fm(pbm.reasonRequired));
    setBusy(true);
    const result = await paymentsApi.voidCheque(org, cheque.id, reason.trim());
    setBusy(false);
    if (result.status !== 200) return setError(result.body.detail || fm(pbm.failed));
    setOpen(false);
    onDone("");
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setError("");
      }}
      title={fm(pbm.voidTitle, { number: cheque.number })}
      description={fm(pbm.voidBody)}
      closeLabel={fm(pbm.close)}
      trigger={
        <Button size="sm" variant="ghost">
          {fm(pbm.voidButton)}
        </Button>
      }
      footer={
        <Button variant="danger" loading={busy} onClick={() => void submit()}>
          {fm(pbm.voidConfirm, { number: cheque.number })}
        </Button>
      }
    >
      <div className="flex flex-col gap-1">
        <label htmlFor={`${ids}-reason`} className="text-sm font-medium text-fg">
          {fm(pbm.reason)}
        </label>
        <Input
          id={`${ids}-reason`}
          value={reason}
          required
          maxLength={500}
          invalid={Boolean(error)}
          aria-describedby={error ? `${ids}-error` : undefined}
          onChange={(e) => setReason(e.target.value)}
        />
        {error ? (
          <p id={`${ids}-error`} role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}

/** The cheque's PDF at 100 %: fetched and shown from a blob: URL — the only frame source the
 * CSP allows (frame-src blob:, like the bill editor's document pane). */
function ChequePreview({ org, cheque }: Readonly<{ org: string; cheque: ChequeRow }>) {
  const fm = useFormatMessage();
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let made = "";
    let cancelled = false;
    setUrl(null);
    setFailed(false);
    void fetch(paymentsApi.chequePdfUrl(org, cheque.id), { credentials: "same-origin" })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        const blob = await response.blob();
        if (cancelled) return;
        made = URL.createObjectURL(blob);
        setUrl(made);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [org, cheque.id]);
  if (failed) return <p role="alert">{fm(pbm.previewFailed)}</p>;
  if (url === null) return <Skeleton className="h-[70vh]" />;
  return (
    <iframe
      title={fm(pbm.previewTitle, { number: cheque.number })}
      src={`${url}#zoom=100`}
      className="h-[70vh] w-full border border-border"
      data-cheque-preview=""
    />
  );
}

export function ChequeRegister({ org, batch }: Readonly<{ org: string; batch?: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [filter, setFilter] = useState<"all" | ChequeStatus>("all");
  const [page, setPage] = useState<ChequePage | null>(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [preview, setPreview] = useState<ChequeRow | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    setFailed(false);
    const query: Record<string, string> = {};
    if (filter !== "all") query.status = filter;
    if (batch) query.batch = batch;
    return paymentsApi
      .cheques(org, query)
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, batch, filter]);
  useEffect(() => {
    void load();
  }, [load]);

  const flag = (id: string, on: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  const after = (message: string) => {
    setNotice(message);
    setSelected(new Set());
    void load();
  };
  const markCleared = async () => {
    setBusy("cleared");
    setError("");
    const result = await paymentsApi.markCleared(org, [...selected]);
    setBusy("");
    if (result.status !== 200) return setError(result.body.detail || fm(pbm.failed));
    after(fm(pbm.clearedDone, { count: result.body.results.length }));
  };
  const print = async (rows: string[]) => {
    setBusy("print");
    setError("");
    const made = await paymentsApi.print(org, rows);
    setBusy("");
    if (typeof made === "string") return setError(made || fm(pbm.failed));
    window.open(URL.createObjectURL(made), "_blank", "noopener");
    after(fm(pbm.printedDone, { count: rows.length }));
  };
  const reprint = async (row: ChequeRow) => {
    setError("");
    const result = await paymentsApi.reprint(org, row.id, "");
    if (result.status !== 200) return setError(result.body.detail || fm(pbm.failed));
    after(fm(pbm.reprinted, { old: row.number, number: result.body.number }));
  };

  return (
    <div className="flex flex-col gap-5" data-cheque-register="">
      <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
        {fm(pbm.registerTitle)}
      </h1>
      <div role="group" aria-label={fm(pbm.statusFilter)} className="flex flex-wrap gap-2">
        {FILTERS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={filter === key}
            onClick={() => setFilter(key)}
            className={
              filter === key
                ? "rounded-full border border-fg bg-surface-inverse px-3 py-1 text-sm text-fg-inverse"
                : "rounded-full border border-border px-3 py-1 text-sm text-fg"
            }
          >
            {key === "all"
              ? fm(pbm.allCheques)
              : fm(pbm.statusChip, { status: key, count: page?.counts[key] ?? 0 })}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          disabled={selected.size === 0}
          loading={busy === "print"}
          onClick={() => void print([...selected])}
        >
          {fm(pbm.printSelected, { count: selected.size })}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          disabled={selected.size === 0}
          loading={busy === "cleared"}
          onClick={() => void markCleared()}
        >
          {fm(pbm.markCleared, { count: selected.size })}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg-success">
        {notice}
      </p>
      {failed ? (
        <ErrorState
          title={fm(pbm.registerFailed)}
          retryLabel={fm(pbm.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(pbm.noCheques)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="w-10 py-1">
                  <span className="sr-only">{fm(pbm.select)}</span>
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.chequeColumn)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.dateColumn)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.payee)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pbm.amount)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.statusColumn)}
                </th>
                <th scope="col" className="py-1 text-end">
                  <span className="sr-only">{fm(pbm.actions)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((row) => {
                const status = shownStatus(row);
                const open = row.status !== "void" && row.status !== "cleared";
                return (
                  <tr key={row.id} className="border-t border-border" data-cheque={row.number}>
                    <td className="py-2">
                      <Checkbox
                        aria-label={fm(pbm.selectCheque, { number: row.number })}
                        checked={selected.has(row.id)}
                        disabled={!open}
                        onCheckedChange={(v) => flag(row.id, v === true)}
                      />
                    </td>
                    <td className="py-2 font-mono">{row.number}</td>
                    <td className="py-2 tabular-nums">{formatDate(row.date, { locale })}</td>
                    <td className="py-2">{row.payee.name}</td>
                    <td className="py-2 text-end tabular-nums">
                      {formatMoney(row.amount, { locale })}
                    </td>
                    <td className="py-2">
                      <Badge tone={TONES[status]} data-cheque-status="">
                        {fm(pbm.chequeStatus, { status })}
                      </Badge>
                      {row.void_reason ? (
                        <p className="text-xs text-fg-muted">{row.void_reason}</p>
                      ) : null}
                    </td>
                    <td className="py-2">
                      <div className="flex justify-end gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setPreview(row)}>
                          {fm(pbm.preview)}
                        </Button>
                        {open && row.status !== "stale" ? (
                          <Button size="sm" variant="ghost" onClick={() => void reprint(row)}>
                            {fm(pbm.reprint)}
                          </Button>
                        ) : null}
                        {open ? (
                          <VoidDialog
                            org={org}
                            cheque={row}
                            onDone={() => after(fm(pbm.voided, { number: row.number }))}
                          />
                        ) : null}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Dialog
        open={preview !== null}
        onOpenChange={(next) => !next && setPreview(null)}
        size="lg"
        title={fm(pbm.previewTitle, { number: preview?.number ?? "" })}
        description={fm(pbm.previewBody)}
        closeLabel={fm(pbm.close)}
        footer={
          preview && (preview.status === "issued" || preview.status === "printed") ? (
            <Button loading={busy === "print"} onClick={() => void print([preview.id])}>
              {fm(pbm.print)}
            </Button>
          ) : null
        }
      >
        {preview ? <ChequePreview org={org} cheque={preview} /> : null}
      </Dialog>
    </div>
  );
}
