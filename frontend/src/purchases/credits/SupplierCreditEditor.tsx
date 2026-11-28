"use client";

/**
 * Supplier credit editor (E-03-T09), `/o/:org/purchases/supplier-credits/new` and `/:id`: the bill
 * editor's header (supplier, date, the supplier's credit note number, reference, tax mode) and the
 * **same shared grid** (purchase side), the totals; Save draft and Approve (posts Dr AP / Cr expense
 * / Cr ITC). An approved credit shows what is left, the **apply panel** (its amount split over the
 * supplier's open bills in one step), what it was applied to, and the refund form (the supplier
 * paid it back into a bank account) — the credit note screens' layout, supplier side.
 */
import {
  Badge,
  Button,
  DocumentLines,
  DocumentTotals,
  ErrorState,
  Input,
  newDocumentLine,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
  type DocumentGridLine,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { bankingApi, type BankAccount } from "@/banking/api";
import { pickerTaxCode } from "@/banking/MoneyForm";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { DocumentWarnings } from "@/documents/DocumentWarnings";
import { useDocumentLinesLabels, useDocumentTotalsLabels } from "@/documents/labels";
import { firstError } from "@/documents/recurring/RecurringParts";
import { useDocumentCalculation, type MirrorTaxCode } from "@/documents/useDocumentCalculation";
import { useFormatMessage } from "@/i18n";
import { taxApi, type TaxCode } from "@/tax/api";

import type { BillLine, BillLineInput, Refusal, TaxMode } from "../api";
import { billLines, gridLine } from "../BillEditor";
import {
  supplierCreditsApi,
  supplierCreditUrl,
  type SupplierCredit,
  type SupplierCreditInput,
} from "./api";
import { ApplyPanel } from "./ApplyPanel";
import { scm } from "./messages";

const today = () => new Date().toISOString().slice(0, 10);
const USABLE = new Set(["approved", "partially_applied"]);

function mirrorTaxCode(code: TaxCode): MirrorTaxCode {
  return {
    id: code.id,
    components: code.components.map((c) => ({
      key: c.key,
      name: c.name,
      rate: c.rate,
      ...(c.recoverable_pct === null ? {} : { claimable_pct: c.recoverable_pct }),
    })),
  };
}

function creditLine(line: BillLineInput): BillLineInput {
  const copy = { ...line };
  delete copy.po_line;
  return copy;
}

function RefundForm({
  org,
  credit,
  onDone,
}: Readonly<{ org: string; credit: SupplierCredit; onDone: (credit: SupplierCredit) => void }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [bank, setBank] = useState("");
  const [date, setDate] = useState(today);
  const [amount, setAmount] = useState(credit.remaining);
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    void bankingApi
      .accounts(org)
      .then((r) => setBanks(r.status === 200 ? r.body.results : []))
      .catch(() => setBanks([]));
  }, [org]);
  useEffect(() => setAmount(credit.remaining), [credit.remaining]);
  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  const submit = async () => {
    if (!bank || busy) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const result = await supplierCreditsApi.refund(org, credit.id, {
      bank_account: bank,
      date,
      amount,
      reference,
    });
    setBusy(false);
    if (result.status === 200) {
      setNotice(fm(scm.refunded));
      onDone(result.body);
    } else setError(firstError(result.body) ?? fm(scm.failed));
  };
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-refund-form=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(scm.refundTitle)}
      </h2>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {fm(scm.refundBank)}
          <select
            value={bank}
            onChange={(e) => setBank(e.target.value)}
            className="min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg"
          >
            <option value="">{fm(scm.chooseBank)}</option>
            {banks.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(scm.refundDate)}
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className={field}>
          {fm(scm.refundAmount)}
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <label className={field}>
          {fm(scm.refundReference)}
          <Input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <Button
          type="button"
          variant="secondary"
          disabled={busy || !bank}
          onClick={() => void submit()}
        >
          {busy ? fm(scm.busy) : fm(scm.refundButton)}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
    </section>
  );
}

