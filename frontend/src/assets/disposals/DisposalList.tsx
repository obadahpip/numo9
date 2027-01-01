"use client";

/**
 * The disposals of an asset (asset page) or of the organisation (the register's Disposed tab) with
 * the "Undo disposal" link while the period is open (I-05-T10, wireframe I-05.1 marker 9): date,
 * type and the document the proceeds came in by, the part disposed, the book gain / (loss), the tax
 * disposition and the status. Undo asks for a reason (10 characters at least) and reverses the
 * journal; when the server says it can't (a lock date, a posted CCA claim, a later disposal) the
 * reason is shown instead of the link.
 */
import {
  Button,
  Dialog,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  formatNumber,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusalMessage } from "../depreciation/api";
import { disposalApi, type Disposal } from "./api";
import { dm } from "./messages";

export function DisposalList({
  org,
  asset,
  refreshKey = 0,
  onChanged,
}: {
  org: string;
  /** Only this asset's disposals (asset page); all of the organisation's otherwise. */
  asset?: string;
  refreshKey?: number;
  onChanged?: () => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [rows, setRows] = useState<Disposal[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [undoing, setUndoing] = useState<Disposal | null>(null);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    void disposalApi.list(org, asset ? { asset } : {}).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && Array.isArray(result.body?.results))
        setRows(result.body.results);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, asset, refreshKey, attempt]);

  const money = useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD", accounting: true }),
    [locale],
  );

  const undo = async () => {
    if (!undoing) return;
    setBusy(true);
    const result = await disposalApi.reverse(org, undoing.id, reason);
    setBusy(false);
    if (result.status === 200) {
      setUndoing(null);
      setReason("");
      setNotice(fm(dm.undone));
      setAttempt((n) => n + 1);
      onChanged?.();
      return;
    }
    setProblem(refusalMessage(result.body));
  };

  if (failed)
    return (
      <ErrorState
        title={fm(dm.loadError)}
        retryLabel={fm(dm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  if (rows === null) return <Skeleton className="h-16 w-full" />;

  return (
    <section
      aria-labelledby="disposal-history"
      className="flex flex-col gap-2"
      data-disposal-list=""
    >
      <h2 id="disposal-history" className="text-lg font-semibold">
        {fm(dm.history)}
      </h2>
      {asset ? null : (
        <Link
          className="text-sm text-fg-link underline"
          href={`/o/${org}/reports/asset-disposals`}
          data-disposal-report=""
        >
          {fm(dm.report)}
        </Link>
      )}
      <p role="status" className="text-sm">
        {notice}
      </p>
      {rows.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(dm.empty)}
        </p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-fg-muted">
                {asset ? null : (
                  <th scope="col" className="text-start font-semibold">
                    {fm(dm.colAsset)}
                  </th>
                )}
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.colDate)}
                </th>
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.colKind)}
                </th>
                <th scope="col" className="text-end font-semibold">
                  {fm(dm.colPart)}
                </th>
                <th scope="col" className="text-end font-semibold">
                  {fm(dm.colGain)}
                </th>
                <th scope="col" className="text-end font-semibold">
                  {fm(dm.colDisposition)}
                </th>
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.colStatus)}
                </th>
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.colActions)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-b border-border" data-disposal-row={row.id}>
                  {asset ? null : (
                    <td>
                      <Link
                        className="text-fg-link underline"
                        href={`/o/${org}/accounting/fixed-assets/${row.asset.id}`}
                      >
                        {row.asset.number} {row.asset.name}
                      </Link>
                    </td>
                  )}
                  <td>{formatDate(row.disposal_date, { locale })}</td>
                  <td>
                    {row.link
                      ? fm(dm.kindWithLink, {
                          kind: fm(dm.kindName, { kind: row.kind }),
                          link: row.link.label,
                        })
                      : fm(dm.kindName, { kind: row.kind })}
                  </td>
                  <td className="text-end tabular-nums">
                    {fm(dm.percent, { value: formatNumber(row.cost_pct, { locale }) })}
                  </td>
                  <td className="text-end tabular-nums">{money(row.accounting.gain_loss)}</td>
                  <td className="text-end tabular-nums">{money(row.tax.disposition)}</td>
                  <td>{row.status_label}</td>
                  <td>
                    {row.can_reverse ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setUndoing(row);
                          setProblem(null);
                        }}
                      >
                        {fm(dm.undo)}
                      </Button>
                    ) : (
                      <span className="text-xs text-fg-muted">{row.reverse_blocked}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Dialog
        open={undoing !== null}
        onOpenChange={(open) => {
          if (!open) setUndoing(null);
        }}
        title={undoing ? fm(dm.undoTitle, { number: undoing.asset.number }) : ""}
        description={fm(dm.undoIntro)}
        closeLabel={fm(dm.close)}
        footer={
          <>
            <Button type="button" variant="secondary" onClick={() => setUndoing(null)}>
              {fm(dm.cancel)}
            </Button>
            <Button
              type="button"
              variant="primary"
              disabled={busy || reason.trim().length < 10}
              onClick={() => void undo()}
            >
              {fm(dm.undoConfirm)}
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(dm.reason)}
          <Input value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {problem ? (
          <p role="alert" className="mt-2 text-sm font-semibold text-fg-danger">
            {problem}
          </p>
        ) : null}
      </Dialog>
    </section>
  );
}
