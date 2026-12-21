"use client";

/**
 * Capture inbox (E-05-T17), `/o/:org/purchases/capture`: the receipts and bills read from the
 * documents inbox, oldest first, each with its supplier, date, total, lowest confidence (dot +
 * word) and status, by tab (To review · Read failed · Reading · Done · Dismissed).
 *
 * **Batch mode**, all from the keyboard: J / K move the current row, Enter opens it in the split
 * view, X selects it, Shift+A selects every item whose fields are all High, Shift+Enter confirms
 * the selection as draft bills (items with a duplicate or a field below High are skipped and stay
 * to review). Empty state: the organisation's forwarding address with a Copy button.
 */
import { Button, EmptyState, ErrorState, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { filesApi } from "@/files/api";
import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { TABS, captureApi, type CaptureItemRow, type CaptureList, type CaptureTab } from "./api";
import { captureUrl, isTyping } from "./CaptureReview";
import { ConfidenceDot } from "./ConfidenceDot";
import { allHigh } from "./fields";
import { cm } from "./messages";

const TAB_LABELS: Record<CaptureTab, MessageDescriptor> = {
  review: cm.tabReview,
  failed: cm.tabFailed,
  reading: cm.tabReading,
  confirmed: cm.tabConfirmed,
  dismissed: cm.tabDismissed,
};

function AddressCopy({ org }: { org: string }) {
  const fm = useFormatMessage();
  const [address, setAddress] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    let live = true;
    void filesApi.inboundAddress(org).then((result) => {
      if (live && result.status === 200 && result.body.address) setAddress(result.body.address);
    });
    return () => {
      live = false;
    };
  }, [org]);
  if (!address) return null;
  return (
    <div className="flex flex-wrap items-center justify-center gap-2">
      <span className="text-sm font-semibold">{fm(cm.addressLabel)}</span>
      <code data-testid="capture-address" className="rounded bg-surface-muted px-2 py-1 text-sm">
        {address}
      </code>
      <Button
        size="sm"
        onClick={() => {
          void navigator.clipboard?.writeText(address).then(() => setCopied(true));
        }}
      >
        {fm(cm.copy)}
      </Button>
      <span role="status" className="text-xs text-fg-success">
        {copied ? fm(cm.copied) : ""}
      </span>
    </div>
  );
}

