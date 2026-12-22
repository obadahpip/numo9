"use client";

/**
 * Credit note editor (D-06-T09), `/o/:org/sales/credit-notes/new` and `/:id`: the invoice editor's
 * look — the header (customer, credit note date, reference, tax mode), the **same shared grid**
 * (sales side; lines copied from the invoice's current revision by "Credit this invoice"), the
 * live totals — under a red **Credit note** chip, with the period ribbon of its date (its tax
 * reverses in that period). Save draft, Approve (posts Dr revenue / Dr each tax / Cr AR); a date in
 * a filed GST/HST period is refused naming it, then offers **Approve as a late adjustment**
 * (D-06-T06). An approved credit note shows what is left, the **apply panel** (the customer's open
 * invoices — split over two invoices in one step), the **refund** form, what it was applied to and
 * refunded, and its PDF.
 *
 * A package without credit notes gets the locked panel in place from the API's 402 — never a
 * redirect (gap-14).
 */
import {
  Badge,
  Button,
  DocumentLines,
  DocumentTotals,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  newDocumentLine,
  type AppLocale,
  type DocumentGridLine,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { DocumentLanguageControl } from "@/documents/language/DocumentLanguageControl";
import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { pickerTaxCode } from "@/banking/MoneyForm";
import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { ApplyCreditPanel, type OpenDocument } from "@/documents/credits/ApplyCreditPanel";
import { RefundCreditForm } from "@/documents/credits/RefundCreditForm";
import { DocumentWarnings } from "@/documents/DocumentWarnings";
import { useDocumentLinesLabels, useDocumentTotalsLabels } from "@/documents/labels";
import { firstError } from "@/documents/recurring/RecurringParts";
import { TaxNotices } from "@/documents/TaxNotices";
import { useDocumentCalculation, type MirrorTaxCode } from "@/documents/useDocumentCalculation";
import { useTaxDefaults } from "@/documents/useTaxDefaults";
import { useFormatMessage } from "@/i18n";
import { taxApi, type TaxCode } from "@/tax/api";

import type { Refusal, TaxMode } from "../invoices/api";
import { gridLine, invoiceLines } from "../invoices/InvoiceEditor";
import { PeriodRibbon } from "../invoices/PeriodRibbon";
import { creditNotesApi, creditNoteUrl, type CreditNote, type CreditNoteInput } from "./api";
import { cnm } from "./messages";

const today = () => new Date().toISOString().slice(0, 10);
const USABLE = new Set(["approved", "partially_applied"]);

function mirrorTaxCode(code: TaxCode): MirrorTaxCode {
  return {
    id: code.id,
    components: code.components.map((c) => ({ key: c.key, name: c.name, rate: c.rate })),
  };
}

/** A filed GST/HST period refusal: approving again as a late adjustment is offered. */
const isFiledPeriod = (refusal: Refusal | null) =>
  Boolean(refusal?.code && refusal.code.endsWith("filed_period"));

function ApplyToInvoices({
  org,
  note,
  onDone,
}: Readonly<{ org: string; note: CreditNote; onDone: (note: CreditNote) => void }>) {
  const fm = useFormatMessage();
  const load = useCallback(
    async (): Promise<OpenDocument[]> => {
      const r = await creditNotesApi.invoices(org, note.id);
      return r.status === 200
        ? r.body.results.map((invoice) => ({ ...invoice, secondary: invoice.reference }))
        : [];
    },
    // The credit note's figures: reload the invoices once it has been applied or refunded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [org, note.id, note.remaining],
  );
  return (
    <ApplyCreditPanel
      remaining={note.remaining}
      load={load}
      apply={async (rows) => {
        const result = await creditNotesApi.apply(org, note.id, {
          applications: rows.map((row) => ({ invoice: row.id, amount: row.amount })),
        });
        if (result.status !== 200) return firstError(result.body) ?? fm(cnm.failed);
        onDone(result.body);
        return null;
      }}
      labels={{
        title: fm(cnm.applyTitle),
        hint: fm(cnm.applyHint),
        none: fm(cnm.applyNone),
        document: fm(cnm.applyInvoice),
        due: fm(cnm.applyDue),
        owed: fm(cnm.applyOwed),
        amount: fm(cnm.applyAmount),
        amountFor: (invoice) => fm(cnm.applyAmountFor, { invoice }),
        total: (amount) => fm(cnm.applyTotal, { amount }),
        overDocument: (invoice, owed) => fm(cnm.applyOverInvoice, { invoice, owed }),
        overCredit: (left) => fm(cnm.applyOverCredit, { left }),
        remaining: (amount) => fm(cnm.remaining, { amount }),
        button: fm(cnm.applyButton),
        busy: fm(cnm.busy),
        applied: (count) => fm(cnm.applied, { count }),
      }}
    />
  );
}

function RefundToCustomer({
  org,
  note,
  onDone,
}: Readonly<{ org: string; note: CreditNote; onDone: (note: CreditNote) => void }>) {
  const fm = useFormatMessage();
  return (
    <RefundCreditForm
      org={org}
      remaining={note.remaining}
      submit={async (body) => {
        const result = await creditNotesApi.refund(org, note.id, body);
        if (result.status !== 200) return firstError(result.body) ?? fm(cnm.failed);
        onDone(result.body);
        return null;
      }}
      labels={{
        title: fm(cnm.refundTitle),
        bank: fm(cnm.refundBank),
        chooseBank: fm(cnm.chooseBank),
        date: fm(cnm.refundDate),
        amount: fm(cnm.refundAmount),
        reference: fm(cnm.refundReference),
        button: fm(cnm.refundButton),
        busy: fm(cnm.busy),
        done: fm(cnm.refunded),
      }}
    />
  );
}

export function CreditNoteEditor({
  org,
  id,
  navigate,
}: Readonly<{ org: string; id?: string; navigate?: (href: string) => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const linesLabels = useDocumentLinesLabels("sales");
  const totalsLabels = useDocumentTotalsLabels();

  const [note, setNote] = useState<CreditNote | null>(null);
  const [failed, setFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [loading, setLoading] = useState(Boolean(id));
  const [customers, setCustomers] = useState<ContactSummary[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [codes, setCodes] = useState<TaxCode[]>([]);

  const [customer, setCustomer] = useState("");
  const [date, setDate] = useState(today);
  const [reference, setReference] = useState("");
  const [taxMode, setTaxMode] = useState<TaxMode>("exclusive");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<DocumentGridLine[]>(() => [newDocumentLine()]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [refresh, setRefresh] = useState(0);

  const fill = useCallback((loaded: CreditNote) => {
    setNote(loaded);
    setCustomer(loaded.customer.id);
    setDate(loaded.date);
    setReference(loaded.reference);
    setTaxMode(loaded.tax_mode);
    setNotes(loaded.notes);
    setLines(loaded.lines.length ? loaded.lines.map(gridLine) : [newDocumentLine()]);
    setRefresh((n) => n + 1);
  }, []);

  /** A refusal, or the locked panel when the package doesn't include credit notes (402). */
  const refuse = (status: number, body: unknown) => {
    const decision = status === 402 ? decisionFromError(body) : null;
    if (decision) return setGated(decision);
    setRefusal(body && typeof body === "object" ? (body as Refusal) : {});
  };

  useEffect(() => {
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results : []));
    void contactsApi
      .list(org, { status: "active", role: "customer" })
      .then((r) => setCustomers(r.status === 200 ? r.body.results : []));
  }, [org]);

  useEffect(() => {
    void taxApi
      .codes(org, { side: "sales", date })
      .then((r) => setCodes(r.status === 200 ? r.body.results : []))
      .catch(() => setCodes([]));
  }, [org, date]);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    void creditNotesApi.get(org, id).then((result) => {
      setLoading(false);
      const decision = result.status === 402 ? decisionFromError(result.body) : null;
      if (decision) setGated(decision);
      else if (result.status === 200 && result.body.id) fill(result.body);
      else setFailed(true);
    });
  }, [org, id, fill]);

  // A new credit note's first line starts on the first revenue account (as the invoice editor).
  const revenue = useMemo(() => accounts.filter((a) => a.type === "revenue"), [accounts]);
  useEffect(() => {
    if (id || !revenue[0]) return;
    const first = revenue[0].id;
    setLines((current) => {
      const [only] = current;
      return current.length === 1 && only && !only.account
        ? [{ ...only, account: first }]
        : current;
    });
  }, [id, revenue]);

  const pickerAccounts = useMemo(() => accounts.map(pickerAccount), [accounts]);
  const pickerCodes = useMemo(() => codes.map(pickerTaxCode), [codes]);
  const accountDefaults = useMemo(
    () =>
      Object.fromEntries(
        accounts.filter((a) => a.default_tax_key).map((a) => [a.id, a.default_tax_key]),
      ),
    [accounts],
  );
  const calculation = useDocumentCalculation({
    org,
    side: "sales",
    kind: "credit_note",
    date,
    taxMode,
    discountType: "none",
    discountValue: "0",
    lines,
    taxCodes: useMemo(() => codes.map(mirrorTaxCode), [codes]),
    contact: customer || null,
  });

  const editable = !note || note.status === "draft";
  const taxDefaults = useTaxDefaults({
    org,
    side: "sales",
    date,
    contact: customer || null,
    lines,
    setLines,
    enabled: editable,
  });
  const ready = Boolean(customer && date);

  const body = (): CreditNoteInput => ({
    customer,
    date,
    invoice: note?.invoice?.id ?? null,
    reference,
    tax_mode: taxMode,
    notes,
    lines: invoiceLines(lines, (line) => Boolean(taxDefaults.taxOverridden?.[line])),
    ...(note ? { version: note.version } : {}),
  });

  const save = async (): Promise<CreditNote | null> => {
    setRefusal(null);
    setNotice("");
    const result = note
      ? await creditNotesApi.update(org, note.id, body())
      : await creditNotesApi.create(org, body());
    if (result.status === 200 || result.status === 201) {
      fill(result.body);
      if (!note) {
        const href = creditNoteUrl(org, result.body.id);
        if (navigate) navigate(href);
        else window.history.replaceState(null, "", href);
      }
      return result.body;
    }
    refuse(result.status, result.body);
    return null;
  };

  const saveDraft = async () => {
    if (busy || !ready) return;
    setBusy(true);
    const saved = await save();
    setBusy(false);
    if (saved) setNotice(fm(cnm.saved));
  };

  const approve = async (lateAdjustment = false) => {
    if (busy || !ready) return;
    setBusy(true);
    const saved = await save();
    if (!saved) {
      setBusy(false);
      return;
    }
    const result = await creditNotesApi.approve(org, saved.id, lateAdjustment);
    setBusy(false);
    if (result.status === 200) {
      fill(result.body);
      setNotice(fm(cnm.approved, { number: result.body.number }));
    } else refuse(result.status, result.body);
  };

  const remove = async () => {
    if (!note || busy) return;
    setBusy(true);
    const result = await creditNotesApi.remove(org, note.id);
    setBusy(false);
    if (result.status === 204) {
      const href = `/o/${org}/sales/invoices?tab=credit_notes`;
      if (navigate) navigate(href);
      else window.location.assign(href);
    } else refuse(result.status, result.body);
  };

  /** Applied or refunded: once nothing is left the panels close, so their notice shows here. */
  const used = (message: string) => (loaded: CreditNote) => {
    fill(loaded);
    setRefusal(null);
    setNotice(USABLE.has(loaded.status) ? "" : message);
  };

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (failed) {
    return (
      <ErrorState
        title={fm(cnm.loadFailed)}
        retryLabel={fm(cnm.retry)}
        onRetry={() => window.location.reload()}
      />
    );
  }
  if (loading) return <Skeleton className="h-96" />;

  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  const select =
    "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const heading = note?.number
    ? fm(cnm.title, { number: note.number })
    : note
      ? fm(cnm.draftTitle)
      : fm(cnm.newTitle);

  return (
    <div className="flex min-w-0 max-w-6xl flex-col gap-5" data-credit-note-editor="">
      <form
        aria-labelledby={`${ids}-title`}
        onSubmit={(event) => {
          event.preventDefault();
          void saveDraft();
        }}
        className="flex flex-col gap-5"
        noValidate
      >
        <div className="flex flex-wrap items-center gap-3">
          <Badge tone="danger" data-credit-note-chip="">
            {fm(cnm.chip)}
          </Badge>
          <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
            {heading}
          </h1>
          {note ? <Badge tone="neutral">{fm(cnm.status, { status: note.status })}</Badge> : null}
          <DocumentLanguageControl
            org={org}
            documentRef={note?.id ? { org, side: "sales", kind: "credit_note", id: note.id } : null}
            contactId={customer || null}
          />
          {note && note.status !== "draft" ? (
            <span className="text-sm text-fg-muted" data-remaining-header="">
              {fm(cnm.remaining, { amount: formatMoney(note.remaining, { locale }) })}
            </span>
          ) : null}
          {note?.invoice ? (
            <Link href={note.invoice.url} className="text-sm text-fg-link underline">
              {fm(cnm.credits, { number: note.invoice.number })}
            </Link>
          ) : null}
          {note ? (
            <a
              href={note.pdf}
              target="_blank"
              rel="noreferrer"
              className="ms-auto text-sm text-fg-link underline"
            >
              {fm(cnm.pdf)}
            </a>
          ) : null}
        </div>
        <PeriodRibbon
          org={org}
          id={note?.id ?? null}
          refresh={refresh}
          preview={creditNotesApi.preview}
        />
        {!editable ? (
          <p className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg" role="note">
            {fm(cnm.readOnly)}
          </p>
        ) : null}
        <fieldset
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          aria-label={fm(cnm.form)}
          disabled={!editable}
        >
          <label className={field}>
            {fm(cnm.customer)}
            <select
              value={customer}
              onChange={(e) => setCustomer(e.target.value)}
              required
              disabled={Boolean(note?.invoice)}
              className={select}
            >
              <option value="">{fm(cnm.chooseCustomer)}</option>
              {customers.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.display_name}
                </option>
              ))}
              {note && !customers.some((c) => c.id === note.customer.id) ? (
                <option value={note.customer.id}>{note.customer.name}</option>
              ) : null}
            </select>
          </label>
          <label className={field}>
            {fm(cnm.date)}
            <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
          </label>
          <label className={field}>
            {fm(cnm.reference)}
            <Input value={reference} onChange={(e) => setReference(e.target.value)} />
          </label>
          <label className={field}>
            {fm(cnm.taxMode)}
            <select
              value={taxMode}
              onChange={(e) => setTaxMode(e.target.value as TaxMode)}
              className={select}
            >
              <option value="exclusive">{fm(cnm.taxExclusive)}</option>
              <option value="inclusive">{fm(cnm.taxInclusive)}</option>
              <option value="no_tax">{fm(cnm.taxNone)}</option>
            </select>
          </label>
        </fieldset>

        <DocumentLines
          lines={lines}
          onChange={setLines}
          side="sales"
          date={date}
          accounts={pickerAccounts}
          taxCodes={pickerCodes}
          amounts={calculation.amounts}
          accountDefaults={accountDefaults}
          taxWhy={taxDefaults.taxWhy}
          taxAuto={taxDefaults.taxAuto}
          taxOverridden={taxDefaults.taxOverridden}
          onResetTax={taxDefaults.reset}
          labels={linesLabels}
          locale={locale}
          readOnly={!editable}
        />

        <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
          <label className={`${field} flex-1`}>
            {fm(cnm.notes)}
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={3}
              disabled={!editable}
              className="rounded-md border border-border bg-surface p-2 text-sm font-normal text-fg"
            />
          </label>
          <div className="flex flex-col gap-2 xl:w-96">
            <DocumentWarnings warnings={calculation.warnings} />
            <TaxNotices notices={taxDefaults.notices} />
            <DocumentTotals
              value={calculation.totals}
              discountType="none"
              discountValue="0"
              noDiscount
              readOnly
              pending={calculation.pending}
              labels={totalsLabels}
              locale={locale}
            />
          </div>
        </div>

        {refusal ? (
          <div
            role="alert"
            className="flex flex-col gap-2 rounded-md border border-border-danger p-3 text-sm"
            data-refusal={refusal.code ?? ""}
          >
            <p className="font-semibold text-fg-danger">{firstError(refusal) ?? fm(cnm.failed)}</p>
            {isFiledPeriod(refusal) && editable ? (
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void approve(true)}
                >
                  {fm(cnm.approveLate)}
                </Button>
                <span className="text-fg-muted">{fm(cnm.lateHint)}</span>
              </div>
            ) : null}
          </div>
        ) : null}
        <p role="status" className="text-sm text-fg">
          {notice}
        </p>
        {editable ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" variant="secondary" disabled={busy || !ready}>
              {busy ? fm(cnm.busy) : fm(cnm.saveDraft)}
            </Button>
            <Button
              type="button"
              variant="primary"
              disabled={busy || !ready}
              onClick={() => void approve()}
            >
              {fm(cnm.approve)}
            </Button>
            {note ? (
              <Button type="button" variant="ghost" disabled={busy} onClick={() => void remove()}>
                {fm(cnm.deleteDraft)}
              </Button>
            ) : null}
            <span className="text-sm text-fg-muted">{fm(cnm.approveHint)}</span>
          </div>
        ) : null}
      </form>

      {note && USABLE.has(note.status) ? (
        <div className="grid gap-4 xl:grid-cols-2">
          <ApplyToInvoices org={org} note={note} onDone={used(fm(cnm.applyDone))} />
          <RefundToCustomer org={org} note={note} onDone={used(fm(cnm.refunded))} />
        </div>
      ) : null}

      {note && note.applications.length ? (
        <section className="flex flex-col gap-2" data-applications="">
          <h2 className="text-base font-semibold text-fg">{fm(cnm.applications)}</h2>
          <ul className="flex flex-col gap-1 text-sm">
            {note.applications.map((item) => (
              <li key={item.id} className="flex gap-3 tabular-nums">
                <span>{formatDate(item.date, { locale })}</span>
                <Link href={item.url} className="text-fg-link underline">
                  {item.invoice.number}
                </Link>
                <span className={item.removed ? "line-through" : ""}>
                  {formatMoney(item.amount, { locale })}
                </span>
                {item.removed ? <span className="text-fg-muted">{fm(cnm.removed)}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {note && note.refunds.length ? (
        <section className="flex flex-col gap-2" data-refunds="">
          <h2 className="text-base font-semibold text-fg">{fm(cnm.refunds)}</h2>
          <ul className="flex flex-col gap-1 text-sm">
            {note.refunds.map((item) => (
              <li key={item.id} className="flex gap-3 tabular-nums">
                <span>{formatDate(item.date, { locale })}</span>
                <span>{item.bank_account.name}</span>
                <span>{formatMoney(item.amount, { locale })}</span>
                <span>{item.reference}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
