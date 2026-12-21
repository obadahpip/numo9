"use client";

/**
 * Recurring bill template editor (E-03-T08), `/o/:org/purchases/recurring-bills/new` and
 * `/o/:org/purchases/recurring-bills/:id`: the bill editor's header (supplier, the supplier invoice
 * number **pattern** — `RENT-{{month}}-{{year}}` keeps each bill's number unique — reference, tax
 * mode), the **same shared grid** (D-01, purchase side), notes, then the recurring invoice editor's
 * own parts (`@/documents/recurring`): the schedule panel with its next dates, the mode (save as a
 * draft / approve) and the placeholder hint. Save, then Pause / Resume. The preview of the next bill
 * comes in through `aside`.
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
  type AppLocale,
  type DocumentGridLine,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { pickerTaxCode } from "@/banking/MoneyForm";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { DocumentWarnings } from "@/documents/DocumentWarnings";
import { useDocumentLinesLabels, useDocumentTotalsLabels } from "@/documents/labels";
import {
  ModeChoice,
  NEXT_DATES,
  PlaceholderHint,
  SchedulePanel,
  firstError,
  useScheduleDates,
} from "@/documents/recurring/RecurringParts";
import { useDocumentCalculation, type MirrorTaxCode } from "@/documents/useDocumentCalculation";
import { useFormatMessage } from "@/i18n";
import { buildRule, readRule, type Frequency } from "@/journals/recurring/api";
import { taxApi, type TaxCode } from "@/tax/api";

import type { BillLine, BillLineInput, Refusal, TaxMode } from "../api";
import { billLines, gridLine } from "../BillEditor";
import {
  recurringBillsApi,
  recurringBillUrl,
  type RecurringBillInput,
  type RecurringBillMode,
  type RecurringBillTemplate,
} from "./api";
import { rbm } from "./messages";

const MODES: readonly RecurringBillMode[] = ["draft", "approve"];

/** A template line is a bill line without a purchase order line. */
function templateLine(line: BillLineInput): BillLineInput {
  const copy = { ...line };
  delete copy.po_line;
  return copy;
}
const today = () => new Date().toISOString().slice(0, 10);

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

export interface RecurringBillEditorProps {
  org: string;
  /** An existing template; empty for a new one. */
  id?: string;
  navigate?: (href: string) => void;
  /** The preview of the next bill, for the saved template. */
  aside?: (template: RecurringBillTemplate, refresh: number) => ReactNode;
}

