"use client";

/**
 * Split-view review of a captured receipt or bill (E-05-T15, T16), `/o/:org/purchases/capture/:id`.
 *
 * Left: the document viewer (zoom, rotate, pages) with the **region of the focused field**
 * highlighted. Right: the prefilled form — create as bill / expense claim / fixed asset, each
 * field with its confidence dot and word. Keyboard (T16): the form's fields are in **lowest
 * confidence first** order (Low, then Medium, then High) and the lowest gets the focus when the
 * item opens; Enter confirms; Esc leaves a field; J / K open the next / previous item when no
 * field is being typed in. Confirm makes a **draft** only: a supplier invoice number already used
 * is blocked with a link to the bill; a look-alike asks "It's a different bill — confirm". After a
 * confirmation the next item opens (or the inbox when none is left).
 */
import { Button, ErrorState, Input } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  captureApi,
  type BillLink,
  type CaptureItem,
  type ConfirmBody,
  type CreateKind,
} from "./api";
import { ConfidenceDot } from "./ConfidenceDot";
import { DocumentViewer } from "./DocumentViewer";
import { AMOUNT_FIELDS, formRows, initialValue, tabOrder, type FormField } from "./fields";
import { cm } from "./messages";

const LABELS: Record<FormField, MessageDescriptor> = {
  supplier: cm.fieldSupplier,
  supplier_name: cm.fieldSupplierName,
  invoice_number: cm.fieldInvoiceNumber,
  date: cm.fieldDate,
  currency: cm.fieldCurrency,
  subtotal: cm.fieldSubtotal,
  gst: cm.fieldGst,
  hst: cm.fieldHst,
  qst: cm.fieldQst,
  pst: cm.fieldPst,
  tax_total: cm.fieldTaxTotal,
  total: cm.fieldTotal,
  account: cm.fieldAccount,
  tax_code: cm.fieldTaxCode,
};
const KINDS: { kind: CreateKind; label: MessageDescriptor; submit: MessageDescriptor }[] = [
  { kind: "bill", label: cm.kindBill, submit: cm.confirmBill },
  { kind: "expense", label: cm.kindExpense, submit: cm.confirmExpense },
  { kind: "asset", label: cm.kindAsset, submit: cm.confirmAsset },
];
const CREATE = "__create__";
const WIDE: ReadonlySet<FormField> = new Set([
  "supplier",
  "supplier_name",
  "invoice_number",
  "date",
  "currency",
  "account",
  "tax_code",
]);

/** A key press that is a shortcut, not typing (T16). */
export function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}

export function captureUrl(org: string, id?: string | null): string {
  return id ? `/o/${org}/purchases/capture/${id}` : `/o/${org}/purchases/capture`;
}

type Refusal =
  | { kind: "duplicate"; existing: BillLink }
  | { kind: "similar"; message: string }
  | { kind: "error"; message: string };

