"use client";

/**
 * Disposal drawer with the dual-book preview (I-05-T10, wireframe I-05.1 / i05-137): date, type,
 * proceeds, part disposed and the invoice / receive money the proceeds came in by; as the fields
 * change the server's preview (the posting service without writing) fills two columns side by
 * side — the accounting book (catch-up amortization first, cost and accumulated removed, NBV, gain
 * or loss) and the tax book (class, disposition = lesser of proceeds and capital cost, capital
 * gain, the class's UCC before / after; TAX BOOK frame) — the one-sentence summary and the
 * journal's lines with their books. A refusal (lock date, posted CCA claim, input) is shown as the
 * server words it and Post stays disabled. Post sends the same values: what is posted is what the
 * preview showed.
 */
import {
  Button,
  Drawer,
  INPUT_BASE,
  Input,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { TaxBookFrame } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";

import { refusalMessage, type Refusal } from "../depreciation/api";
import {
  DISPOSAL_KINDS,
  disposalApi,
  inputOf,
  type AssetRef,
  type Disposal,
  type DisposalKind,
  type DisposalPreview,
  type OpenProceeds,
} from "./api";
import { dm } from "./messages";

/** How long typing pauses before the preview is asked for. */
export const PREVIEW_DELAY_MS = 300;

export interface DisposalValues {
  date: string;
  kind: DisposalKind;
  proceeds: string;
  costPct: string;
  link: string;
  notes: string;
}

function today(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** Amounts without the currency symbol, as the summary sentence writes them. */
function plain(amount: string, locale: AppLocale): string {
  const formatted = formatMoney(amount.replace(/^-/, ""), { locale, currency: "CAD" });
  return formatted.replace(/[^\d.,\s ]/g, "").trim();
}

function fieldErrors(body: Refusal | undefined): Record<string, string> {
  const found: Record<string, string> = {};
  if (!body || typeof body !== "object") return found;
  for (const [key, value] of Object.entries(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") found[key] = value[0];
  }
  return found;
}

export function DisposalDrawer({
  org,
  asset,
  open,
  onOpenChange,
  onPosted,
  initialDate,
}: {
  org: string;
  asset: AssetRef;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onPosted: (disposal: Disposal) => void;
  initialDate?: string;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [values, setValues] = useState<DisposalValues>({
    date: initialDate ?? today(),
    kind: "sale",
    proceeds: "",
    costPct: "100",
    link: "",
    notes: "",
  });
  const [shown, setShown] = useState<DisposalPreview | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [posting, setPosting] = useState(false);
  const [documents, setDocuments] = useState<OpenProceeds[]>([]);
  const asked = useRef(0);

  const money = useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD", accounting: true }),
    [locale],
  );

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    void disposalApi.proceeds(org).then((result) => {
      if (!cancelled && result.status === 200 && Array.isArray(result.body?.results))
        setDocuments(result.body.results);
    });
    return () => {
      cancelled = true;
    };
  }, [open, org]);

  useEffect(() => {
    if (!open || !values.date) return;
    const ticket = ++asked.current;
    setLoading(true);
    const timer = setTimeout(() => {
      void disposalApi.preview(org, asset.id, inputOf(values)).then((result) => {
        if (ticket !== asked.current) return; // a newer preview is on its way
        setLoading(false);
        if (result.status === 200 && result.body?.accounting) {
          setShown(result.body);
          setRefusal(null);
          setErrors({});
          return;
        }
        setShown(null);
        setErrors(fieldErrors(result.body));
        setRefusal(result.status === 409 ? refusalMessage(result.body) : null);
      });
    }, PREVIEW_DELAY_MS);
    return () => clearTimeout(timer);
  }, [open, org, asset.id, values]);

  const set = <K extends keyof DisposalValues>(key: K, value: DisposalValues[K]) =>
    setValues((current) => ({ ...current, [key]: value }));

  const post = async () => {
    setPosting(true);
    const result = await disposalApi.post(org, asset.id, inputOf(values));
    setPosting(false);
    if (result.status === 201 && result.body?.id) {
      onPosted(result.body);
      onOpenChange(false);
      return;
    }
    setErrors(fieldErrors(result.body));
    setRefusal(refusalMessage(result.body));
  };

  const error = (name: string) =>
    errors[name] ? (
      <span id={`${ids}-${name}-error`} className="text-xs font-normal text-fg-danger">
        {errors[name]}
      </span>
    ) : null;
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const ready = shown !== null && !loading && refusal === null && !Object.keys(errors).length;

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      size="lg"
      title={fm(dm.title, { number: asset.number, name: asset.name })}
      description={fm(dm.intro)}
      closeLabel={fm(dm.close)}
      footer={
        <>
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(dm.cancel)}
          </Button>
          <Button
            type="button"
            variant="primary"
            disabled={!ready || posting}
            onClick={() => void post()}
            data-disposal-post=""
          >
            {posting ? fm(dm.posting) : fm(dm.post)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4" data-disposal-drawer="">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className={field}>
            <label htmlFor={`${ids}-date`}>{fm(dm.date)}</label>
            <Input
              id={`${ids}-date`}
              type="date"
              value={values.date}
              onChange={(e) => set("date", e.target.value)}
              aria-invalid={errors.disposal_date ? true : undefined}
              aria-describedby={errors.disposal_date ? `${ids}-disposal_date-error` : undefined}
            />
            {error("disposal_date")}
          </div>
          <fieldset className="flex flex-col gap-1">
            <legend className="text-sm font-semibold text-fg">{fm(dm.kind)}</legend>
            <div className="flex flex-wrap gap-1">
              {DISPOSAL_KINDS.map((kind) => (
                <Button
                  key={kind}
                  type="button"
                  size="sm"
                  variant={values.kind === kind ? "primary" : "secondary"}
                  aria-pressed={values.kind === kind}
                  onClick={() => set("kind", kind)}
                >
                  {fm(dm.kindName, { kind })}
                </Button>
              ))}
            </div>
            {error("kind")}
          </fieldset>
          <div className={field}>
            <label htmlFor={`${ids}-proceeds`}>{fm(dm.proceeds)}</label>
            <Input
              id={`${ids}-proceeds`}
              inputMode="decimal"
              value={values.proceeds}
              onChange={(e) => set("proceeds", e.target.value)}
              aria-invalid={errors.proceeds ? true : undefined}
              aria-describedby={`${ids}-proceeds-hint${errors.proceeds ? ` ${ids}-proceeds-error` : ""}`}
            />
            <span id={`${ids}-proceeds-hint`} className="text-xs font-normal text-fg-muted">
              {fm(dm.proceedsHint)}
            </span>
            {error("proceeds")}
          </div>
          <div className={field}>
            <label htmlFor={`${ids}-pct`}>{fm(dm.costPct)}</label>
            <Input
              id={`${ids}-pct`}
              inputMode="decimal"
              value={values.costPct}
              onChange={(e) => set("costPct", e.target.value)}
              aria-invalid={errors.cost_pct ? true : undefined}
              aria-describedby={`${ids}-pct-hint${errors.cost_pct ? ` ${ids}-cost_pct-error` : ""}`}
            />
            <span id={`${ids}-pct-hint`} className="text-xs font-normal text-fg-muted">
              {fm(dm.costPctHint)}
            </span>
            {error("cost_pct")}
          </div>
          <div className={`${field} sm:col-span-2`}>
            <label htmlFor={`${ids}-link`}>{fm(dm.link)}</label>
            <select
              id={`${ids}-link`}
              className={`${INPUT_BASE} border-border`}
              value={values.link}
              onChange={(e) => set("link", e.target.value)}
            >
              <option value="">{fm(dm.notYet)}</option>
              {documents.map((doc) => (
                <option key={`${doc.kind}:${doc.id}`} value={`${doc.kind}:${doc.id}`}>
                  {fm(dm.linkOption, { label: doc.label, amount: money(doc.amount) })}
                </option>
              ))}
            </select>
            {error("invoice")}
            {error("bank_transaction")}
          </div>
          <div className={`${field} sm:col-span-2`}>
            <label htmlFor={`${ids}-notes`}>{fm(dm.notes)}</label>
            <Input
              id={`${ids}-notes`}
              value={values.notes}
              onChange={(e) => set("notes", e.target.value)}
            />
          </div>
        </div>

        {refusal ? (
          <p
            role="alert"
            className="rounded-md border border-border-danger p-3 text-sm font-semibold text-fg-danger"
            data-disposal-refusal=""
          >
            {refusal}
          </p>
        ) : null}
        <p role="status" aria-live="polite" className="text-sm font-semibold text-fg">
          {loading
            ? fm(dm.previewing)
            : shown
              ? fm(dm.summary, {
                  result: shown.accounting.result,
                  amount: plain(shown.accounting.gain_loss, locale),
                  classNo: shown.tax.class_no,
                  disposition: plain(shown.tax.disposition, locale),
                })
              : ""}
        </p>

        {shown ? <Preview shown={shown} money={money} locale={locale} /> : null}
      </div>
    </Drawer>
  );
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex justify-between gap-3 border-b border-border py-1">
      <dt className="text-fg-muted">{label}</dt>
      <dd className={`tabular-nums ${strong ? "font-semibold" : ""}`}>{value}</dd>
    </div>
  );
}

