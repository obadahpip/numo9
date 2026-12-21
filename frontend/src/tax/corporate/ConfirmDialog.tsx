"use client";

/**
 * Confirm with the provision preview (G-08-T16) — wireframe G-08.4 (g08-283): the version, its
 * total and the previously confirmed total; **exactly the journal the server will post** (the
 * server's preview: Dr income tax expense with category 101 / Cr income tax payable, accounting
 * book, dated the year end — only the difference on a reconfirm, nothing when it is zero); "Tax
 * book unchanged"; the accountant's attestation (the box must be ticked, software not advice);
 * the server's refusals (stale, locked, no accounts) shown in the dialog.
 */
import { Button, Checkbox, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { corporateApi, journalUrl, refusalMessage, type Computation, type Preview } from "./api";
import { corporateMessages as m } from "./messages";
import { useDay, useMoney } from "./Waterfall";

export function JournalPreview({ preview }: { preview: Preview }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  if (preview.posts_nothing) {
    return <p data-testid="corporate-posts-nothing">{fm(m.postsNothing)}</p>;
  }
  const total = preview.amount.startsWith("-") ? preview.amount.slice(1) : preview.amount;
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm" data-testid="corporate-journal-preview">
        <caption className="text-start font-semibold">
          {fm(m.journalHeading, { date: day(preview.date) })}
        </caption>
        <thead>
          <tr className="text-fg-muted">
            <th scope="col" className="text-start">
              {fm(m.colAccount)}
            </th>
            <th scope="col" className="text-start">
              {fm(m.colCategory)}
            </th>
            <th scope="col" className="text-end">
              {fm(m.colDebit)}
            </th>
            <th scope="col" className="text-end">
              {fm(m.colCredit)}
            </th>
          </tr>
        </thead>
        <tbody>
          {preview.lines.map((line, index) => (
            <tr key={index} className="border-t border-border" data-account={line.account?.code}>
              <td>
                {line.account
                  ? fm(m.accountLine, { code: line.account.code, name: line.account.name })
                  : fm(m.none)}
              </td>
              <td>{line.category ? fm(m.categoryProvision) : fm(m.none)}</td>
              <td className="text-end tabular-nums">
                {line.debit === "0.00" ? "" : money(line.debit)}
              </td>
              <td className="text-end tabular-nums">
                {line.credit === "0.00" ? "" : money(line.credit)}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-border font-bold">
            <th scope="row" className="text-start" colSpan={2}>
              {fm(m.totals)}
            </th>
            <td className="text-end tabular-nums">{money(total)}</td>
            <td className="text-end tabular-nums">{money(total)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export function ConfirmDialog({
  org,
  year,
  data,
  onClose,
  onConfirmed,
}: {
  org: string;
  year: number;
  data: Computation;
  onClose: () => void;
  onConfirmed: (next: Computation) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const [attested, setAttested] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const preview = data.provision_preview;
  const version = data.version;
  if (!preview || !version) return null;
  const amount = preview.amount.startsWith("-") ? preview.amount.slice(1) : preview.amount;

  async function confirm() {
    if (!version) return;
    setBusy(true);
    setError(null);
    const result = await corporateApi.confirm(org, year, { version: version.number, attested });
    setBusy(false);
    if (result.status === 201) {
      onConfirmed(result.body);
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.confirmTitle, { year })}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(m.cancel)}
          </Button>
          <Button
            variant="primary"
            onClick={() => void confirm()}
            disabled={!attested || busy || preview.accounts_missing}
            aria-busy={busy}
          >
            {busy
              ? fm(m.confirming)
              : preview.posts_nothing
                ? fm(m.confirmOnly)
                : fm(m.confirmPost, { amount: money(amount) })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <p className="text-sm text-fg-muted">
          {fm(m.confirmHeader, {
            number: version.number,
            total: money(preview.total_tax),
            previous: money(preview.previous_total),
          })}
        </p>
        <JournalPreview preview={preview} />
        <p className="text-sm text-fg-success" data-testid="corporate-tax-book-unchanged">
          {fm(m.taxBookUnchanged)}
        </p>
        {preview.accounts_missing ? (
          <p className="text-sm text-fg-danger">{fm(m.accountsMissing)}</p>
        ) : null}
        <p className="text-sm text-fg-muted">{fm(m.reconfirmNote)}</p>
        <div className="flex flex-col gap-2 rounded-md border border-border-warning p-3">
          <strong>{fm(m.attestTitle)}</strong>
          <p className="text-sm">{fm(m.attestText)}</p>
          <Checkbox
            checked={attested}
            onCheckedChange={(value) => setAttested(value === true)}
            label={fm(m.attest)}
          />
        </div>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}

export function ConfirmedNotice({ org, data }: { org: string; data: Computation }) {
  const fm = useFormatMessage();
  const journal = data.version?.provision_journal;
  return (
    <p role="status" className="rounded-md bg-surface-inverse p-3 text-fg-inverse">
      {fm(m.confirmed, { number: data.version?.number ?? 0 })}
      {journal ? (
        <Link className="ms-2 underline" href={journalUrl(org, journal.id)}>
          {fm(m.viewJournal)}
        </Link>
      ) : null}
    </p>
  );
}