export function RecurringBillEditor({
  org,
  id,
  navigate,
  aside,
}: Readonly<RecurringBillEditorProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const linesLabels = useDocumentLinesLabels("purchase");
  const totalsLabels = useDocumentTotalsLabels();

  const [template, setTemplate] = useState<RecurringBillTemplate | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(Boolean(id));
  const [suppliers, setSuppliers] = useState<ContactSummary[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [codes, setCodes] = useState<TaxCode[]>([]);

  const [name, setName] = useState("");
  const [supplier, setSupplier] = useState("");
  const [invoiceNo, setInvoiceNo] = useState("");
  const [reference, setReference] = useState("");
  const [taxMode, setTaxMode] = useState<TaxMode>("exclusive");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<DocumentGridLine[]>(() => [newDocumentLine()]);
  const [frequency, setFrequency] = useState<Frequency>("monthly");
  const [every, setEvery] = useState(1);
  const [start, setStart] = useState(today);
  const [end, setEnd] = useState("");
  const [mode, setMode] = useState<RecurringBillMode>("draft");

  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [refresh, setRefresh] = useState(0);

  const fill = useCallback((loaded: RecurringBillTemplate) => {
    const rule = readRule(loaded.rrule);
    setTemplate(loaded);
    setName(loaded.name);
    setSupplier(loaded.supplier.id);
    setInvoiceNo(loaded.supplier_invoice_no);
    setReference(loaded.reference);
    setTaxMode(loaded.tax_mode);
    setNotes(loaded.notes);
    setLines(
      loaded.lines.length
        ? loaded.lines.map((line) =>
            gridLine({
              ...line,
              po_line: null,
              net: "0",
              tax_amount: "0",
              amount: "0",
            } as BillLine),
          )
        : [newDocumentLine()],
    );
    setFrequency(rule.frequency);
    setEvery(rule.every);
    setStart(loaded.start_date);
    setEnd(loaded.end_date ?? "");
    setMode(loaded.mode);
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
      .codes(org, { side: "purchase", date: start })
      .then((r) => setCodes(r.status === 200 ? r.body.results : []))
      .catch(() => setCodes([]));
  }, [org, start]);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    void recurringBillsApi.get(org, id).then((result) => {
      setLoading(false);
      if (result.status === 200 && result.body.id) fill(result.body);
      else setFailed(true);
    });
  }, [org, id, fill]);

  // A new template's first line starts on the first expense account (as the bill editor).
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

  const rrule = buildRule(frequency, every);
  const { dates, error: scheduleError } = useScheduleDates(
    recurringBillsApi.schedule,
    org,
    rrule,
    start,
    end,
    fm(rbm.saveFailed),
  );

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
    date: start,
    taxMode,
    discountType: "none",
    discountValue: "0",
    lines,
    taxCodes: useMemo(() => codes.map(mirrorTaxCode), [codes]),
    contact: supplier || null,
  });

  const body = (): RecurringBillInput => ({
    name: name.trim(),
    supplier,
    supplier_invoice_no: invoiceNo,
    reference,
    tax_mode: taxMode,
    department: template?.department ?? "",
    notes,
    rrule,
    start_date: start,
    end_date: end || null,
    mode,
    paused: template?.paused ?? false,
    lines: billLines(lines, {}).map(templateLine),
    ...(template ? { version: template.version } : {}),
  });

  const ready = Boolean(name.trim() && supplier && start);

  const save = async () => {
    if (busy || !ready) return;
    setBusy(true);
    setNotice("");
    setRefusal(null);
    const result = template
      ? await recurringBillsApi.update(org, template.id, body())
      : await recurringBillsApi.create(org, body());
    setBusy(false);
    if (result.status === 200 || result.status === 201) {
      fill(result.body);
      setRefresh((n) => n + 1);
      setNotice(fm(rbm.saved));
      if (!template) {
        const href = recurringBillUrl(org, result.body.id);
        if (navigate) navigate(href);
        else window.history.replaceState(null, "", href);
      }
      return;
    }
    setRefusal(result.body && typeof result.body === "object" ? result.body : {});
  };

  const togglePause = async () => {
    if (!template || busy) return;
    setBusy(true);
    const result = template.paused
      ? await recurringBillsApi.resume(org, template.id)
      : await recurringBillsApi.pause(org, template.id);
    setBusy(false);
    if (result.status === 200) {
      fill(result.body);
      setRefresh((n) => n + 1);
    } else setRefusal(result.body);
  };

  if (failed) {
    return (
      <ErrorState
        title={fm(rbm.loadFailed)}
        retryLabel={fm(rbm.retry)}
        onRetry={() => window.location.reload()}
      />
    );
  }
  if (loading) return <Skeleton className="h-96" />;

  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  const hint = "text-xs font-normal text-fg-muted";
  const select =
    "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";

  return (
    <form
      aria-labelledby={`${ids}-title`}
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
      className="flex min-w-0 max-w-6xl flex-col gap-5"
      data-recurring-bill-editor=""
      noValidate
    >
      <div className="flex flex-wrap items-center gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {template ? fm(rbm.title, { name: template.name }) : fm(rbm.newTitle)}
        </h1>
        {template ? (
          <Badge tone={template.status === "active" ? "success" : "neutral"}>
            {fm(rbm.status, { status: template.status })}
          </Badge>
        ) : null}
      </div>
      {template?.paused ? (
        <p className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg" role="note">
          {fm(rbm.pausedNotice)}
        </p>
      ) : null}

      <fieldset className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label={fm(rbm.form)}>
        <label className={field}>
          {fm(rbm.name)}
          <Input value={name} onChange={(e) => setName(e.target.value)} required />
          <span className={hint}>{fm(rbm.nameHint)}</span>
        </label>
        <label className={field}>
          {fm(rbm.supplier)}
          <select
            value={supplier}
            onChange={(e) => setSupplier(e.target.value)}
            required
            className={select}
          >
            <option value="">{fm(rbm.chooseSupplier)}</option>
            {suppliers.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(rbm.invoiceNo)}
          <Input value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} />
          <span className={hint}>{fm(rbm.invoiceNoHint, { example: "{{month}}-{{year}}" })}</span>
        </label>
        <label className={field}>
          {fm(rbm.reference)}
          <Input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <label className={field}>
          {fm(rbm.taxMode)}
          <select
            value={taxMode}
            onChange={(e) => setTaxMode(e.target.value as TaxMode)}
            className={select}
          >
            <option value="exclusive">{fm(rbm.taxExclusive)}</option>
            <option value="inclusive">{fm(rbm.taxInclusive)}</option>
            <option value="no_tax">{fm(rbm.taxNone)}</option>
          </select>
        </label>
      </fieldset>

      <PlaceholderHint
        intro={fm(rbm.placeholders)}
        unknown={
          template?.unknown_placeholders.length
            ? fm(rbm.unknownPlaceholders, { names: template.unknown_placeholders.join(", ") })
            : null
        }
      />

      <DocumentLines
        lines={lines}
        onChange={setLines}
        side="purchase"
        date={start}
        accounts={pickerAccounts}
        taxCodes={pickerCodes}
        amounts={calculation.amounts}
        accountDefaults={accountDefaults}
        labels={linesLabels}
        locale={locale}
      />

      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div className="flex flex-1 flex-col gap-4">
          <label className={field}>
            {fm(rbm.notes)}
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={3}
              className="rounded-md border border-border bg-surface p-2 text-sm font-normal text-fg"
            />
          </label>
          <SchedulePanel
            labels={{
              schedule: fm(rbm.schedule),
              repeatEvery: fm(rbm.repeatEvery),
              unit: fm(rbm.unit),
              unitName: (value) => fm(rbm.unitName, { frequency: value }),
              start: fm(rbm.start),
              end: fm(rbm.end),
              dueRule: fm(rbm.dueRule),
              nextDates: fm(rbm.nextDates, { count: NEXT_DATES }),
              noDates: fm(rbm.noDates),
            }}
            frequency={frequency}
            every={every}
            start={start}
            end={end}
            onFrequency={setFrequency}
            onEvery={setEvery}
            onStart={setStart}
            onEnd={setEnd}
            dates={dates}
            error={scheduleError}
          >
            <ModeChoice
              legend={fm(rbm.mode)}
              modes={MODES}
              value={mode}
              onChange={setMode}
              name={(option) => fm(rbm.modeName, { mode: option })}
              hint={(option) => fm(rbm.modeHint, { mode: option })}
            />
          </SchedulePanel>
        </div>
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
          {template && aside ? aside(template, refresh) : null}
        </div>
      </div>

      {refusal ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger p-3 text-sm font-semibold text-fg-danger"
          data-refusal={refusal.code ?? ""}
        >
          {firstError(refusal) ?? fm(rbm.saveFailed)}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" disabled={busy || !ready}>
          {busy ? fm(rbm.saving) : fm(rbm.save)}
        </Button>
        {template && template.status !== "ended" ? (
          <Button
            type="button"
            variant="secondary"
            disabled={busy}
            onClick={() => void togglePause()}
          >
            {template.paused ? fm(rbm.resume) : fm(rbm.pause)}
          </Button>
        ) : null}
      </div>
    </form>
  );
}
