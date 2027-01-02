"use client";

/**
 * New invoice inside the Create corner (Z-03): the menu grows into a short form — customer, due
 * date, reference and one line — with the total rolling as the person types. It is the invoice
 * editor in small: same defaults (the first revenue account, the tax code the server resolves for
 * this customer and date), same figures from the server. **Save draft** opens the draft in the
 * full editor; **Approve** posts it first. Anything more (several lines, discounts, attachments)
 * is one click away in the full form.
 */
import { RollingText, formatMoney, newDocumentLine, type DocumentGridLine } from "@numo9/ui";
import type { AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import { accountsApi } from "@/accounts/api";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useDocumentCalculation, type MirrorTaxCode } from "@/documents/useDocumentCalculation";
import { useTaxDefaults } from "@/documents/useTaxDefaults";
import { defineMessages, useFormatMessage } from "@/i18n";
import { taxApi, type TaxCode } from "@/tax/api";

import { invoiceUrl, invoicesApi, type Invoice, type Refusal } from "./api";

const m = defineMessages({
  customer: { id: "quickCreate.form.customer", defaultMessage: "Customer", description: "Field" },
  choose: {
    id: "quickCreate.form.choose",
    defaultMessage: "Choose a customer",
    description: "First option of the customer field",
  },
  noCustomer: {
    id: "quickCreate.form.noCustomer",
    defaultMessage: "No customer yet. Add one first.",
    description: "The organisation has no customer",
  },
  addCustomer: {
    id: "quickCreate.form.addCustomer",
    defaultMessage: "Add a customer",
    description: "Link",
  },
  dueDate: { id: "quickCreate.form.dueDate", defaultMessage: "Due date", description: "Field" },
  reference: {
    id: "quickCreate.form.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  description: {
    id: "quickCreate.form.description",
    defaultMessage: "Description",
    description: "Field",
  },
  quantity: { id: "quickCreate.form.quantity", defaultMessage: "Quantity", description: "Field" },
  price: { id: "quickCreate.form.price", defaultMessage: "Unit price", description: "Field" },
  total: { id: "quickCreate.form.total", defaultMessage: "Total", description: "Figure" },
  totalWith: {
    id: "quickCreate.form.totalWith",
    defaultMessage: "Total with {taxes}",
    description: "The total and the taxes in it, e.g. Total with HST (ON)",
  },
  approve: { id: "quickCreate.form.approve", defaultMessage: "Approve", description: "Button" },
  save: { id: "quickCreate.form.save", defaultMessage: "Save draft", description: "Button" },
  saving: { id: "quickCreate.form.saving", defaultMessage: "Saving…", description: "Button" },
  more: {
    id: "quickCreate.form.more",
    defaultMessage: "Open the full form",
    description: "Link to the invoice editor",
  },
  failed: {
    id: "quickCreate.form.failed",
    defaultMessage: "The invoice wasn't saved. Try again.",
    description: "Error",
  },
  notApproved: {
    id: "quickCreate.form.notApproved",
    defaultMessage: "Saved as a draft, but not approved: {reason}",
    description: "The draft is there; approving it was refused",
  },
  openDraft: {
    id: "quickCreate.form.openDraft",
    defaultMessage: "Open the draft",
    description: "Link",
  },
});

/** Shown in an empty price. */
const NO_PRICE = "0.00";
/** Between the names of two taxes: GST + QST. */
const PLUS = " + ";

const mirror = (code: TaxCode): MirrorTaxCode => ({
  id: code.id,
  components: code.components.map((c) => ({ key: c.key, name: c.name, rate: c.rate })),
});

/** The first message of a refusal: `{detail}` or `{field: [message]}`. */
function reasonOf(body: Refusal | null): string {
  if (!body || typeof body !== "object") return "";
  if (typeof body.detail === "string") return body.detail;
  const first = Object.values(body).flat(2)[0];
  return typeof first === "string" ? first : "";
}

