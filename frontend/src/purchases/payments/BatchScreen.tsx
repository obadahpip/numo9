"use client";

/**
 * A payment batch (E-06-T13), `/o/:org/purchases/payment-batches/:id`: its bills and payments, and
 * the next step for its method and status —
 *
 * - **EFT**: Draft → "Generate EFT file" (posts the payments, writes the CPA 005 file) → the
 *   file to download, with its name and SHA-256 checksum → "Mark as sent" once uploaded to the
 *   bank → "Confirm" when the bank has processed it;
 * - **Cheques**: Draft → "Issue cheques" (one per supplier) → the cheques, to preview and print
 *   from the cheque register;
 * - **Bank payment**: Draft → "Post payments".
 *
 * "Cancel batch" (with a reason) voids its payments and cheques until the batch is confirmed.
 */
import {
  Badge,
  Button,
  Dialog,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { BATCH_TONES } from "./BatchList";
import { batchUrl, chequesUrl, paymentsApi, type Batch } from "./api";
import { pbm } from "./messages";

type Step = "generate" | "markSent" | "confirm" | "issueCheques" | "post";

function steps(batch: Batch): Step[] {
  if (batch.status === "draft")
    return [
      batch.method === "eft" ? "generate" : batch.method === "cheque" ? "issueCheques" : "post",
    ];
  if (batch.method === "eft" && batch.status === "generated") return ["markSent"];
  if (batch.method === "eft" && batch.status === "sent") return ["confirm"];
  return [];
}

export function BatchScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [batch, setBatch] = useState<Batch | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState("");

  const load = useCallback(() => {
    setFailed(false);
    void paymentsApi
      .get(org, id)
      .then((r) => (r.status === 200 ? setBatch(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, id]);
  useEffect(load, [load]);

  const run = async (step: Step | "cancel") => {
    setBusy(step);
    setError("");
    setNotice("");
    const result =
      step === "generate"
        ? await paymentsApi.generate(org, id)
        : step === "markSent"
          ? await paymentsApi.markSent(org, id)
          : step === "confirm"
            ? await paymentsApi.confirm(org, id)
            : step === "issueCheques"
              ? await paymentsApi.issueCheques(org, id)
              : step === "post"
                ? await paymentsApi.post(org, id)
                : await paymentsApi.cancel(org, id, reason);
    setBusy("");
    if (result.status !== 200) {
      setError(result.body.detail || fm(pbm.failed));
      return false;
    }
    setBatch(result.body);
    setNotice(fm(pbm.done, { step }));
    return true;
  };

  if (failed)
    return <ErrorState title={fm(pbm.batchFailed)} retryLabel={fm(pbm.retry)} onRetry={load} />;
  if (batch === null) return <Skeleton className="h-64" />;
  const live = batch.payments.filter((p) => p.status !== "void");
  const cancellable = batch.status !== "confirmed" && batch.status !== "cancelled";
  return (
    <div className="flex flex-col gap-5" data-batch-screen="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="page-title">
            {fm(pbm.batchTitle, {
              method: batch.method,
              date: formatDate(batch.payment_date, { locale }),
            })}
          </h1>
          <Badge tone={BATCH_TONES[batch.status]} data-batch-status="">
            {fm(pbm.status, { status: batch.status })}
          </Badge>
        </div>
        <Link href={batchUrl(org)} className="text-sm text-fg-link underline">
          {fm(pbm.listTitle)}
        </Link>
      </div>
      <dl className="grid gap-3 text-sm md:grid-cols-4">
        <div>
          <dt className="text-fg-muted">{fm(pbm.bankAccount)}</dt>
          <dd>{batch.bank_account.name}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">{fm(pbm.reference)}</dt>
          <dd>{batch.reference}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">{fm(pbm.totalsDiscountLabel)}</dt>
          <dd className="tabular-nums">{formatMoney(batch.discount_total, { locale })}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">{fm(pbm.total)}</dt>
          <dd className="font-semibold tabular-nums" data-batch-total="">
            {formatMoney(batch.total, { locale })}
          </dd>
        </div>
      </dl>
      {batch.method === "eft" && batch.file_name ? (
        <section
          aria-labelledby={`${ids}-file`}
          className="flex flex-col gap-2 rounded-md border border-border p-4"
          data-eft-file=""
        >
          <h2 id={`${ids}-file`} className="font-semibold text-fg">
            {fm(pbm.fileTitle)}
          </h2>
          <p className="text-sm">
            {fm(pbm.fileNumber, {
              number: String(batch.file_creation_number ?? 0).padStart(4, "0"),
            })}
          </p>
          <p className="break-all font-mono text-xs" data-checksum="">
            {fm(pbm.checksum, { sha256: batch.file_sha256 })}
          </p>
          <a
            href={paymentsApi.fileUrl(org, id)}
            download={batch.file_name}
            className="n9-press self-start rounded-[0.8125rem] border border-border px-3 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(pbm.download, { name: batch.file_name })}
          </a>
          {batch.status === "generated" ? (
            <p className="text-sm text-fg-muted">{fm(pbm.uploadHint)}</p>
          ) : null}
        </section>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        {steps(batch).map((step) => (
          <Button key={step} onClick={() => void run(step)} loading={busy === step}>
            {fm(pbm.step, { step })}
          </Button>
        ))}
        {batch.method === "cheque" && batch.cheques.length > 0 ? (
          <Link
            href={`${chequesUrl(org)}?batch=${batch.id}`}
            className="n9-press inline-flex min-h-touch-target items-center justify-center gap-2 rounded-[0.8125rem] border border-border px-4 text-sm font-semibold whitespace-nowrap lg:pointer-fine:min-h-control-md text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(pbm.printCheques)}
          </Link>
        ) : null}
        {cancellable ? (
          <Dialog
            open={cancelOpen}
            onOpenChange={setCancelOpen}
            title={fm(pbm.cancelTitle)}
            description={fm(pbm.cancelBody)}
            closeLabel={fm(pbm.close)}
            trigger={<Button variant="secondary">{fm(pbm.cancelBatch)}</Button>}
            footer={
              <Button
                variant="danger"
                disabled={!reason.trim()}
                loading={busy === "cancel"}
                onClick={() => void run("cancel").then((ok) => ok && setCancelOpen(false))}
              >
                {fm(pbm.cancelBatch)}
              </Button>
            }
          >
            <label htmlFor={`${ids}-reason`} className="text-sm font-medium text-fg">
              {fm(pbm.reason)}
            </label>
            <Input
              id={`${ids}-reason`}
              value={reason}
              required
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
            />
          </Dialog>
        ) : null}
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg-success">
        {notice}
      </p>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm" data-payments="">
          <caption className="text-start font-semibold text-fg">
            {fm(pbm.paymentsCaption, { count: live.length })}
          </caption>
          <thead>
            <tr className="text-xs text-fg-muted">
              <th scope="col" className="py-1 text-start">
                {fm(pbm.bill)}
              </th>
              <th scope="col" className="py-1 text-start">
                {fm(pbm.supplier)}
              </th>
              <th scope="col" className="py-1 text-start">
                {fm(pbm.paymentStatus)}
              </th>
              <th scope="col" className="py-1 text-end">
                {fm(pbm.discountColumn)}
              </th>
              <th scope="col" className="py-1 text-end">
                {fm(pbm.payAmount)}
              </th>
            </tr>
          </thead>
          <tbody>
            {batch.payments.map((p) => (
              <tr key={p.id} className="border-t border-border" data-payment={p.id}>
                <td className="py-2">
                  <Link href={p.bill.url} className="text-fg-link underline">
                    {p.bill.number || p.bill.supplier_invoice_no}
                  </Link>
                  {p.cheque ? (
                    <span className="ms-2 text-xs text-fg-muted">
                      {fm(pbm.chequeNumber, { number: p.cheque })}
                    </span>
                  ) : null}
                </td>
                <td className="py-2">{p.supplier.name}</td>
                <td className="py-2">{fm(pbm.paymentState, { status: p.status })}</td>
                <td className="py-2 text-end tabular-nums">
                  {formatMoney(p.discount, { locale })}
                </td>
                <td className="py-2 text-end tabular-nums">{formatMoney(p.amount, { locale })}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