export function SupplierCreditEditor({
  org,
  id,
  navigate,
}: Readonly<{ org: string; id?: string; navigate?: (href: string) => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const linesLabels = useDocumentLinesLabels("purchase");
  const totalsLabels = useDocumentTotalsLabels();

  const [credit, setCredit] = useState<SupplierCredit | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(Boolean(id));
  const [suppliers, setSuppliers] = useState<ContactSummary[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [codes, setCodes] = useState<TaxCode[]>([]);

  const [supplier, setSupplier] = useState("");
  const [date, setDate] = useState(today);
  const [supplierReference, setSupplierReference] = useState("");
  const [reference, setReference] = useState("");
  const [taxMode, setTaxMode] = useState<TaxMode>("exclusive");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<DocumentGridLine[]>(() => [newDocumentLine()]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [refusal, setRefusal] = useState<Refusal | null>(null);

  const fill = useCallback((loaded: SupplierCredit) => {
    setCredit(loaded);
    setSupplier(loaded.supplier.id);
    setDate(loaded.date);
    setSupplierReference(loaded.supplier_reference);
    setReference(loaded.reference);
    setTaxMode(loaded.tax_mode);
    setNotes(loaded.notes);
    setLines(
      loaded.lines.length
        ? loaded.lines.map((line) => gridLine({ ...line, po_line: null } as BillLine))
        : [newDocumentLine()],
    );
  }, []);

  useEffect(() => {
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results : []));
    void contactsApi
      .list(org, { status: "active", role: "supplier" })
      .then((r) => setSuppliers(r.status === 200 ? r.body.results : []));
  }, [org]);

  useEffect(() => {
    void taxApi
      .codes(org, { side: "purchase", date })
      .then((r) => setCodes(r.status === 200 ? r.body.results : []))
      .catch(() => setCodes([]));
  }, [org, date]);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    void supplierCreditsApi.get(org, id).then((result) => {
      setLoading(false);
      if (result.status === 200 && result.body.id) fill(result.body);
      else setFailed(true);
    });
  }, [org, id, fill]);

  // A new credit's first line starts on the first expense account (as the bill editor).
  const expense = useMemo(() => accounts.filter((a) => a.type === "expense"), [accounts]);
  useEffect(() => {
    if (id || !expense[0]) return;
    const first = expense[0].id;
    setLines((current) => {
      const [only] = current;
      return current.length === 1 && only && !only.account
        ? [{ ...only, account: first }]
        : current;
    });
  }, [id, expense]);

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
    side: "purchases",
    kind: "bill",
    date,
    taxMode,
    discountType: "none",
    discountValue: "0",
    lines,
    taxCodes: useMemo(() => codes.map(mirrorTaxCode), [codes]),
    contact: supplier || null,
  });

  const editable = !credit || credit.status === "draft";
  const ready = Boolean(supplier && date);
  const body = (): SupplierCreditInput => ({
    supplier,
    date,
    supplier_reference: supplierReference,
    reference,
    tax_mode: taxMode,
    notes,
    lines: billLines(lines, {}).map(creditLine),
    ...(credit ? { version: credit.version } : {}),
  });

  const save = async (): Promise<SupplierCredit | null> => {
    setRefusal(null);
    setNotice("");
    const result = credit
      ? await supplierCreditsApi.update(org, credit.id, body())
      : await supplierCreditsApi.create(org, body());
    if (result.status === 200 || result.status === 201) {
      fill(result.body);
      if (!credit) {
        const href = supplierCreditUrl(org, result.body.id);
        if (navigate) navigate(href);
        else window.history.replaceState(null, "", href);
      }
      return result.body;
    }
    setRefusal(result.body && typeof result.body === "object" ? result.body : {});
    return null;
  };

  const saveDraft = async () => {
    if (busy || !ready) return;
    setBusy(true);
    const saved = await save();
    setBusy(false);
    if (saved) setNotice(fm(scm.saved));
  };

  const approve = async () => {
    if (busy || !ready) return;
    setBusy(true);
    const saved = await save();
    if (!saved) {
      setBusy(false);
      return;
    }
    const result = await supplierCreditsApi.approve(org, saved.id);
    setBusy(false);
    if (result.status === 200) {
      fill(result.body);
      setNotice(fm(scm.approved));
    } else setRefusal(result.body);
  };

  if (failed) {
    return (
      <ErrorState
        title={fm(scm.loadFailed)}
        retryLabel={fm(scm.retry)}
        onRetry={() => window.location.reload()}
      />
    );
  }
  if (loading) return <Skeleton className="h-96" />;

  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  const select =
    "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const heading = credit
    ? credit.supplier_reference
      ? fm(scm.title, { reference: credit.supplier_reference })
      : fm(scm.untitled)
    : fm(scm.newTitle);

  return (
    <div className="flex min-w-0 max-w-6xl flex-col gap-5" data-supplier-credit-editor="">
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
          <h1 id={`${ids}-title`} className="text-2xl font-semibold text-fg">
            {heading}
          </h1>
          {credit ? (
            <Badge tone={credit.status === "draft" ? "neutral" : "success"}>
              {fm(scm.status, { status: credit.status })}
            </Badge>
          ) : null}
        </div>
        <fieldset
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5"
          aria-label={fm(scm.form)}
          disabled={!editable}
        >
          <label className={field}>
            {fm(scm.supplier)}
            <select
              value={supplier}
              onChange={(e) => setSupplier(e.target.value)}
              required
              className={select}
            >
              <option value="">{fm(scm.chooseSupplier)}</option>
              {suppliers.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className={field}>
            {fm(scm.date)}
            <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label className={field}>
            {fm(scm.supplierReference)}
            <Input
              value={supplierReference}
              onChange={(e) => setSupplierReference(e.target.value)}
            />
          </label>
          <label className={field}>
            {fm(scm.reference)}
            <Input value={reference} onChange={(e) => setReference(e.target.value)} />
          </label>
        </fieldset>

        <DocumentLines
          lines={lines}
          onChange={setLines}
          side="purchase"
          date={date}
          accounts={pickerAccounts}
          taxCodes={pickerCodes}
          amounts={calculation.amounts}
          accountDefaults={accountDefaults}
          labels={linesLabels}
          locale={locale}
          readOnly={!editable}
        />

        <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
          <label className={`${field} flex-1`}>
            {fm(scm.notes)}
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
          <p
            role="alert"
            className="rounded-md border border-border-danger p-3 text-sm font-semibold text-fg-danger"
            data-refusal={refusal.code ?? ""}
          >
            {firstError(refusal) ?? fm(scm.failed)}
          </p>
        ) : null}
        <p role="status" className="text-sm text-fg">
          {notice}
        </p>
        {editable ? (
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="secondary" disabled={busy || !ready}>
              {busy ? fm(scm.busy) : fm(scm.saveDraft)}
            </Button>
            <Button
              type="button"
              variant="primary"
              disabled={busy || !ready}
              onClick={() => void approve()}
            >
              {fm(scm.approve)}
            </Button>
          </div>
        ) : null}
      </form>

      {credit && USABLE.has(credit.status) ? (
        <div className="grid gap-4 xl:grid-cols-2">
          <ApplyPanel org={org} credit={credit} onApplied={fill} />
          <RefundForm org={org} credit={credit} onDone={fill} />
        </div>
      ) : null}

      {credit && credit.applications.length ? (
        <section className="flex flex-col gap-2" data-applications="">
          <h2 className="text-base font-semibold text-fg">{fm(scm.applications)}</h2>
          <ul className="flex flex-col gap-1 text-sm">
            {credit.applications.map((item) => (
              <li key={item.id} className="flex gap-3 tabular-nums">
                <span>{formatDate(item.date, { locale })}</span>
                <Link href={item.url} className="text-fg-link underline">
                  {item.bill.number}
                </Link>
                <span>{formatMoney(item.amount, { locale })}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {credit && credit.refunds.length ? (
        <section className="flex flex-col gap-2" data-refunds="">
          <h2 className="text-base font-semibold text-fg">{fm(scm.refunds)}</h2>
          <ul className="flex flex-col gap-1 text-sm">
            {credit.refunds.map((item) => (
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