export function CaptureReview({ org, id }: { org: string; id: string }) {
  const fm = useFormatMessage();
  const router = useRouter();
  const [item, setItem] = useState<CaptureItem | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [values, setValues] = useState<Record<string, string>>({});
  const [kind, setKind] = useState<CreateKind>("bill");
  const [focused, setFocused] = useState<FormField | null>(null);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    setRefusal(null);
    void captureApi.get(org, id).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && Array.isArray(result.body?.fields)) {
        const loaded = result.body;
        setItem(loaded);
        const start: Record<string, string> = {};
        for (const row of formRows(loaded)) start[row.name] = initialValue(row);
        if (!start.supplier && loaded.supplier_match?.suggestion?.display_name) start.supplier = "";
        setValues(start);
        setKind("bill");
        setState("ready");
      } else setState("error");
    });
    return () => {
      cancelled = true;
    };
  }, [org, id, attempt]);

  const rows = useMemo(() => (item ? formRows(item) : []), [item]);
  const ordered = useMemo(() => tabOrder(rows), [rows]);

  // The lowest-confidence field has the focus when the item opens (T16).
  useEffect(() => {
    if (state !== "ready" || !ordered.length) return;
    const first = ordered[0];
    if (!first) return;
    const input = formRef.current?.querySelector<HTMLElement>(`[name="${first.name}"]`);
    input?.focus();
  }, [state, ordered]);

  const go = useCallback(
    (target: string | null | undefined) => router.push(captureUrl(org, target)),
    [org, router],
  );

  // J / K between items, Esc leaves a field (T16).
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === "Escape" && isTyping(event.target)) {
        (event.target as HTMLElement).blur();
        return;
      }
      if (isTyping(event.target) || !item) return;
      if (event.key === "j" || event.key === "J") {
        event.preventDefault();
        if (item.queue.next) go(item.queue.next);
      } else if (event.key === "k" || event.key === "K") {
        event.preventDefault();
        if (item.queue.previous) go(item.queue.previous);
      } else if (event.key === "Enter" && !(event.target instanceof HTMLButtonElement)) {
        event.preventDefault();
        formRef.current?.requestSubmit();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [item, go]);

  if (state === "error")
    return (
      <ErrorState
        title={fm(cm.itemFailed)}
        retryLabel={fm(cm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  if (!item) return <p role="status">{fm(cm.reading)}</p>;

  const set = (name: string, value: string) => setValues((all) => ({ ...all, [name]: value }));
  const fieldOf = (name: FormField) => item.fields.find((f) => f.name === name) ?? null;
  const focusedRegion = focused ? (fieldOf(focused)?.bbox ?? null) : null;
  const pending = item.review_status === "pending";

  const body = (acknowledge: boolean): ConfirmBody => {
    const money = (name: string) => (values[name] ? values[name] : null);
    const supplier = values.supplier ?? "";
    const suggestion = item.supplier_match?.suggestion;
    return {
      kind,
      supplier: supplier && supplier !== CREATE ? supplier : null,
      create_supplier:
        supplier === CREATE
          ? {
              display_name: suggestion?.display_name || values.supplier_name || "",
              bn: suggestion?.bn ?? "",
            }
          : null,
      supplier_name: values.supplier_name ?? "",
      invoice_number: values.invoice_number ?? "",
      date: values.date ?? "",
      currency: values.currency ?? "",
      subtotal: money("subtotal"),
      gst: money("gst"),
      hst: money("hst"),
      qst: money("qst"),
      pst: money("pst"),
      tax_total: money("tax_total"),
      total: values.total ?? "",
      account: values.account || null,
      tax_code: values.tax_code || null,
      acknowledge_similar: acknowledge,
    };
  };

  const submit = async (acknowledge = false) => {
    if (busy || !pending) return;
    setBusy(true);
    setRefusal(null);
    const result = await captureApi.confirm(org, item.id, body(acknowledge));
    setBusy(false);
    if (result.status === 201) {
      go(item.queue.next);
      return;
    }
    const answer = result.body;
    if (result.status === 409 && answer.code === "capture.duplicate.number" && answer.existing)
      setRefusal({ kind: "duplicate", existing: answer.existing });
    else if (result.status === 409 && answer.code === "capture.duplicate.similar")
      setRefusal({ kind: "similar", message: String(answer.detail ?? "") });
    else
      setRefusal({
        kind: "error",
        message: fm(cm.refused, {
          detail: String(answer.detail ?? JSON.stringify(answer).slice(0, 300)),
        }),
      });
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submit(false);
  };

  const supplierOptions = () => {
    const match = item.supplier_match ?? {};
    const options: { value: string; label: string }[] = [];
    if (match.contact) options.push({ value: match.contact, label: match.contact_name ?? "" });
    for (const candidate of match.candidates ?? [])
      if (candidate.id !== match.contact)
        options.push({ value: candidate.id, label: candidate.name });
    const field = fieldOf("supplier");
    if (field?.value && !options.some((o) => o.value === field.value))
      options.push({ value: field.value, label: field.raw_text });
    return options;
  };

  const control = (name: FormField) => {
    const field = fieldOf(name);
    const common = {
      id: `capture-${name}`,
      name,
      onFocus: () => setFocused(name),
      "aria-describedby": `capture-${name}-confidence`,
      disabled: !pending,
    };
    if (name === "supplier") {
      const suggestion = item.supplier_match?.suggestion?.display_name;
      return (
        <select
          {...common}
          className="min-h-touch-target w-full rounded-md border border-border-strong bg-surface px-3 text-sm"
          value={values.supplier ?? ""}
          onChange={(e) => set("supplier", e.target.value)}
        >
          <option value="">{fm(cm.chooseSupplier)}</option>
          {supplierOptions().map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
          {suggestion ? (
            <option value={CREATE}>{fm(cm.createSupplier, { name: suggestion })}</option>
          ) : null}
        </select>
      );
    }
    if (name === "account" || name === "tax_code") {
      return (
        <select
          {...common}
          className="min-h-touch-target w-full rounded-md border border-border-strong bg-surface px-3 text-sm"
          value={values[name] ?? ""}
          onChange={(e) => set(name, e.target.value)}
        >
          <option value="">{fm(cm.leaveEmpty)}</option>
          {field?.value ? <option value={field.value}>{field.raw_text}</option> : null}
        </select>
      );
    }
    return (
      <Input
        {...common}
        type={name === "date" ? "date" : "text"}
        inputMode={AMOUNT_FIELDS.has(name) ? "decimal" : undefined}
        numeric={AMOUNT_FIELDS.has(name)}
        invalid={Boolean(field?.value) && field?.band === "low"}
        value={values[name] ?? ""}
        onChange={(e) => set(name, e.target.value)}
      />
    );
  };

  const checks = item.checks ?? {};
  const submitLabel = KINDS.find((k) => k.kind === kind)?.submit ?? cm.confirmBill;

  return (
    <section className="flex flex-col gap-4" aria-labelledby="capture-review-title">
      <div className="flex flex-wrap items-center gap-3">
        <div className="me-auto">
          <Link href={captureUrl(org)} className="text-xs text-fg-muted underline">
            {fm(cm.backToInbox)}
          </Link>
          <h1
            id="capture-review-title"
            className="flex flex-wrap items-baseline gap-2 text-2xl font-semibold tracking-tight text-fg"
          >
            {fm(cm.reviewTitle)}
            <span className="text-sm font-normal text-fg-muted">{item.document.name}</span>
          </h1>
        </div>
        {item.queue.position ? (
          <span className="text-sm font-semibold text-fg-muted" data-testid="queue-counter">
            {fm(cm.counter, { position: item.queue.position, total: item.queue.total })}
          </span>
        ) : null}
        <Button
          variant="secondary"
          size="sm"
          disabled={!item.queue.previous}
          onClick={() => go(item.queue.previous)}
          aria-keyshortcuts="K"
        >
          {fm(cm.previous)}
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={!item.queue.next}
          onClick={() => go(item.queue.next)}
          aria-keyshortcuts="J"
        >
          {fm(cm.next)}
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <DocumentViewer
          org={org}
          itemId={item.id}
          name={item.document.name}
          pages={item.pages.length}
          region={focusedRegion}
          regionLabel={focused ? fm(LABELS[focused]) : ""}
        />

        <form
          ref={formRef}
          onSubmit={onSubmit}
          className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-4"
          aria-labelledby="capture-review-title"
          noValidate
        >
          {item.status === "failed" ? (
            <div
              role="alert"
              className="rounded-md border border-border-danger bg-surface-danger-subtle p-3"
            >
              <p className="font-semibold text-fg-danger">{fm(cm.readFailed)}</p>
              <p className="text-sm">{item.error_message}</p>
              <Button
                size="sm"
                variant="secondary"
                className="mt-2"
                onClick={() =>
                  void captureApi.retry(org, item.id).then(() => setAttempt((n) => n + 1))
                }
              >
                {fm(cm.readAgain)}
              </Button>
            </div>
          ) : null}

          <fieldset className="flex flex-wrap items-center gap-2">
            <legend className="mb-1 text-xs font-semibold text-fg-muted">{fm(cm.createAs)}</legend>
            {KINDS.map((option) => (
              <label
                key={option.kind}
                className="flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm"
              >
                <input
                  type="radio"
                  name="kind"
                  value={option.kind}
                  checked={kind === option.kind}
                  onChange={() => setKind(option.kind)}
                  disabled={!pending}
                />
                {fm(option.label)}
              </label>
            ))}
          </fieldset>

          {/* DOM (keyboard) order = lowest confidence first; CSS order keeps the form's layout. */}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-6" data-testid="capture-fields">
            {ordered.map((row) => {
              const field = row.field;
              const missing = !field?.value;
              const wide = WIDE.has(row.name);
              return (
                <div
                  key={row.name}
                  style={{ order: row.position }}
                  className={wide ? "col-span-2 sm:col-span-3" : "col-span-1 sm:col-span-2"}
                  data-field={row.name}
                  data-band={missing ? "missing" : row.band}
                >
                  <div className="mb-1 flex items-center justify-between gap-2">
                    <label htmlFor={`capture-${row.name}`} className="text-xs font-semibold">
                      {fm(LABELS[row.name])}
                    </label>
                    <span id={`capture-${row.name}-confidence`}>
                      <ConfidenceDot
                        band={row.band}
                        score={field?.confidence ?? null}
                        missing={missing}
                      />
                    </span>
                  </div>
                  {control(row.name)}
                  {row.name === "supplier" && item.supplier_match?.match ? (
                    <p className="mt-1 text-xs text-fg-muted">
                      {fm(item.supplier_match.match === "bn" ? cm.matchedByBn : cm.matchedByName)}
                    </p>
                  ) : null}
                  {row.name === "date" && item.document.period ? (
                    <p className="mt-1 text-xs text-fg-muted" data-testid="period-tag">
                      {fm(cm.periodTag, {
                        period: item.document.period,
                        year: String(item.document.tax_year ?? ""),
                      })}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>

          {checks.totals === "ok" ? (
            <p className="text-xs font-semibold text-fg-success">{fm(cm.totalsOk)}</p>
          ) : checks.totals === "mismatch" ? (
            <p className="text-xs font-semibold text-fg-danger" role="note">
              {fm(cm.totalsMismatch, {
                subtotal: checks.subtotal ?? "",
                tax: checks.tax_total ?? "",
                total: checks.total ?? "",
              })}
            </p>
          ) : null}
          {item.notes.map((note) => (
            <p key={note.code} className="text-xs text-fg-muted" data-note={note.code}>
              {note.message}
            </p>
          ))}

          {refusal?.kind === "duplicate" ? (
            <div
              role="alert"
              className="rounded-md border border-border-danger bg-surface-danger-subtle p-3"
            >
              <p className="font-semibold text-fg-danger">{fm(cm.duplicateBlocked)}</p>
              <Link href={refusal.existing.url} className="text-sm underline">
                {fm(cm.openBill, { bill: refusal.existing.number || fm(cm.draftBill) })}
              </Link>
            </div>
          ) : refusal?.kind === "similar" ? (
            <div
              role="alert"
              className="rounded-md border border-border bg-surface-warning-subtle p-3"
            >
              <p className="font-semibold">{fm(cm.lookAlike)}</p>
              <p className="text-sm">{refusal.message}</p>
              <Button size="sm" className="mt-2" onClick={() => void submit(true)}>
                {fm(cm.differentBill)}
              </Button>
            </div>
          ) : refusal ? (
            <p role="alert" className="text-sm text-fg-danger">
              {refusal.message}
            </p>
          ) : null}

          <p className="text-xs text-fg-muted">{fm(cm.rule)}</p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" loading={busy} disabled={!pending} aria-keyshortcuts="Enter">
              {fm(submitLabel)}
            </Button>
            <Button
              variant="secondary"
              disabled={!pending}
              onClick={() => void captureApi.dismiss(org, item.id).then(() => go(item.queue.next))}
            >
              {fm(cm.dismiss)}
            </Button>
            <Button variant="ghost" onClick={() => go(item.queue.next)} disabled={!item.queue.next}>
              {fm(cm.skip)}
            </Button>
          </div>
          <p className="rounded-md bg-surface-muted p-2 text-xs" aria-label={fm(cm.keyboardTitle)}>
            {fm(cm.keyboardReview)}
          </p>
        </form>
      </div>
    </section>
  );
}
