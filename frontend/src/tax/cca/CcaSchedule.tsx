"use client";

/**
 * CCA schedule (I-03-T20), `/o/:org/tax/cca/:year` — wireframe I-03.1 (i03-130).
 *
 * The Schedule 8 equivalent of one tax year in the **tax book** (the K-07 accent frame and the
 * "Tax book" label): one row per CCA class — opening UCC, additions, dispositions, half-year /
 * AII adjustment, rate, maximum CCA, **Claim** (the only editable cell, forgiving amounts) with
 * three quick buttons (0 · Optimal · Max), closing UCC — and a totals row. The impact panel on the
 * side follows every keystroke (`impact.ts`, the server's rules on the client): NI before CCA,
 * CCA claimed, NI after, loss carried forward, CCA left in the pools; "Apply optimal to all
 * classes". Save sends the typed claims with the version the screen opened (a 409 conflict shows
 * the server's message and Reload); Post claim… confirms the tax-adjustment journal and says the
 * accounting book is unchanged; a posted year is read-only with Reopen… (reason required). A 402
 * shows the gated panel (Tax), a 404 says the year has no schedule.
 *
 * Export PDF / XLSX (I-03-T22) download the Schedule 8 from the K-01 report engine
 * (`cca-schedule`), whose totals are the screen's.
 *
 * I-03-T21 (wireframe I-03.2, i03-131): the panel also shows the loss the claim **creates** or
 * **increases**, and the toggle "Claim maximum even if it creates or increases a loss" — on, every
 * claim becomes its class maximum; off, the claims typed before come back — with its consequence
 * sentence in words ("Creates a non-capital loss of 1,300.00 carried forward." / "Increases the
 * non-capital loss by … (to …)." / "No loss: … of CCA stays in the pools for next year."),
 * announced to screen readers when it changes. The choice is saved with the claims.
 */
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  SkeletonTable,
  Switch,
  formatDate,
  formatMoney,
  intlLocale,
  isZeroDecimal,
  parseMoney,
  subtractDecimals,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { TaxBookFrame } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";
import { exportUrl } from "@/reports/api";

import { ccaApi, journalUrl, refusalMessage, type CcaRow, type CcaSchedule } from "./api";
import { claimInRange, liveImpact, optimalClaims, optimalForRow, type LiveImpact } from "./impact";
import { ccaMessages as m } from "./messages";

export const MIN_REASON = 10;
/** The Schedule 8 export is the K-01 report `cca-schedule` (I-03-T22): same pools as the screen. */
export const CCA_REPORT = "cca-schedule";

export function ccaExportUrl(org: string, year: number, file: "pdf" | "xlsx"): string {
  return exportUrl(org, CCA_REPORT, { tax_year: String(year) }, file);
}

export function useMoney(): (amount: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD", accounting: true }),
    [locale],
  );
}

function useDay(): (iso: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback((iso: string) => formatDate(iso.slice(0, 10), { locale }), [locale]);
}

/** The typed text of each claim (absent = the saved claim). */
type Drafts = Record<string, string>;

/** The parsed claims: an amount, or null when the text isn't one (the saved claim counts). */
export function parsedClaims(drafts: Drafts, locale: AppLocale): Record<string, string | null> {
  const parsed: Record<string, string | null> = {};
  for (const [classNo, text] of Object.entries(drafts)) {
    parsed[classNo] = parseMoney(text, { locale });
  }
  return parsed;
}

function ImpactLine({
  label,
  value,
  testId,
  tone,
}: {
  label: string;
  value: string;
  testId: string;
  tone?: "danger" | "warning";
}) {
  const tones = { danger: "text-fg-danger", warning: "text-fg-warning" };
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border py-2">
      <dt>{label}</dt>
      <dd className={`font-semibold tabular-nums ${tone ? tones[tone] : ""}`} data-testid={testId}>
        {value}
      </dd>
    </div>
  );
}