function QuickField({ label, children }: Readonly<{ label: string; children: ReactNode }>) {
  return (
    <label className="n9-quick-field">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function QuickInvoice({ org, onDone }: Readonly<{ org: string; onDone: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const ids = useId();
  const first = useRef<HTMLSelectElement>(null);
  const date = useMemo(() => new Date().toISOString().slice(0, 10), []);
  const [customers, setCustomers] = useState<ContactSummary[] | null>(null);
  const [codes, setCodes] = useState<TaxCode[]>([]);
  const [customer, setCustomer] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [reference, setReference] = useState("");
  const [lines, setLines] = useState<DocumentGridLine[]>(() => [
    { ...newDocumentLine(), quantity: "1" },
  ]);
  const [busy, setBusy] = useState<"save" | "approve" | null>(null);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Invoice | null>(null);
  const line = lines[0]!;
  const edit = (change: Partial<DocumentGridLine>) =>
    setLines((current) => current.map((one) => ({ ...one, ...change })));

  useEffect(() => {
    let live = true;
    void contactsApi
      .list(org, { status: "active", role: "customer" })
      .then((r) => live && setCustomers(r.status === 200 ? r.body.results : []))
      .catch(() => live && setCustomers([]));
    void accountsApi
      .list(org, "active")
      .then((r) => {
        const revenue = r.status === 200 ? r.body.results.find((a) => a.type === "revenue") : null;
        if (live && revenue)
          setLines((current) =>
            current.map((one) => (one.account ? one : { ...one, account: revenue.id })),
          );
      })
      .catch(() => undefined);
    void taxApi
      .codes(org, { side: "sales", date })
      .then((r) => live && setCodes(r.status === 200 ? r.body.results : []))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [org, date]);
  useEffect(() => {
    first.current?.focus({ preventScroll: true });
  }, [customers]);

  useTaxDefaults({
    org,
    side: "sales",
    date,
    contact: customer || null,
    lines,
    setLines,
    enabled: Boolean(customer),
  });
  const { totals } = useDocumentCalculation({
    org,
    side: "sales",
    kind: "invoice",
    date,
    taxMode: "exclusive",
    discountType: "none",
    discountValue: "0",
    lines,
    taxCodes: useMemo(() => codes.map(mirror), [codes]),
    contact: customer || null,
  });
  const taxes = totals.taxes.filter((tax) => Number(tax.amount) !== 0).map((tax) => tax.name);
  const totalLabel = taxes.length ? fm(m.totalWith, { taxes: taxes.join(PLUS) }) : fm(m.total);

  const submit = async (approve: boolean) => {
    if (busy || !customer) return;
    setBusy(approve ? "approve" : "save");
    setError("");
    const saved = await invoicesApi
      .create(org, {
        customer,
        date,
        due_date: dueDate || null,
        reference,
        tax_mode: "exclusive",
        notes: "",
        lines: [
          {
            description: line.description,
            quantity: line.quantity || "1",
            unit_price: line.unitPrice || "0",
            discount_type: "none",
            discount_value: "0",
            account: line.account,
            tax_code: line.taxCode,
          },
        ],
      })
      .catch(() => null);
    if (!saved || saved.status !== 201 || !saved.body?.id) {
      setBusy(null);
      setError(reasonOf(saved?.body ?? null) || fm(m.failed));
      return;
    }
    if (approve) {
      const posted = await invoicesApi.approve(org, saved.body.id).catch(() => null);
      if (!posted || posted.status !== 200) {
        setBusy(null);
        setDraft(saved.body);
        setError(fm(m.notApproved, { reason: reasonOf(posted?.body ?? null) }));
        return;
      }
    }
    router.push(invoiceUrl(org, saved.body.id));
    onDone();
  };

  const full = `/o/${org}/sales/invoices/new${customer ? `?customer=${customer}` : ""}`;

  if (customers?.length === 0)
    return (
      <div className="flex flex-col items-start gap-3 pb-2">
        <p>{fm(m.noCustomer)}</p>
        <Link
          href={`/o/${org}/contacts/new?role=customer`}
          onClick={onDone}
          className="n9-press flex min-h-13 items-center rounded-[0.875rem] bg-fg px-6 font-semibold text-surface"
        >
          {fm(m.addCustomer)}
        </Link>
      </div>
    );

  return (
    <form
      data-quick-invoice=""
      aria-describedby={error ? `${ids}-error` : undefined}
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        void submit(false);
      }}
      className="flex flex-col gap-2.5"
    >
      <QuickField label={fm(m.customer)}>
        <select
          ref={first}
          required
          value={customer}
          disabled={customers === null}
          onChange={(event) => setCustomer(event.target.value)}
        >
          <option value="">{fm(m.choose)}</option>
          {(customers ?? []).map((one) => (
            <option key={one.id} value={one.id}>
              {one.display_name}
            </option>
          ))}
        </select>
      </QuickField>
      <div className="grid grid-cols-2 gap-2.5">
        <QuickField label={fm(m.dueDate)}>
          <input
            type="date"
            value={dueDate}
            min={date}
            onChange={(event) => setDueDate(event.target.value)}
          />
        </QuickField>
        <QuickField label={fm(m.reference)}>
          <input
            type="text"
            value={reference}
            maxLength={255}
            autoComplete="off"
            onChange={(event) => setReference(event.target.value)}
          />
        </QuickField>
      </div>
      <QuickField label={fm(m.description)}>
        <input
          type="text"
          value={line.description}
          autoComplete="off"
          onChange={(event) => edit({ description: event.target.value })}
        />
      </QuickField>
      <div className="grid grid-cols-2 gap-2.5">
        <QuickField label={fm(m.quantity)}>
          <input
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            value={line.quantity}
            onChange={(event) => edit({ quantity: event.target.value })}
          />
        </QuickField>
        <QuickField label={fm(m.price)}>
          <input
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            placeholder={NO_PRICE}
            value={line.unitPrice ?? ""}
            onChange={(event) => edit({ unitPrice: event.target.value })}
          />
        </QuickField>
      </div>
      <p className="flex items-baseline justify-between gap-3 px-0.5 pt-2 pb-1.5">
        <span>{totalLabel}</span>
        <RollingText
          value={formatMoney(totals.total, { locale })}
          className="figure text-[2.125rem] leading-none"
        />
      </p>
      {error ? (
        <p
          id={`${ids}-error`}
          role="alert"
          className="flex flex-wrap gap-x-1.5 rounded-xl bg-surface px-3.5 py-2.5 text-fg"
        >
          <span>{error}</span>
          {draft ? (
            <Link
              href={invoiceUrl(org, draft.id)}
              onClick={onDone}
              className="font-semibold underline"
            >
              {fm(m.openDraft)}
            </Link>
          ) : null}
        </p>
      ) : null}
      {draft ? null : (
        <div className="flex gap-2.5">
          <button
            type="button"
            disabled={!customer || busy !== null}
            onClick={() => void submit(true)}
            className="n9-press min-h-13 flex-1 rounded-[0.875rem] bg-fg px-5 font-semibold text-surface disabled:opacity-50"
          >
            {fm(busy === "approve" ? m.saving : m.approve)}
          </button>
          <button
            type="submit"
            disabled={!customer || busy !== null}
            className="n9-press min-h-13 rounded-[0.875rem] bg-[#ffe77b] px-5 font-semibold text-[#111111] hover:bg-[#fff2b8] disabled:opacity-50"
          >
            {fm(busy === "save" ? m.saving : m.save)}
          </button>
        </div>
      )}
      <Link
        href={full}
        onClick={onDone}
        className="self-start py-2 text-sm font-semibold underline"
        data-quick-full=""
      >
        {fm(m.more)}
      </Link>
    </form>
  );
}