function Preview({
  shown,
  money,
  locale,
}: {
  shown: DisposalPreview;
  money: (amount: string) => string;
  locale: AppLocale;
}) {
  const fm = useFormatMessage();
  const { accounting, tax, journal } = shown;
  const catchUpLabel = fm(dm.catchUp, { months: accounting.catch_up.months });
  const catchUpRow =
    accounting.catch_up.from && accounting.catch_up.to
      ? fm(dm.catchUpPeriod, {
          label: catchUpLabel,
          from: formatDate(accounting.catch_up.from, { locale }),
          to: formatDate(accounting.catch_up.to, { locale }),
        })
      : catchUpLabel;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <section aria-labelledby="disposal-accounting" data-disposal-book="accounting">
          <h3 id="disposal-accounting" className="mb-2 text-base font-semibold">
            {fm(dm.accountingBook)}
          </h3>
          <dl className="text-sm">
            <Row label={catchUpRow} value={money(accounting.catch_up.amount)} />
            <Row label={fm(dm.costRemoved)} value={money(accounting.cost_removed)} />
            <Row label={fm(dm.accumRemoved)} value={money(accounting.accum_removed)} />
            <Row label={fm(dm.nbv)} value={money(accounting.nbv)} />
            <Row label={fm(dm.proceedsRow)} value={money(accounting.proceeds)} />
            <Row
              label={fm(dm.gainLoss, { result: accounting.result })}
              value={money(accounting.gain_loss)}
              strong
            />
          </dl>
        </section>
        <section aria-labelledby="disposal-tax" data-disposal-book="tax">
          <TaxBookFrame active>
            <h3 id="disposal-tax" className="text-base font-semibold">
              {fm(dm.taxBook)}
            </h3>
            <dl className="text-sm">
              <Row
                label={fm(dm.classRow)}
                value={fm(dm.classYear, { classNo: tax.class_no, year: tax.tax_year })}
              />
              <Row label={fm(dm.capitalCost)} value={money(tax.capital_cost)} />
              <Row label={fm(dm.proceedsRow)} value={money(tax.proceeds)} />
              <Row label={fm(dm.disposition)} value={money(tax.disposition)} strong />
              <Row
                label={fm(dm.capitalGain)}
                value={tax.has_capital_gain ? money(tax.capital_gain) : fm(dm.none)}
              />
              <Row
                label={fm(dm.uccBefore, { classNo: tax.class_no })}
                value={money(tax.ucc_before)}
              />
              <Row
                label={fm(dm.uccAfter, { classNo: tax.class_no })}
                value={money(tax.ucc_after)}
              />
            </dl>
            {tax.has_capital_gain ? (
              <p className="text-sm">
                {fm(dm.capitalGainNote, { amount: plain(tax.capital_gain, locale) })}
              </p>
            ) : null}
            <p className="text-xs text-fg-muted">{fm(dm.yearEndNote)}</p>
          </TaxBookFrame>
        </section>
      </div>
      <section aria-labelledby="disposal-journal">
        <h3 id="disposal-journal" className="mb-2 text-base font-semibold">
          {fm(dm.journal)}
        </h3>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-disposal-journal="">
            <thead>
              <tr className="text-start text-fg-muted">
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.account)}
                </th>
                <th scope="col" className="text-end font-semibold">
                  {fm(dm.debit)}
                </th>
                <th scope="col" className="text-end font-semibold">
                  {fm(dm.credit)}
                </th>
                <th scope="col" className="text-start font-semibold">
                  {fm(dm.book)}
                </th>
              </tr>
            </thead>
            <tbody>
              {journal.lines.map((line, index) => (
                <tr key={index} className="border-b border-border">
                  <td>
                    {line.account.code} {line.account.name}
                  </td>
                  <td className="text-end tabular-nums">
                    {Number(line.debit) ? money(line.debit) : ""}
                  </td>
                  <td className="text-end tabular-nums">
                    {Number(line.credit) ? money(line.credit) : ""}
                  </td>
                  <td>{fm(dm.bookName, { book: line.book })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