/** The always-visible impact panel (wireframe I-03.1 marker 8; states I-03.2). */
export function ImpactPanel({
  impact,
  editable,
  onApplyOptimal,
  children,
}: {
  impact: LiveImpact;
  editable: boolean;
  onApplyOptimal: () => void;
  children?: ReactNode;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const negative = impact.niAfter.startsWith("-");
  return (
    <section
      aria-labelledby="cca-impact-heading"
      aria-live="polite"
      className="flex flex-col gap-2 rounded-md border border-border-accent p-4"
      data-testid="cca-impact"
    >
      <h2 id="cca-impact-heading" className="text-lg font-semibold">
        {fm(m.impactHeading)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(m.impactNote)}</p>
      <dl>
        <ImpactLine label={fm(m.niBefore)} value={money(impact.niBefore)} testId="cca-ni-before" />
        <ImpactLine
          label={fm(m.claimed)}
          value={money(subtractDecimals("0.00", impact.claim))}
          testId="cca-claimed"
        />
        <ImpactLine
          label={fm(m.niAfter)}
          value={money(impact.niAfter)}
          testId="cca-ni-after"
          tone={negative ? "danger" : undefined}
        />
        {impact.effect === "creates" ? (
          <ImpactLine
            label={fm(m.lossCreated)}
            value={money(impact.lossCreated)}
            testId="cca-loss-created"
            tone="warning"
          />
        ) : null}
        {impact.effect === "increases" ? (
          <ImpactLine
            label={fm(m.lossIncreased)}
            value={money(impact.lossIncreased)}
            testId="cca-loss-increased"
            tone="warning"
          />
        ) : null}
        <ImpactLine
          label={fm(m.carryForward)}
          value={money(impact.carryForward)}
          testId="cca-carry-forward"
        />
        <ImpactLine
          label={fm(m.uccCarried)}
          value={money(impact.unclaimed)}
          testId="cca-unclaimed"
        />
      </dl>
      {children}
      {editable ? (
        <div>
          <Button variant="secondary" onClick={onApplyOptimal}>
            {fm(m.applyOptimal)}
          </Button>
        </div>
      ) : null}
    </section>
  );
}

/** `1,300.00` / `1 300,00`: the amount in the consequence sentence (no currency symbol). */
function usePlain(): (amount: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (amount: string) =>
      new Intl.NumberFormat(intlLocale(locale), {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(amount as unknown as number),
    [locale],
  );
}

/** The consequence of the claims for the year's loss, in words (wireframe I-03.2). */
export function useConsequence(): (impact: LiveImpact) => string {
  const fm = useFormatMessage();
  const plain = usePlain();
  return useCallback(
    (impact: LiveImpact) => {
      if (impact.effect === "creates") {
        return fm(m.createsLoss, { amount: plain(impact.lossCreated) });
      }
      if (impact.effect === "increases") {
        return fm(m.increasesLoss, {
          amount: plain(impact.lossIncreased),
          total: plain(impact.lossAfter),
        });
      }
      if (!isZeroDecimal(impact.unclaimed)) {
        return fm(m.noLossKept, { amount: plain(impact.unclaimed) });
      }
      return fm(m.noLoss);
    },
    [fm, plain],
  );
}

/** "Claim maximum even if it creates or increases a loss" and its consequence sentence. */
export function LossToggle({
  checked,
  editable,
  impact,
  onChange,
}: {
  checked: boolean;
  editable: boolean;
  impact: LiveImpact;
  onChange: (checked: boolean) => void;
}) {
  const fm = useFormatMessage();
  const consequence = useConsequence();
  const tone = impact.effect === "none" ? "text-fg-muted" : "text-fg-warning";
  return (
    <div className="flex flex-col gap-2 border-t border-border pt-3" data-testid="cca-loss-toggle">
      <Switch
        checked={checked}
        disabled={!editable}
        onCheckedChange={onChange}
        label={fm(m.maxEvenIfLoss)}
      />
      <p
        className={`text-sm font-semibold ${tone}`}
        aria-live="polite"
        data-testid="cca-consequence"
      >
        {consequence(impact)}
      </p>
    </div>
  );
}

function ClaimCell({
  row,
  text,
  editable,
  onChange,
}: {
  row: CcaRow;
  text: string;
  editable: boolean;
  onChange: (text: string) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const locale = useLocale() as AppLocale;
  const parsed = parseMoney(text, { locale });
  const problem =
    parsed === null
      ? fm(m.claimUnreadable)
      : claimInRange(row, parsed)
        ? null
        : fm(m.claimRange, { max: money(row.max_cca) });
  const id = `cca-claim-${row.class_no}`;
  return (
    <div className="flex flex-col items-end gap-1">
      <Input
        id={id}
        className="w-32 text-end"
        inputMode="decimal"
        value={text}
        readOnly={!editable}
        aria-label={fm(m.claimLabel, { class_no: row.class_no })}
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
      {problem ? (
        <span id={`${id}-error`} className="text-xs text-fg-danger">
          {problem}
        </span>
      ) : null}
    </div>
  );
}

function ScheduleGrid({
  data,
  drafts,
  claims,
  live,
  onClaim,
}: {
  data: CcaSchedule;
  drafts: Drafts;
  claims: Record<string, string | null>;
  live: LiveImpact;
  onClaim: (classNo: string, amount: string) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const editable = data.editable;
  const number = (amount: string) => (amount.includes(".") ? amount : `${amount}.00`);
  const headers = [
    fm(m.colOpening),
    fm(m.colAdditions),
    fm(m.colDispositions),
    fm(m.colAdjustments),
    fm(m.colRate),
    fm(m.colMax),
  ];
  return (
    <div className="overflow-x-auto">
      <table
        className="w-full min-w-[60rem] text-sm [&_td]:whitespace-nowrap [&_td]:px-3 [&_th]:px-3 [&_th]:py-1"
        data-testid="cca-grid"
      >
        <caption className="text-start font-semibold">{fm(m.gridCaption)}</caption>
        <thead>
          <tr className="text-fg-muted">
            <th scope="col" className="text-start">
              {fm(m.colClass)}
            </th>
            {headers.map((header) => (
              <th key={header} scope="col" className="text-end">
                {header}
              </th>
            ))}
            <th scope="col" className="text-end">
              {fm(m.colClaim)}
            </th>
            <th scope="col" className="ps-2 text-start">
              {fm(m.colQuick)}
            </th>
            <th scope="col" className="text-end">
              {fm(m.colClosing)}
            </th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={row.class_no} className="border-t border-border" data-class={row.class_no}>
              <th scope="row" className="py-2 text-start align-top">
                <span className="font-semibold">{row.class_no}</span>
                <span className="block text-xs font-normal text-fg-muted">{row.description}</span>
              </th>
              <td className="text-end align-top">{money(row.opening_ucc)}</td>
              <td className="text-end align-top">{money(row.additions)}</td>
              <td className="text-end align-top">{money(row.dispositions)}</td>
              <td className="text-end align-top">{money(row.adjustments)}</td>
              <td className="text-end align-top">
                {row.rate ? fm(m.rate, { rate: row.rate }) : fm(m.noRate)}
              </td>
              <td className="text-end align-top">{money(row.max_cca)}</td>
              <td className="py-1 text-end align-top">
                <ClaimCell
                  row={row}
                  text={drafts[row.class_no] ?? number(row.claim)}
                  editable={editable}
                  onChange={(text) => onClaim(row.class_no, text)}
                />
              </td>
              <td className="ps-2 align-top">
                {editable ? (
                  <span className="inline-flex gap-1">
                    <Button
                      size="sm"
                      variant="secondary"
                      aria-label={fm(m.quickZeroLabel, {
                        class_no: row.class_no,
                      })}
                      onClick={() => onClaim(row.class_no, "0.00")}
                    >
                      {fm(m.quickZero)}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      aria-label={fm(m.quickOptimalLabel, {
                        class_no: row.class_no,
                      })}
                      onClick={() =>
                        onClaim(
                          row.class_no,
                          optimalForRow(live.niBefore, data.rows, row.class_no, claims),
                        )
                      }
                    >
                      {fm(m.quickOptimal)}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      aria-label={fm(m.quickMaxLabel, {
                        class_no: row.class_no,
                      })}
                      onClick={() => onClaim(row.class_no, row.max_cca)}
                    >
                      {fm(m.quickMax)}
                    </Button>
                  </span>
                ) : null}
              </td>
              <td className="text-end align-top">{money(row.closing_ucc)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-border font-bold">
            <th scope="row" className="text-start">
              {fm(m.total)}
            </th>
            <td className="text-end">{money(data.totals.opening_ucc ?? "0")}</td>
            <td className="text-end">{money(data.totals.additions ?? "0")}</td>
            <td className="text-end">{money(data.totals.dispositions ?? "0")}</td>
            <td className="text-end">{money(data.totals.adjustments ?? "0")}</td>
            <td />
            <td className="text-end" data-testid="cca-total-max">
              {money(live.maxCca)}
            </td>
            <td className="text-end" data-testid="cca-total-claim">
              {money(live.claim)}
            </td>
            <td />
            <td className="text-end">{money(data.totals.closing_ucc ?? "0")}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function PostDialog({
  data,
  live,
  busy,
  error,
  onClose,
  onConfirm,
}: {
  data: CcaSchedule;
  live: LiveImpact;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.postTitle)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(m.cancel)}
          </Button>
          <Button variant="primary" onClick={onConfirm} disabled={busy} aria-busy={busy}>
            {busy ? fm(m.posting) : fm(m.confirmPost, { amount: money(live.claim) })}
          </Button>
        </>
      }
    >
      <TaxBookFrame active>
        <p>
          {fm(m.postBody, {
            date: day(data.year.end),
            amount: money(live.claim),
          })}
        </p>
        <p className="text-fg-success" data-testid="cca-accounting-unchanged">
          {fm(m.accountingUnchanged)}
        </p>
      </TaxBookFrame>
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}

function ReopenDialog({
  data,
  busy,
  error,
  onClose,
  onConfirm,
}: {
  data: CcaSchedule;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const fm = useFormatMessage();
  const [reason, setReason] = useState("");
  const short = reason.trim().length < MIN_REASON;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.reopenTitle)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(m.cancel)}
          </Button>
          <Button
            variant="danger"
            onClick={() => onConfirm(reason.trim())}
            disabled={short || busy}
          >
            {fm(m.confirmReopen)}
          </Button>
        </>
      }
    >
      <p>{fm(m.reopenBody, { journal: data.journal?.number ?? "" })}</p>
      <div className="mt-4 flex flex-col gap-1">
        <label htmlFor="cca-reason" className="text-sm font-semibold">
          {fm(m.reason)}
        </label>
        <textarea
          id="cca-reason"
          className="min-h-20 rounded-md border border-border p-2"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          aria-describedby="cca-reason-hint"
        />
        <span id="cca-reason-hint" className="text-sm text-fg-muted">
          {fm(m.reasonHint)}
        </span>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}

export function CcaScheduleScreen({ org, year }: { org: string; year: number }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<CcaSchedule | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [missing, setMissing] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [drafts, setDrafts] = useState<Drafts>({});
  /** The loss toggle as changed on screen (null = as saved) and the claims typed before it. */
  const [maxEvenIfLoss, setMaxEvenIfLoss] = useState<boolean | null>(null);
  const [beforeMax, setBeforeMax] = useState<Drafts>({});
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState<{
    text: string;
    journal?: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);
  const [dialog, setDialog] = useState<"post" | "reopen" | null>(null);
  const [dialogBusy, setDialogBusy] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoadFailed(false);
    setMissing(false);
    const result = await ccaApi.get(org, year);
    if (result.status === 402) {
      setGated(decisionFromError(result.body));
      return;
    }
    if (result.status === 404 || (result.body as { exists?: boolean } | null)?.exists === false) {
      setMissing(true);
      return;
    }
    if (result.status !== 200) {
      setLoadFailed(true);
      return;
    }
    setData(result.body);
    setDrafts({});
    setMaxEvenIfLoss(null);
    setConflict(false);
  }, [org, year]);

  useEffect(() => {
    setData(null);
    void load();
  }, [load]);

  const claims = useMemo(() => parsedClaims(drafts, locale), [drafts, locale]);
  const live = useMemo(
    () => (data ? liveImpact(data.impact.ni_before_cca, data.rows, claims) : null),
    [data, claims],
  );
  const dirty = Object.keys(drafts).length > 0 || maxEvenIfLoss !== null;
  const toggled = maxEvenIfLoss ?? data?.claim_max_even_if_loss ?? false;
  const invalid =
    data?.rows.some((row) => {
      if (!(row.class_no in drafts)) return false;
      const value = claims[row.class_no];
      return value === null || value === undefined || !claimInRange(row, value);
    }) ?? false;

  const setClaim = useCallback((classNo: string, text: string) => {
    setDrafts((current) => ({ ...current, [classNo]: text }));
    setNotice(null);
  }, []);
  const setClaims = useCallback((values: Record<string, string>) => {
    setDrafts((current) => ({ ...current, ...values }));
    setNotice(null);
  }, []);

  function toggleMax(on: boolean) {
    if (!data) return;
    if (on) {
      setBeforeMax(drafts);
      setDrafts(Object.fromEntries(data.rows.map((row) => [row.class_no, row.max_cca])));
    } else {
      setDrafts(beforeMax);
    }
    setMaxEvenIfLoss(on === data.claim_max_even_if_loss ? null : on);
    setNotice(null);
  }

  async function save(): Promise<CcaSchedule | null> {
    if (!data) return null;
    setSaving(true);
    setError(null);
    setConflict(false);
    const body: Record<string, string> = {};
    for (const row of data.rows) {
      const value = claims[row.class_no];
      if (value !== undefined && value !== null) body[row.class_no] = value;
    }
    const result = await ccaApi.save(org, year, {
      version: data.version,
      claims: body,
      ...(maxEvenIfLoss !== null ? { claim_max_even_if_loss: maxEvenIfLoss } : {}),
    });
    setSaving(false);
    if (result.status === 200) {
      setData(result.body);
      setDrafts({});
      setMaxEvenIfLoss(null);
      setNotice({ text: fm(m.saved, { version: result.body.version }) });
      return result.body;
    }
    if (result.status === 409 && result.body.code === "tax.cca.conflict") setConflict(true);
    setError(refusalMessage(result.body) ?? fm(m.failed));
    return null;
  }

  async function confirmPost() {
    setDialogBusy(true);
    setDialogError(null);
    if (dirty && !(await save())) {
      setDialogBusy(false);
      setDialog(null);
      return;
    }
    const result = await ccaApi.post(org, year);
    setDialogBusy(false);
    if (result.status === 201) {
      setData(result.body);
      setDrafts({});
      setDialog(null);
      setNotice({
        text: fm(m.posted, {
          journal: result.body.journal?.number ?? "",
          amount: money(result.body.impact.claim),
        }),
        journal: result.body.journal?.id,
      });
      return;
    }
    setDialogError(refusalMessage(result.body) ?? fm(m.failed));
  }

  async function confirmReopen(reason: string) {
    setDialogBusy(true);
    setDialogError(null);
    const result = await ccaApi.reopen(org, year, reason);
    setDialogBusy(false);
    if (result.status === 200) {
      setData(result.body);
      setDialog(null);
      setNotice({
        text: fm(m.reopened, {
          journal: result.body.journal?.number ?? "",
          reversal: result.body.reversal_journal?.number ?? "",
        }),
      });
      return;
    }
    setDialogError(refusalMessage(result.body) ?? fm(m.failed));
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (missing) {
    // The page keeps its frame: heading, a way to another year, and how a schedule starts.
    const yearLink =
      "inline-flex min-h-touch-target items-center rounded-md border border-border px-3 text-sm font-medium text-fg hover:bg-surface-muted";
    return (
      <div className="flex flex-col gap-4" data-cca-missing="">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            {fm(m.emptyHeading, { year })}
          </h1>
          <nav aria-label={fm(m.yearNav)} className="flex items-center gap-2">
            <Link href={`/o/${org}/tax/cca/${year - 1}`} className={yearLink}>
              {year - 1}
            </Link>
            <Link href={`/o/${org}/tax/cca/${year + 1}`} className={yearLink}>
              {year + 1}
            </Link>
          </nav>
        </header>
        <EmptyState
          headingLevel={2}
          title={fm(m.notFound, { year })}
          body={fm(m.emptyBody)}
          actions={[
            <Link
              key="assets"
              href={`/o/${org}/accounting/fixed-assets`}
              className="inline-flex min-h-touch-target items-center rounded-md bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
            >
              {fm(m.emptyAction)}
            </Link>,
          ]}
        />
      </div>
    );
  }
  if (loadFailed) {
    return <ErrorState title={fm(m.failed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />;
  }
  if (!data || !live) {
    return (
      <div aria-busy="true">
        <p className="sr-only" role="status">
          {fm(m.loading)}
        </p>
        <SkeletonTable rows={4} columns={8} />
      </div>
    );
  }
  const statusTone =
    data.status === "posted" ? "success" : data.status === "reopened" ? "warning" : "neutral";
  return (
    <TaxBookFrame active>
      <div className="flex flex-col gap-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight text-fg">
              {fm(m.title, { date: day(data.year.end) })}
            </h1>
            <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
            <p className="text-sm">
              {fm(m.year, {
                start: day(data.year.start),
                end: day(data.year.end),
                days: data.year.days,
              })}
            </p>
            {data.year.is_short ? (
              <p className="text-sm text-fg-muted">
                {fm(m.shortYear, { fraction: data.year.fraction })}
              </p>
            ) : null}
          </div>
          <span className="flex flex-wrap items-center gap-3">
            <Badge tone={statusTone} data-testid="cca-status">
              {fm(m.status, { status: data.status })}
            </Badge>
            <span className="text-sm text-fg-muted">
              {fm(m.version, { version: data.version })}
            </span>
            <a className="underline" href={ccaExportUrl(org, year, "pdf")} download>
              {fm(m.exportPdf)}
            </a>
            <a className="underline" href={ccaExportUrl(org, year, "xlsx")} download>
              {fm(m.exportXlsx)}
            </a>
            <Link className="underline" href={`/o/${org}/tax/cca/${year - 1}`}>
              {fm(m.previousYear)}
            </Link>
            <Link className="underline" href={`/o/${org}/tax/cca/${year + 1}`}>
              {fm(m.nextYear)}
            </Link>
          </span>
        </header>
        {notice ? (
          <p role="status" className="rounded-md bg-surface-inverse p-3 text-fg-inverse">
            {notice.text}
            {notice.journal ? (
              <Link className="ms-2 underline" href={journalUrl(org, notice.journal)}>
                {fm(m.viewJournal)}
              </Link>
            ) : null}
          </p>
        ) : null}
        {error ? (
          <div
            role="alert"
            className="flex items-center justify-between gap-4 rounded-md border border-border-danger bg-surface-danger p-3 text-fg-danger"
          >
            <span>{error}</span>
            {conflict ? (
              <Button variant="secondary" onClick={() => void load()}>
                {fm(m.conflict)}
              </Button>
            ) : null}
          </div>
        ) : null}
        {data.status === "posted" && data.journal ? (
          <p className="flex flex-wrap gap-2 text-sm">
            <span>
              {fm(m.postedInfo, {
                journal: data.journal.number,
                date: day(data.journal.date),
              })}
            </span>
            <Link className="underline" href={journalUrl(org, data.journal.id)}>
              {fm(m.viewJournal)}
            </Link>
          </p>
        ) : null}
        {data.rows.length === 0 ? (
          <p role="status" className="text-fg-muted">
            {fm(m.empty)}
          </p>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
            <div className="flex flex-col gap-3 overflow-x-auto">
              <ScheduleGrid
                data={data}
                drafts={drafts}
                claims={claims}
                live={live}
                onClaim={setClaim}
              />
              <p className="text-sm text-fg-muted">
                {fm(m.recaptureNote, {
                  recapture: money(data.totals.recapture ?? "0"),
                  terminal: money(data.totals.terminal_loss ?? "0"),
                })}
              </p>
            </div>
            <ImpactPanel
              impact={live}
              editable={data.editable}
              onApplyOptimal={() => {
                setMaxEvenIfLoss(data.claim_max_even_if_loss ? false : null);
                setClaims(optimalClaims(live.niBefore, data.rows));
              }}
            >
              <LossToggle
                checked={toggled}
                editable={data.editable}
                impact={live}
                onChange={toggleMax}
              />
            </ImpactPanel>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3">
          {data.editable ? (
            <>
              {dirty ? <span className="text-sm text-fg-muted">{fm(m.unsaved)}</span> : null}
              <Button
                variant="secondary"
                onClick={() => void save()}
                disabled={!dirty || invalid || saving}
                aria-busy={saving}
              >
                {saving ? fm(m.saving) : fm(m.save)}
              </Button>
              <Button
                variant="primary"
                onClick={() => {
                  setDialogError(null);
                  setDialog("post");
                }}
                disabled={invalid || data.rows.length === 0}
              >
                {fm(m.post, { amount: money(live.claim) })}
              </Button>
            </>
          ) : (
            <Button
              variant="secondary"
              onClick={() => {
                setDialogError(null);
                setDialog("reopen");
              }}
            >
              {fm(m.reopen)}
            </Button>
          )}
        </div>
        {dialog === "post" ? (
          <PostDialog
            data={data}
            live={live}
            busy={dialogBusy}
            error={dialogError}
            onClose={() => setDialog(null)}
            onConfirm={() => void confirmPost()}
          />
        ) : null}
        {dialog === "reopen" ? (
          <ReopenDialog
            data={data}
            busy={dialogBusy}
            error={dialogError}
            onClose={() => setDialog(null)}
            onConfirm={(reason) => void confirmReopen(reason)}
          />
        ) : null}
      </div>
    </TaxBookFrame>
  );
}

/** The CCA schedule of `year` (the page passes the URL's year). */
export function CcaSchedule({ org, year }: { org: string; year: number }) {
  return <CcaScheduleScreen org={org} year={year} />;
}