export function CaptureInbox({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const [tab, setTab] = useState<CaptureTab>("review");
  const [data, setData] = useState<CaptureList | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [current, setCurrent] = useState(0);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [result, setResult] = useState<{ done: number; skipped: number } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    void captureApi.list(org, tab).then((answer) => {
      if (cancelled) return;
      if (answer.status === 200 && Array.isArray(answer.body?.results)) {
        setData(answer.body);
        setState("ready");
        setCurrent(0);
        setSelected(new Set());
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, tab, attempt]);

  const rows = useMemo<CaptureItemRow[]>(() => data?.results ?? [], [data]);
  const selectedHigh = rows.filter((row) => selected.has(row.id) && allHigh(row));

  const toggle = useCallback((id: string) => {
    setSelected((all) => {
      const next = new Set(all);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const confirmSelected = useCallback(async () => {
    const ids = rows.filter((row) => selected.has(row.id) && allHigh(row)).map((row) => row.id);
    if (!ids.length || busy) return;
    setBusy(true);
    const answer = await captureApi.bulkConfirm(org, ids);
    setBusy(false);
    if (answer.status === 200 && Array.isArray(answer.body.confirmed)) {
      setResult({ done: answer.body.confirmed.length, skipped: answer.body.skipped.length });
      setAttempt((n) => n + 1);
    } else setState("error");
  }, [rows, selected, busy, org]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey || isTyping(event.target)) return;
      if (!rows.length) return;
      const key = event.key;
      if (key === "j" || key === "J") {
        event.preventDefault();
        setCurrent((at) => Math.min(rows.length - 1, at + 1));
      } else if (key === "k" || key === "K") {
        event.preventDefault();
        setCurrent((at) => Math.max(0, at - 1));
      } else if ((key === "x" || key === "X") && !event.shiftKey) {
        event.preventDefault();
        const row = rows[current];
        if (row) toggle(row.id);
      } else if ((key === "A" || key === "a") && event.shiftKey) {
        event.preventDefault();
        setSelected(new Set(rows.filter(allHigh).map((row) => row.id)));
      } else if (key === "Enter" && event.shiftKey) {
        event.preventDefault();
        void confirmSelected();
      } else if (key === "Enter" && !(event.target instanceof HTMLButtonElement)) {
        const row = rows[current];
        if (row && !(event.target instanceof HTMLAnchorElement)) {
          event.preventDefault();
          router.push(captureUrl(org, row.id));
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rows, current, toggle, confirmSelected, router, org]);

  const counts = data?.counts;
  const nothingAtAll =
    tab === "review" && counts && counts.review + counts.failed + counts.reading === 0;

  return (
    <section className="flex flex-col gap-4" aria-labelledby="capture-title">
      <div className="flex flex-wrap items-center gap-3">
        <h1 id="capture-title" className="me-2 text-2xl font-semibold tracking-tight text-fg">
          {fm(cm.title)}
        </h1>
        <nav className="flex flex-wrap gap-2" aria-label={fm(cm.title)}>
          {TABS.map((key) => (
            <Button
              key={key}
              size="sm"
              variant={key === tab ? "primary" : "secondary"}
              aria-current={key === tab ? "page" : undefined}
              onClick={() => setTab(key)}
            >
              {fm(cm.tabCount, { label: fm(TAB_LABELS[key]), count: counts?.[key] ?? 0 })}
            </Button>
          ))}
        </nav>
        {tab === "review" && rows.length ? (
          <Button
            className="ms-auto"
            onClick={() => void confirmSelected()}
            disabled={!selectedHigh.length}
            loading={busy}
            aria-keyshortcuts="Shift+Enter"
          >
            {fm(cm.bulkConfirm, { count: selectedHigh.length })}
          </Button>
        ) : null}
      </div>

      <p role="status" className="text-sm font-semibold text-fg-success" data-testid="bulk-result">
        {result
          ? `${fm(cm.bulkDone, { count: result.done })} ${
              result.skipped ? fm(cm.bulkSkipped, { count: result.skipped }) : ""
            }`.trim()
          : ""}
      </p>

      {state === "error" ? (
        <ErrorState
          title={fm(cm.loadFailed)}
          retryLabel={fm(cm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
        />
      ) : state === "loading" && !data ? null : nothingAtAll ? (
        <div className="flex flex-col items-center gap-3">
          <EmptyState
            title={fm(cm.emptyTitle)}
            body={fm(cm.emptyBody)}
            actions={[
              <Link key="docs" href={`/o/${org}/documents`} className="text-sm underline">
                {fm(cm.openDocuments)}
              </Link>,
            ]}
          />
          <AddressCopy org={org} />
          <p className="text-center text-xs text-fg-muted">{fm(cm.emptyResidency)}</p>
        </div>
      ) : rows.length === 0 ? (
        <EmptyState title={fm(cm.emptyTitle)} compact />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-testid="capture-list">
            <thead>
              <tr className="border-b border-border-strong text-xs text-fg-muted">
                <th scope="col" className="w-8 py-2">
                  <span className="sr-only">{fm(cm.colSelect, { name: "" })}</span>
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(cm.colFile)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(cm.colSupplier)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(cm.colDate)}
                </th>
                <th scope="col" className="py-2 text-end">
                  {fm(cm.colTotal)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(cm.colConfidence)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(cm.colStatus)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => {
                const notHigh = row.counts.low + row.counts.medium;
                return (
                  <tr
                    key={row.id}
                    data-item={row.id}
                    data-current={index === current ? "" : undefined}
                    aria-current={index === current ? "true" : undefined}
                    className={
                      index === current
                        ? "border-b border-border bg-surface-accent-subtle outline outline-2 outline-border-accent"
                        : "border-b border-border"
                    }
                  >
                    <td className="py-2">
                      <input
                        type="checkbox"
                        aria-label={fm(cm.colSelect, { name: row.document.name })}
                        checked={selected.has(row.id)}
                        onChange={() => toggle(row.id)}
                        tabIndex={-1}
                      />
                    </td>
                    <td className="py-2">
                      <Link href={captureUrl(org, row.id)} className="underline" tabIndex={-1}>
                        {row.document.name}
                      </Link>
                    </td>
                    <td className="py-2">{row.supplier?.name ?? row.summary.supplier_name}</td>
                    <td className="py-2">{row.summary.date}</td>
                    <td className="py-2 text-end tabular-nums">
                      {row.summary.total
                        ? formatMoney(row.summary.total, {
                            locale,
                            currency: row.summary.currency || "CAD",
                          })
                        : ""}
                    </td>
                    <td className="py-2">
                      <ConfidenceDot
                        band={row.band}
                        score={row.min_confidence}
                        missing={row.status === "failed"}
                      />
                    </td>
                    <td className="py-2 font-semibold" data-status={row.status}>
                      {row.status === "failed"
                        ? row.status_label
                        : row.review_status !== "pending" || row.status !== "done"
                          ? row.status_label
                          : notHigh
                            ? fm(cm.statusCheck, { count: notHigh })
                            : fm(cm.statusReady)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="rounded-lg bg-surface-inverse p-3 text-sm text-fg-inverse">
        <span className="me-2 font-semibold">{fm(cm.keyboardTitle)}</span>
        {fm(cm.keyboardBatch)}
      </div>
    </section>
  );
}
